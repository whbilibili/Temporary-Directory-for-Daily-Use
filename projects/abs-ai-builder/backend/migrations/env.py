from alembic import context

from abs_builder.persistence.database import create_database_engine
from abs_builder.persistence.models import metadata
from abs_builder.settings import Settings

settings = Settings()
database_path = settings.resolve_path(settings.database_path)

if context.is_offline_mode():
    context.configure(
        dialect_name="sqlite", target_metadata=metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = create_database_engine(database_path)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection, target_metadata=metadata, render_as_batch=True
            )
            with context.begin_transaction():
                context.run_migrations()
            connection.commit()
    finally:
        engine.dispose()
