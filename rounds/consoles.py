from http_json import ApiError, require_text
from rounds.participants import require_participant


def bind_consoles(connection, round_id, roster):
    bindings = {}
    for learner_id, raw_consoles in roster.items():
        if not raw_consoles:
            raise ApiError(400, 'empty_consoles')
        for value in raw_consoles:
            console_id = require_text(value, 'console_id')
            if console_id in bindings:
                raise ApiError(409, 'console_binding_conflict')
            bindings[console_id] = learner_id
    connection.executemany(
        'INSERT INTO console_bindings (round_id, console_id, learner_id) VALUES (?, ?, ?)',
        ((round_id, console_id, learner_id) for console_id, learner_id in bindings.items()),
    )


def require_bound_console(connection, round_id, learner_id, console_id):
    require_participant(connection, round_id, learner_id)
    binding = connection.execute(
        'SELECT learner_id FROM console_bindings WHERE round_id = ? AND console_id = ?',
        (round_id, console_id),
    ).fetchone()
    if binding is None or binding['learner_id'] != learner_id:
        raise ApiError(409, 'console_not_bound_to_learner')


def list_console_bindings(connection, round_id):
    rows = connection.execute(
        'SELECT console_id, learner_id FROM console_bindings WHERE round_id = ? ORDER BY console_id',
        (round_id,),
    )
    return [dict(row) for row in rows]
