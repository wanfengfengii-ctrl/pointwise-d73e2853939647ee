from display.console_store import display_write
from http_json import ApiError, require_object, require_text

from exams.receipts import (
    answer_receipt,
    get_request,
    replay_or_conflict,
    reveal_receipt,
    save_request,
)


def _pending(kind, request_id):
    return {'status': 'pending', 'kind': kind, 'request_id': request_id}


def install_exam_pack(path, raw):
    pack = require_object(raw)
    round_id = require_text(pack.get('round_id'), 'round_id')
    learner_id = require_text(pack.get('learner_id'), 'learner_id')
    console_id = require_text(pack.get('console_id'), 'console_id')
    explanation = require_text(pack.get('explanation'), 'explanation')
    with display_write(path) as connection:
        row = connection.execute(
            'SELECT learner_id, console_id, explanation FROM exam_packs WHERE round_id = ?',
            (round_id,),
        ).fetchone()
        if row is not None:
            if (row['learner_id'], row['console_id'], row['explanation']) != (
                    learner_id, console_id, explanation):
                raise ApiError(409, 'exam_pack_conflict')
        else:
            connection.execute('''
                INSERT INTO exam_packs (round_id, learner_id, console_id, explanation)
                VALUES (?, ?, ?, ?)
            ''', (round_id, learner_id, console_id, explanation))
    return {'status': 'installed', 'round_id': round_id, 'console_id': console_id}


def _require_console_pack(connection, round_id, learner_id, console_id):
    pack = connection.execute('''
        SELECT learner_id, console_id, explanation FROM exam_packs WHERE round_id = ?
    ''', (round_id,)).fetchone()
    if pack is None:
        raise ApiError(404, 'exam_pack_missing')
    if pack['learner_id'] != learner_id:
        raise ApiError(409, 'exam_learner_conflict')
    if pack['console_id'] != console_id:
        raise ApiError(409, 'exam_console_conflict')
    return dict(pack)


def _console_answer(connection, round_id):
    row = connection.execute('''
        SELECT answer_id, round_id, learner_id, request_id, answer, source
        FROM exam_answers WHERE round_id = ?
    ''', (round_id,)).fetchone()
    if row is None:
        return None
    return {
        'answer_id': row['answer_id'],
        'round_id': row['round_id'],
        'learner_id': row['learner_id'],
        'request_id': row['request_id'],
        'answer': row['answer'],
        'source': row['source'],
    }


def store_office_answer(path, raw):
    receipt = require_object(raw)
    required = ('answer_id', 'round_id', 'learner_id', 'request_id', 'answer', 'source')
    for field in required:
        require_text(receipt.get(field), field)
    if receipt['source'] != 'office':
        raise ApiError(400, 'invalid_source')
    with display_write(path) as connection:
        existing = _console_answer(connection, receipt['round_id'])
        if existing is not None:
            if existing != receipt:
                raise ApiError(409, 'answer_conflict')
        else:
            connection.execute('''
                INSERT INTO exam_answers
                  (round_id, answer_id, learner_id, request_id, answer, source)
                VALUES (:round_id, :answer_id, :learner_id, :request_id, :answer, :source)
            ''', receipt)
    return {'status': 'delivered', 'round_id': receipt['round_id']}


def submit_site_answer(path, round_id, learner_id, console_id, request_id, answer):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    console_id = require_text(console_id, 'console_id')
    request_id = require_text(request_id, 'request_id')
    answer = require_text(answer, 'answer')
    params = {'learner_id': learner_id, 'console_id': console_id, 'answer': answer}
    with display_write(path) as connection:
        previous = get_request(connection, round_id, 'site_submit', request_id)
        if previous is not None:
            return replay_or_conflict(previous, params)

        pack = _require_console_pack(connection, round_id, learner_id, console_id)

        existing = _console_answer(connection, round_id)
        if existing is not None:
            raise ApiError(409, 'answer_already_submitted')

        receipt = answer_receipt(round_id, learner_id, request_id, answer, 'console')
        connection.execute('''
            INSERT INTO exam_answers
              (round_id, answer_id, learner_id, request_id, answer, source)
            VALUES (:round_id, :answer_id, :learner_id, :request_id, :answer, 'console')
        ''', receipt)
        result = {'status': 'submitted', 'answer_receipt': receipt}
        save_request(connection, round_id, 'site_submit', request_id, learner_id,
                     params, 'done', result, console_id=console_id)
        return result


def _console_reveal(connection, round_id):
    row = connection.execute('''
        SELECT receipt_id, round_id, learner_id, console_id, request_id, answer_id, explanation
        FROM exam_reveals WHERE round_id = ?
    ''', (round_id,)).fetchone()
    if row is None:
        return None
    return {
        'receipt_id': row['receipt_id'],
        'round_id': row['round_id'],
        'learner_id': row['learner_id'],
        'console_id': row['console_id'],
        'request_id': row['request_id'],
        'answer_id': row['answer_id'],
        'explanation': row['explanation'],
    }


def reveal_exam(path, round_id, learner_id, console_id, request_id, answer_id):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    console_id = require_text(console_id, 'console_id')
    request_id = require_text(request_id, 'request_id')
    answer_id = require_text(answer_id, 'answer_id')
    params = {
        'learner_id': learner_id, 'console_id': console_id, 'answer_id': answer_id,
    }
    with display_write(path) as connection:
        previous = get_request(connection, round_id, 'reveal', request_id)
        if previous is not None:
            if previous['params'] != params:
                raise ApiError(409, 'exam_request_conflict')
            if previous['status'] == 'done':
                return previous['result']

        pack = _require_console_pack(connection, round_id, learner_id, console_id)

        existing = _console_reveal(connection, round_id)
        if existing is not None:
            raise ApiError(409, 'reveal_already_recorded')

        answer = _console_answer(connection, round_id)
        if answer is None:
            # The formal paper has not reached the designated console yet; no
            # explanation leaves this endpoint before a reveal is completed.
            result = _pending('reveal', request_id)
            save_request(connection, round_id, 'reveal', request_id, learner_id,
                         params, 'pending', result, console_id=console_id)
            return result
        if answer['answer_id'] != answer_id:
            raise ApiError(409, 'answer_mismatch')

        receipt = reveal_receipt(
            round_id, learner_id, console_id, request_id,
            answer['answer_id'], pack['explanation'],
        )
        connection.execute('''
            INSERT INTO exam_reveals
              (round_id, receipt_id, learner_id, console_id, request_id, answer_id, explanation)
            VALUES (:round_id, :receipt_id, :learner_id, :console_id, :request_id,
                    :answer_id, :explanation)
        ''', receipt)
        result = {'status': 'revealed', 'reveal_receipt': receipt}
        save_request(connection, round_id, 'reveal', request_id, learner_id,
                     params, 'done', result, console_id=console_id)
        return result


def lookup_site_request(path, round_id, learner_id, console_id, kind, request_id):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    console_id = require_text(console_id, 'console_id')
    kind = require_text(kind, 'kind')
    request_id = require_text(request_id, 'request_id')
    if kind not in ('site_submit', 'reveal'):
        raise ApiError(400, 'invalid_kind')
    with display_write(path) as connection:
        pack = connection.execute(
            'SELECT learner_id, console_id FROM exam_packs WHERE round_id = ?',
            (round_id,),
        ).fetchone()
        if pack is None:
            raise ApiError(404, 'exam_pack_missing')
        if pack['learner_id'] != learner_id or pack['console_id'] != console_id:
            raise ApiError(409, 'exam_console_conflict')
        previous = get_request(connection, round_id, kind, request_id)
        if previous is None:
            raise ApiError(404, 'unknown_exam_request')
        return dict(previous['result'])


def read_answer_for_office(path, round_id):
    with display_write(path) as connection:
        answer = _console_answer(connection, round_id)
    return {'answer_receipt': answer}


def read_reveal_for_office(path, round_id):
    with display_write(path) as connection:
        reveal = _console_reveal(connection, round_id)
    return {'reveal_receipt': reveal}
