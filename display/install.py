import json

from display.console_store import display_write
from http_json import ApiError, encode_json, require_object, require_positive_int, require_text
from materials.examples import collect_examples


def get_installed_grant(connection, round_id, grant_id):
    row = connection.execute('''
        SELECT payload_json FROM installed_grants WHERE round_id = ? AND grant_id = ?
    ''', (round_id, grant_id)).fetchone()
    return json.loads(row['payload_json']) if row is not None else None


def install_grant(path, raw):
    raw = require_object(raw)
    grant = {
        field: require_text(raw.get(field), field)
        for field in ('round_id', 'grant_id', 'learner_id', 'console_id')
    }
    grant['lesson_id'] = require_positive_int(raw.get('lesson_id'), 'lesson_id')
    grant['examples'] = [
        example.to_dict() for example in collect_examples(raw.get('examples')).values()
    ]
    round_id, grant_id = grant['round_id'], grant['grant_id']
    with display_write(path) as connection:
        original = get_installed_grant(connection, round_id, grant_id)
        if original is None:
            connection.execute('''
                INSERT INTO installed_grants (round_id, grant_id, learner_id, console_id, payload_json)
                VALUES (?, ?, ?, ?, ?)
            ''', (round_id, grant_id, grant['learner_id'], grant['console_id'], encode_json(grant)))
        elif original != grant:
            raise ApiError(409, 'install_conflict')
    return {'status': 'installed', 'round_id': round_id, 'grant_id': grant_id}
