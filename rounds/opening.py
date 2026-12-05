from http_json import ApiError, require_positive_int, require_text
from materials.queries import get_lesson
from rounds.consoles import bind_consoles
from rounds.office_store import office_write
from rounds.participants import register_participants
from rounds.state import RoundStatus, get_round


def initialize_round_schema(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS rounds (
            round_id TEXT PRIMARY KEY,
            lesson_id INTEGER NOT NULL REFERENCES lessons (lesson_id),
            status TEXT NOT NULL CHECK (status IN ('open', 'closed'))
        );
        CREATE TABLE IF NOT EXISTS participants (
            round_id TEXT NOT NULL REFERENCES rounds (round_id),
            learner_id TEXT NOT NULL,
            PRIMARY KEY (round_id, learner_id)
        );
        CREATE TABLE IF NOT EXISTS console_bindings (
            round_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            learner_id TEXT NOT NULL,
            PRIMARY KEY (round_id, console_id),
            FOREIGN KEY (round_id, learner_id) REFERENCES participants (round_id, learner_id)
        );
    ''')


def open_round(path, round_id, lesson_id, participants):
    round_id = require_text(round_id, 'round_id')
    lesson_id = require_positive_int(lesson_id, 'lesson_id')
    with office_write(path) as connection:
        if get_lesson(connection, lesson_id) is None:
            raise ApiError(404, 'unknown_lesson')
        cursor = connection.execute(
            'INSERT INTO rounds VALUES (?, ?, ?) ON CONFLICT (round_id) DO NOTHING',
            (round_id, lesson_id, RoundStatus.OPEN),
        )
        if cursor.rowcount != 1:
            raise ApiError(409, 'round_already_exists')
        roster = register_participants(connection, round_id, participants)
        bind_consoles(connection, round_id, roster)
        return get_round(connection, round_id)
