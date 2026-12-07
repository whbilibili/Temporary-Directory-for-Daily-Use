import sqlite3
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine


def create_database_engine(path: Path, *, read_only: bool = False) -> Engine:
    if read_only:
        url = URL.create(
            "sqlite+pysqlite",
            database=path.resolve().as_uri(),
            query={"mode": "ro", "uri": "true"},
        )
    else:
        url = URL.create("sqlite+pysqlite", database=str(path.resolve()))
    engine = create_engine(url, connect_args={"autocommit": False})

    @event.listens_for(engine, "connect")
    def configure(connection: sqlite3.Connection, _: object) -> None:
        connection.autocommit = True
        try:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 3000")
        finally:
            connection.autocommit = False

    return engine
