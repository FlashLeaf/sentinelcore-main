"""Database schema migrations (Alembic).

The server runs upgrade_to_head() at startup, so a database is always on the
latest schema. To change the schema: edit backend/models.py, then

    alembic revision --autogenerate -m "what changed"

review the generated file in backend/migrations/versions/, and commit it.
tests/test_migrations.py fails if the models and migrations differ.
"""
import os

from alembic import command
from alembic.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))


def alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", HERE)
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def upgrade_to_head(url: str) -> None:
    command.upgrade(alembic_config(url), "head")
