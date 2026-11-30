import os

from alembic import context

from apps.api.database import Base, database_engine

url = os.getenv("DATABASE_URL") or context.config.get_main_option("sqlalchemy.url")
if not url:
    raise ValueError("Set DATABASE_URL to a SQLite URL.")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with database_engine(url).connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
