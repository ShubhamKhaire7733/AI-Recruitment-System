"""Database connection module."""
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
import os
import certifi


class Database:
    _client = None
    _db = None

    @classmethod
    def connect(cls):
        if cls._client:
            return cls._db

        mongo_uri = os.environ.get("MONGODB_URI")
        db_name = os.environ.get("DATABASE_NAME", "smarthire")

        if not mongo_uri:
            print("[WARNING] MONGODB_URI not set -- skipping DB connection")
            return None

        try:
            cls._client = MongoClient(
                mongo_uri,
                serverSelectionTimeoutMS=10000,
                connectTimeoutMS=10000,
                socketTimeoutMS=10000,
                maxPoolSize=10,
                retryWrites=True,
                tls=True,
                tlsCAFile=certifi.where()
            )

            # Force connection
            cls._client.admin.command("ping")

            cls._db = cls._client[db_name]
            print("[OK] MongoDB connected successfully")

            return cls._db

        except ServerSelectionTimeoutError as e:
            print(f"[ERROR] MongoDB connection timeout: {e}")
            cls._client = None
            cls._db = None
            return None

        except Exception as e:
            print(f"[ERROR] MongoDB connection error: {e}")
            cls._client = None
            cls._db = None
            return None

    @classmethod
    def get_db(cls):
        if cls._db is None:
            return cls.connect()
        return cls._db

    @classmethod
    def close(cls):
        if cls._client:
            cls._client.close()
            cls._client = None
            cls._db = None
