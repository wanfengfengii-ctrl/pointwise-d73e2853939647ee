import json

from http_json import ApiError, encode_json


def make_answer_id(round_id):
    return 'answer:' + round_id


def make_receipt_id(round_id):
    return 'reveal:' + round_id


def answer_receipt_from_row(row):
    return {
        'answer_id': row['answer_id'],
        'round_id': row['round_id'],
        'learner_id': row['learner_id'],
        'request_id': row['request_id'],
        'answer': row['answer'],
        'source': row['source'],
    }


def answer_receipt(round_id, learner_id, request_id, answer, source):
    return {
        'answer_id': make_answer_id(round_id),
        'round_id': round_id,
        'learner_id': learner_id,
        'request_id': request_id,
        'answer': answer,
        'source': source,
    }


def reveal_receipt_from_row(row):
    return {
        'receipt_id': row['receipt_id'],
        'round_id': row['round_id'],
        'learner_id': row['learner_id'],
        'console_id': row['console_id'],
        'request_id': row['request_id'],
        'answer_id': row['answer_id'],
        'explanation': row['explanation'],
    }


def reveal_receipt(round_id, learner_id, console_id, request_id, answer_id, explanation):
    return {
        'receipt_id': make_receipt_id(round_id),
        'round_id': round_id,
        'learner_id': learner_id,
        'console_id': console_id,
        'request_id': request_id,
        'answer_id': answer_id,
        'explanation': explanation,
    }


def get_exam(connection, round_id):
    row = connection.execute(
        'SELECT round_id, learner_id, console_id, explanation FROM exams WHERE round_id = ?',
        (round_id,),
    ).fetchone()
    return dict(row) if row is not None else None


def require_exam(connection, round_id):
    exam = get_exam(connection, round_id)
    if exam is None:
        raise ApiError(404, 'unknown_exam')
    return exam


def get_answer(connection, round_id):
    row = connection.execute('''
        SELECT answer_id, round_id, learner_id, request_id, answer, source
        FROM exam_answers WHERE round_id = ?
    ''', (round_id,)).fetchone()
    return answer_receipt_from_row(row) if row is not None else None


def get_reveal(connection, round_id):
    row = connection.execute('''
        SELECT receipt_id, round_id, learner_id, console_id, request_id, answer_id, explanation
        FROM exam_reveals WHERE round_id = ?
    ''', (round_id,)).fetchone()
    return reveal_receipt_from_row(row) if row is not None else None


def get_request(connection, round_id, kind, request_id):
    row = connection.execute('''
        SELECT params_json, status, result_json FROM exam_requests
        WHERE round_id = ? AND kind = ? AND request_id = ?
    ''', (round_id, kind, request_id)).fetchone()
    if row is None:
        return None
    return {
        'params': json.loads(row['params_json']),
        'status': row['status'],
        'result': json.loads(row['result_json']),
    }


def save_request(connection, round_id, kind, request_id, learner_id, params, status, result,
                 console_id=None):
    if console_id is None:
        connection.execute('''
            INSERT INTO exam_requests
              (round_id, kind, request_id, learner_id, params_json, status, result_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (round_id, kind, request_id) DO UPDATE SET
                status = excluded.status, result_json = excluded.result_json
        ''', (round_id, kind, request_id, learner_id, encode_json(params), status,
              encode_json(result)))
        return
    connection.execute('''
        INSERT INTO exam_requests
          (round_id, kind, request_id, learner_id, console_id, params_json, status, result_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (round_id, kind, request_id) DO UPDATE SET
            status = excluded.status, result_json = excluded.result_json
    ''', (round_id, kind, request_id, learner_id, console_id, encode_json(params), status,
          encode_json(result)))


def replay_or_conflict(previous, params):
    """Handle an already-registered operation number before touching other state."""
    if previous['params'] != params:
        raise ApiError(409, 'exam_request_conflict')
    return previous['result']


def has_successful_prepare(connection, round_id):
    row = connection.execute('''
        SELECT 1 FROM exam_requests
        WHERE round_id = ? AND kind = 'prepare' AND status = 'done'
        LIMIT 1
    ''', (round_id,)).fetchone()
    return row is not None
