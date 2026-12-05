from http_json import ApiError, require_array, require_object, require_text


def register_participants(connection, round_id, raw_participants):
    participants = require_array(raw_participants, 'participants')
    if not participants:
        raise ApiError(400, 'empty_participants')
    roster = {}
    for participant in participants:
        row = require_object(participant)
        learner_id = require_text(row.get('learner_id'), 'learner_id')
        if learner_id in roster:
            raise ApiError(409, 'duplicate_learner')
        roster[learner_id] = require_array(row.get('consoles'), 'consoles')
    connection.executemany(
        'INSERT INTO participants (round_id, learner_id) VALUES (?, ?)',
        ((round_id, learner_id) for learner_id in roster),
    )
    return roster


def require_participant(connection, round_id, learner_id):
    participant = connection.execute(
        'SELECT 1 FROM participants WHERE round_id = ? AND learner_id = ?',
        (round_id, learner_id),
    ).fetchone()
    if participant is None:
        raise ApiError(404, 'unknown_participant')
