
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # Set a strong SECRET_KEY in your deployment environment.
    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        "development-only-change-before-deployment"
    )

    # Keep the existing database in the repository root.
    # This avoids changing its location during the restructuring.
    DATABASE = os.environ.get(
        "DATABASE_PATH",
        os.path.join(BASE_DIR, "homepulse.db")
    )

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = (
        os.environ.get("COOKIE_SECURE", "false").lower() == "true"
    )

    PERMANENT_SESSION_LIFETIME = 1800

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

    RATELIMIT_STORAGE_URI = os.environ.get(
        "RATELIMIT_STORAGE_URI",
        "memory://"
    )

    ADMIN_EMAIL = os.environ.get(
        "ADMIN_EMAIL",
        ""
    ).strip().lower()
