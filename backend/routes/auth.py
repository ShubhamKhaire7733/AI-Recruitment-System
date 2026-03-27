"""Authentication routes blueprint."""
from flask import Blueprint, request, jsonify, current_app
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
import base64
import re
import os
from database import Database
from middleware.auth import generate_token, token_required

from functional_modules.interview.email_service import send_verification_email

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

# ── helpers ──────────────────────────────────────────────────────────

def _get_verification_secret():
    """Return the secret used to sign/verify email-verification JWTs."""
    return os.getenv("JWT_SECRET_KEY")

VERIFY_ALGO = "HS256"
VERIFY_TOKEN_EXPIRY_HOURS = 24  # verification link valid for 24 h


def _create_verification_token(email, password_hash, name):
    """
    Encode registration data into a signed JWT.
    The password hash (bytes) is base64-encoded so it can live in JSON.
    NOTHING is stored in the database at this point.
    """
    payload = {
        "email": email,
        "password": base64.b64encode(password_hash).decode("ascii"),
        "name": name,
        "purpose": "email-verification",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=VERIFY_TOKEN_EXPIRY_HOURS),
    }
    return jwt.encode(payload, _get_verification_secret(), algorithm=VERIFY_ALGO)


def _decode_verification_token(token):
    """
    Decode and validate a verification JWT.
    Returns the payload dict or None on failure.
    """
    try:
        payload = jwt.decode(
            token,
            _get_verification_secret(),
            algorithms=[VERIFY_ALGO],
        )
        if payload.get("purpose") != "email-verification":
            return None
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


# ── routes ───────────────────────────────────────────────────────────

@auth_bp.route("/register", methods=["POST"])
def register():
    """
    Register a new user.
    Credentials are NOT stored in the database.
    They are encoded into a signed JWT and emailed as a verification link.
    The user record is created ONLY when the link is clicked.
    """
    try:
        if request.content_length and request.content_length > 2 * 1024:
            return jsonify({"message": "Payload too large"}), 413

        data = request.get_json(silent=True)
        if not data:
            return jsonify({"message": "Invalid JSON body"}), 400

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        name = data.get("name", "").strip()

        if not email or not password:
            return jsonify({"message": "Email and password required"}), 400

        if not re.match(EMAIL_REGEX, email):
            return jsonify({"message": "Please enter a valid email address"}), 400

        if len(password) < 6:
            return jsonify({"message": "Password must be at least 6 characters"}), 400

        db = Database.get_db()

        # Check if email already exists in verified users
        if db.users.find_one({"email": email}):
            return jsonify({"message": "Email already registered"}), 409

        # Hash password and create a signed JWT (NO database write here)
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10))
        verification_token = _create_verification_token(email, hashed, name)

        # Send verification email
        email_result = send_verification_email(
            to_email=email,
            user_name=name or email,
            verification_token=verification_token,
        )

        # If email failed, nothing was stored — just tell the user
        if not email_result.get("success", False):
            return jsonify({
                "message": "Could not send verification email. Please check your email address and try again.",
                "email_sent": False,
            }), 400

        return jsonify({
            "message": "Please check your email to verify your account.",
            "email_sent": True,
            "requires_verification": True,
        }), 201

    except Exception:
        current_app.logger.exception("Register error")
        return jsonify({"message": "Registration failed"}), 500


@auth_bp.route("/verify/<token>", methods=["GET"])
def verify_email(token):
    """
    Verify email and create the user record.
    Decodes the JWT → extracts credentials → inserts into `users`.
    This is the FIRST and ONLY time data enters the database.
    """
    try:
        payload = _decode_verification_token(token)

        if not payload:
            return jsonify({
                "message": "Invalid or expired verification link.",
                "verified": False
            }), 404

        email = payload["email"]
        password_hash = base64.b64decode(payload["password"])
        name = payload.get("name", "")

        db = Database.get_db()

        # If user already exists (link clicked twice), just say OK
        if db.users.find_one({"email": email}):
            return jsonify({
                "message": "Email already verified. You can log in.",
                "verified": True,
                "email": email
            }), 200

        # Create the user record for the FIRST time
        db.users.create_index("email", unique=True)

        user_doc = {
            "email": email,
            "password": password_hash,
            "name": name,
            "verified": True,
            "created_at": datetime.now(timezone.utc),
        }
        db.users.insert_one(user_doc)

        return jsonify({
            "message": "Email verified successfully! You can now log in.",
            "verified": True,
            "email": email
        }), 200

    except Exception:
        current_app.logger.exception("Verify email error")
        return jsonify({"message": "Verification failed. Please try again.", "verified": False}), 500


@auth_bp.route("/login", methods=["POST"])
def login():
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"message": "Invalid JSON body"}), 400

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        db = Database.get_db()
        user = db.users.find_one({"email": email})

        if not user or not bcrypt.checkpw(password.encode(), user["password"]):
            return jsonify({"message": "Invalid credentials"}), 401

        token = generate_token(str(user["_id"]), user["email"])

        return jsonify({
            "token": token,
            "user": {
                "id": str(user["_id"]),
                "email": user["email"],
                "name": user.get("name", "")
            }
        }), 200

    except Exception:
        current_app.logger.exception("Login error")
        return jsonify({"message": "Login failed"}), 500


@auth_bp.route("/resend-verification", methods=["POST"])
def resend_verification():
    """
    Resend verification email.
    Since nothing is stored in the DB, the user must provide email + password
    again so we can re-create the verification JWT and send a fresh email.
    """
    try:
        data = request.get_json(silent=True)
        if not data:
            return jsonify({"message": "Invalid JSON body"}), 400

        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        name = data.get("name", "").strip()

        if not email or not password:
            return jsonify({"message": "Email and password are required"}), 400

        db = Database.get_db()

        # Check if already verified
        if db.users.find_one({"email": email}):
            return jsonify({"message": "Email is already verified. You can log in."}), 200

        # Re-hash and create a fresh verification JWT
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=10))
        verification_token = _create_verification_token(email, hashed, name)

        email_result = send_verification_email(
            to_email=email,
            user_name=name or email,
            verification_token=verification_token,
        )

        if not email_result.get("success", False):
            return jsonify({
                "message": "Could not send verification email. Please try again.",
                "email_sent": False,
            }), 400

        return jsonify({
            "message": "Verification email sent! Please check your inbox.",
            "email_sent": True,
        }), 200

    except Exception:
        current_app.logger.exception("Resend verification error")
        return jsonify({"message": "Failed to resend verification email"}), 500


@auth_bp.route("/me", methods=["GET"])
@token_required
def me(current_user):
    return jsonify({
        "id": str(current_user["_id"]),
        "email": current_user["email"],
        "name": current_user.get("name", "")
    }), 200
