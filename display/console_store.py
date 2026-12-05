import sqlite3
from contextlib import closing, contextmanager


def open_display_store(path):
    connection = sqlite3.connect(path, timeout=5, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def initialize_display_schema(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS installed_grants (
            round_id TEXT NOT NULL,
            grant_id TEXT NOT NULL,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            PRIMARY KEY (round_id, grant_id)
        );
        CREATE TABLE IF NOT EXISTS terminal_outcomes (
            round_id TEXT NOT NULL,
            grant_id TEXT NOT NULL,
            status TEXT NOT NULL,
            sequence INTEGER,
            sample_id TEXT,
            name TEXT,
            text TEXT,
            PRIMARY KEY (round_id, grant_id),
            FOREIGN KEY (round_id, grant_id) REFERENCES installed_grants (round_id, grant_id),
            UNIQUE (round_id, sequence),
            CHECK (
                (status = 'unused' AND sequence IS NULL AND sample_id IS NULL
                    AND name IS NULL AND text IS NULL)
                OR
                (status = 'displayed' AND sequence IS NOT NULL AND sequence > 0
                    AND sample_id IS NOT NULL AND name IS NOT NULL AND text IS NOT NULL)
            )
        );
        CREATE TABLE IF NOT EXISTS display_sequences (
            round_id TEXT PRIMARY KEY,
            last_sequence INTEGER NOT NULL CHECK (last_sequence > 0)
        );
        CREATE TABLE IF NOT EXISTS retirement_requests (
            round_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            grant_id TEXT NOT NULL,
            PRIMARY KEY (round_id, request_id)
        );
    ''')


@contextmanager
def display_write(path):
    with closing(open_display_store(path)) as connection:
        connection.execute('BEGIN IMMEDIATE')
        with connection:
            yield connection


def next_display_sequence(connection, round_id):
    row = connection.execute('''
        INSERT INTO display_sequences (round_id, last_sequence) VALUES (?, 1)
        ON CONFLICT (round_id) DO UPDATE SET last_sequence = last_sequence + 1
        RETURNING last_sequence
    ''', (round_id,)).fetchone()
    return row['last_sequence']
