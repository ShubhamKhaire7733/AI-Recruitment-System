"""Configuration module for Flask application."""
import os


class Config:
    """Base configuration class."""

    # 🔐 SECURITY
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key")

    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
    if not JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY must be set")

    JWT_ALGORITHM = "HS256"
    JWT_EXPIRATION_HOURS = int(os.environ.get("JWT_EXPIRATION_HOURS", 24))

    # 🌐 SERVER
    HOST = "0.0.0.0"
    PORT = int(os.environ.get("PORT", 10000))
    DEBUG = False

    # DATABASE
    MONGODB_URI = os.environ.get("MONGODB_URI")
    if not MONGODB_URI:
        raise RuntimeError("MONGODB_URI must be set")

    DATABASE_NAME = os.environ.get("DATABASE_NAME", "smarthire")

    CORS_ORIGINS = os.environ.get(
        "CORS_ORIGINS",
        "*",
    ).split(",")



class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False
