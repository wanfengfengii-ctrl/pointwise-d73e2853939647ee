import sqlite3
from contextlib import closing, contextmanager


def open_office_store(path):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


@contextmanager
def office_write(path):
    with closing(open_office_store(path)) as connection:
        connection.execute('BEGIN IMMEDIATE')
        with connection:
            yield connection
