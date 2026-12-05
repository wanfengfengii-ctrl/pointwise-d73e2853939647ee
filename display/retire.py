from display.console_store import display_write
from display.install import get_installed_grant
from display.receipts import lookup_outcome
from http_json import ApiError, require_text


def retire_grant(path, round_id, grant_id, request_id):
    round_id = require_text(round_id, 'round_id')
    grant_id = require_text(grant_id, 'grant_id')
    request_id = require_text(request_id, 'request_id')
    with display_write(path) as connection:
        request = connection.execute('''
            SELECT grant_id FROM retirement_requests WHERE round_id = ? AND request_id = ?
        ''', (round_id, request_id)).fetchone()
        if request is None:
            connection.execute('INSERT INTO retirement_requests VALUES (?, ?, ?)',
                               (round_id, request_id, grant_id))
        elif request['grant_id'] != grant_id:
            raise ApiError(409, 'retire_request_conflict')

        outcome = lookup_outcome(connection, round_id, grant_id)
        if outcome.status != 'pending':
            return outcome
        if get_installed_grant(connection, round_id, grant_id) is None:
            return outcome
        connection.execute('''
            INSERT INTO terminal_outcomes (round_id, grant_id, status) VALUES (?, ?, 'unused')
        ''', (round_id, grant_id))
        return lookup_outcome(connection, round_id, grant_id)
