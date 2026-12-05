from closing.history import get_round_record
from closing.readiness import collect_closing_evidence
from closing.record import build_record
from http_json import encode_json, require_text
from rounds.office_store import office_write
from rounds.state import close_round, require_open_round


def initialize_record_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS closing_records (
            record_id TEXT PRIMARY KEY,
            round_id TEXT NOT NULL UNIQUE REFERENCES rounds (round_id),
            record_json TEXT NOT NULL
        )
    ''')


def seal_round(path, round_id, request_id):
    round_id = require_text(round_id, 'round_id')
    request_id = require_text(request_id, 'request_id')
    with office_write(path) as connection:
        original = get_round_record(connection, round_id)
        if original is not None:
            return original

        current = require_open_round(connection, round_id)
        unsettled, evidence = collect_closing_evidence(connection, round_id)
        if unsettled:
            return {
                'status': 'pending', 'round_id': round_id, 'request_id': request_id,
                'unsettled': unsettled,
            }

        record = build_record(round_id, current['lesson_id'], request_id, evidence).to_dict()
        connection.execute(
            'INSERT INTO closing_records (record_id, round_id, record_json) VALUES (?, ?, ?)',
            (record['record_id'], round_id, encode_json(record)),
        )
        close_round(connection, round_id)
        return record
