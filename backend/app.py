import os

from dotenv import load_dotenv
from flask import Flask
from sqlalchemy import text

from config import Config
from models import db
from routes import register_routes

load_dotenv()


def ensure_schema(app):
    """Apply lightweight idempotent schema updates for existing SQLite databases."""
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db.create_all()

    columns = {
        row[1]
        for row in db.session.execute(text("PRAGMA table_info(books)")).fetchall()
    }
    if "status" not in columns:
        db.session.execute(
            text("ALTER TABLE books ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'Available'")
        )
        db.session.commit()

    default_img_path = os.path.join(app.config["UPLOAD_FOLDER"], "default.jpg")
    if not os.path.exists(default_img_path):
        db.session.execute(
            text("UPDATE books SET image = NULL WHERE image = 'default.jpg'")
        )
        db.session.commit()


# ============================================
# CREATE APPLICATION
# ============================================

def create_app(test_config=None):
    """Create and configure the BookStreet Flask application."""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static"
    )

    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    with app.app_context():
        ensure_schema(app)

    register_routes(app)

    return app


app = create_app()


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(debug=debug_mode)
