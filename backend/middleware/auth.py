"""Authentication middleware and decorators."""
import os
import jwt
from functools import wraps
from flask import request, jsonify, current_app
from datetime import datetime, timezone, timedelta
from database import Database


def get_jwt_secret():
    secret = os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY not set")
    return secret
JWT_ALGO = "HS256"
JWT_ISSUER = "aicruiter-api"


def token_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return jsonify({"message": "Authorization token required"}), 401

        token = auth_header.split(" ")[1]

        try:
            payload = jwt.decode(
                token,
                get_jwt_secret(),
                algorithms=[JWT_ALGO],
                issuer=JWT_ISSUER
            )

            user_id = payload.get("sub")
            if not user_id:
                return jsonify({"message": "Invalid token"}), 401

            db = Database.get_db()
            from bson import ObjectId
            user = db.users.find_one({"_id": ObjectId(user_id)})

            if not user:
                return jsonify({"message": "User not found"}), 401

            return f(user, *args, **kwargs)

        except jwt.ExpiredSignatureError:
            return jsonify({"message": "Token expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"message": "Invalid token"}), 401
        except Exception:
            current_app.logger.exception("Token validation error")
            return jsonify({"message": "Authorization failed"}), 401

    return wrapper


def generate_token(user_id, email):
    payload = {
        "sub": str(user_id),
        "email": email,
        "iss": JWT_ISSUER,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=int(os.environ.get("JWT_EXPIRATION_HOURS", 24)))
    }

    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGO)
