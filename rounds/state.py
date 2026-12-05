from enum import StrEnum

from http_json import ApiError


class RoundStatus(StrEnum):
    OPEN = 'open'
    CLOSED = 'closed'


def get_round(connection, round_id):
    row = connection.execute(
        'SELECT round_id, lesson_id, status FROM rounds WHERE round_id = ?',
        (round_id,),
    ).fetchone()
    if row is None:
        raise ApiError(404, 'unknown_round')
    return dict(row)


def require_open_round(connection, round_id):
    current = get_round(connection, round_id)
    if current['status'] != RoundStatus.OPEN:
        raise ApiError(409, 'round_closed')
    return current


def close_round(connection, round_id):
    require_open_round(connection, round_id)
    connection.execute(
        'UPDATE rounds SET status = ? WHERE round_id = ?',
        (RoundStatus.CLOSED, round_id),
    )
