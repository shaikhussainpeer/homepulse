
import os
import sqlite3
from contextlib import contextmanager

from config import Config


DATABASE_PATH = Config.DATABASE


@contextmanager
def get_db():
    """
    Open a database connection.
    Automatically commit successful operations
    and roll back if an error occurs.
    """

    database_directory = os.path.dirname(DATABASE_PATH)

    if database_directory:
        os.makedirs(database_directory, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def init_db():
    """
    Create HomePulse tables if they do not already exist.
    Existing records are preserved.
    """

    with get_db() as db:

        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS appliances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            wattage REAL NOT NULL,
            hours REAL NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 1,

            FOREIGN KEY(user_id)
            REFERENCES users(id)
            ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS budgets (
            user_id INTEGER PRIMARY KEY,
            amount REAL NOT NULL,

            FOREIGN KEY(user_id)
            REFERENCES users(id)
            ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS devices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            status TEXT DEFAULT 'Simulated',

            FOREIGN KEY(user_id)
            REFERENCES users(id)
            ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            completed INTEGER DEFAULT 0,

            FOREIGN KEY(user_id)
            REFERENCES users(id)
            ON DELETE CASCADE
        );
        """)

        # Promote only the account whose email is configured
        # in the private ADMIN_EMAIL environment variable.
        admin_email = Config.ADMIN_EMAIL

        if admin_email:
            db.execute(
                """
                UPDATE users
                SET role = 'admin'
                WHERE LOWER(email) = ?
                """,
                (admin_email,)
            )


def get_user_by_id(user_id):
    """Return a user by their database ID."""

    with get_db() as db:
        return db.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()


def get_user_by_email(email):
    """Return a user by their email address."""

    with get_db() as db:
        return db.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?",
            (email.strip().lower(),)
        ).fetchone()


def get_all_users():
    """Return all registered users."""

    with get_db() as db:
        return db.execute(
            """
            SELECT id, name, email, role, created_at
            FROM users
            ORDER BY id DESC
            """
        ).fetchall()


def get_database_stats():
    """Return basic HomePulse database statistics."""

    with get_db() as db:

        users = db.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        appliances = db.execute(
            "SELECT COUNT(*) FROM appliances"
        ).fetchone()[0]

        devices = db.execute(
            "SELECT COUNT(*) FROM devices"
        ).fetchone()[0]

        challenges = db.execute(
            "SELECT COUNT(*) FROM challenges"
        ).fetchone()[0]

    return {
        "users": users,
        "appliances": appliances,
        "devices": devices,
        "challenges": challenges
    }
