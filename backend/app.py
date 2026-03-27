"""Main Flask application."""

from dotenv import load_dotenv
load_dotenv()

from flask import Flask, jsonify, request
import os
import zipfile
import tempfile
import concurrent.futures
from werkzeug.utils import secure_filename
import pdfplumber
from flask_cors import CORS

from config import Config
from database import Database
from routes.auth import auth_bp
from routes.jobs import jobs_bp


def create_app():
    """Application factory pattern."""
    app = Flask(__name__)

    # Load configuration
    app.config.from_object(Config)

    # Initialize database
    Database.connect()

    # Initialize CORS
    CORS(
        app,
        resources={
            r"/*": {
                "origins": app.config["CORS_ORIGINS"],
                "methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
                "allow_headers": ["Content-Type", "Authorization"],
                "supports_credentials": False,
            }
        },
    )

    # Register blueprints
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(jobs_bp)

    from routes.interviews import interviews_bp
    app.register_blueprint(interviews_bp)

    @app.route("/upload", methods=["POST"])
    def upload_zip():
        # -------- VALIDATION --------
        if "file" not in request.files:
            return jsonify({"message": "No file part"}), 400

        uploaded = request.files["file"]
        if uploaded.filename == "":
            return jsonify({"message": "No selected file"}), 400

        filename = secure_filename(uploaded.filename)
        if not filename.lower().endswith(".zip"):
            return jsonify({"message": "Only zip files allowed"}), 400

        # -------- TEMP DIRECTORY --------
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, filename)
            uploaded.save(zip_path)

            # -------- UNZIP --------
            try:
                with zipfile.ZipFile(zip_path, "r") as z:
                    z.extractall(tmpdir)
            except zipfile.BadZipFile:
                return jsonify({"message": "Invalid zip"}), 400

            # -------- FIND PDFs --------
            pdf_paths = []
            for root, _, files in os.walk(tmpdir):
                for f in files:
                    if f.lower().endswith(".pdf"):
                        pdf_paths.append(os.path.join(root, f))

            if not pdf_paths:
                return jsonify({"message": "No PDFs found"}), 400

            print(f"\nTotal PDFs found: {len(pdf_paths)}")

            # -------- PDF TEXT EXTRACTION FUNCTION --------
            def extract_pdf_text(path):
                try:
                    with pdfplumber.open(path) as pdf:
                        text = "\n".join(
                            page.extract_text() or "" for page in pdf.pages
                        )

                    # -------- TERMINAL DEBUG PRINT --------
                    print("\n====================================")
                    print(f"FILE: {os.path.basename(path)}")
                    print("CONTENT PREVIEW (first 1000 chars):\n")
                    print(text[:1000])
                    print("====================================\n")

                    return {
                        "file": os.path.basename(path),
                        "text": text
                    }

                except Exception as e:
                    print(f"Error reading {os.path.basename(path)}: {e}")
                    return {
                        "file": os.path.basename(path),
                        "error": str(e)
                    }

            # -------- CONCURRENT PROCESSING --------
            results = []
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=min(5, len(pdf_paths))
            ) as executor:
                for r in executor.map(extract_pdf_text, pdf_paths):
                    # Limit API response size
                    if "text" in r and len(r["text"]) > 3000:
                        r["preview"] = r["text"][:3000]
                        del r["text"]
                    results.append(r)

            return jsonify({"results": results}), 200

    return app


# -------- ENTRY POINT --------
app = create_app()

if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
