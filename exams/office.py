from http_json import ApiError, require_text
from rounds.office_store import office_write
from rounds.state import require_open_round

from exams.receipts import (
    answer_receipt,
    get_answer,
    get_request,
    get_reveal,
    has_successful_prepare,
    require_exam,
    save_request,
)


def _pending(kind, request_id):
    return {'status': 'pending', 'kind': kind, 'request_id': request_id}


def _ready(request_id):
    return {'status': 'ready', 'request_id': request_id}


def _replay(previous, params):
    if previous['params'] != params:
        raise ApiError(409, 'exam_request_conflict')
    if previous['status'] == 'done':
        return previous['result'], True
    return previous['result'], False


def prepare_exam(path, round_id, learner_id, request_id, client):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    request_id = require_text(request_id, 'request_id')
    params = {'learner_id': learner_id}
    with office_write(path) as connection:
        previous = get_request(connection, round_id, 'prepare', request_id)
        if previous is not None:
            result, settled = _replay(previous, params)
            if settled:
                return result
        else:
            exam = require_exam(connection, round_id)
            require_open_round(connection, round_id)
            if exam['learner_id'] != learner_id:
                raise ApiError(409, 'exam_learner_conflict')

        exam = require_exam(connection, round_id)
        pack = {
            'round_id': round_id,
            'learner_id': exam['learner_id'],
            'console_id': exam['console_id'],
            'explanation': exam['explanation'],
        }
        installed = client.install_exam_pack(pack)
        if not installed:
            # The site might keep an older pack and accept an offline first
            # submission, so readiness cannot be confirmed yet.
            result = _pending('prepare', request_id)
            save_request(connection, round_id, 'prepare', request_id, learner_id,
                         params, 'pending', result)
            return result

        known = get_answer(connection, round_id)
        if known is not None and known['source'] == 'office':
            # Make sure a restarted console cannot claim the formal-paper slot
            # with a different submission before we inspect its state.
            client.deliver_exam_answer(known)

        envelope = client.get_exam_answer(round_id)
        if envelope is not None and envelope.get('answer_receipt') is not None:
            site_answer = envelope['answer_receipt']
            if known is not None and known == site_answer:
                # The same formal paper is already known to the office, so the
                # designated console's offline first submission is settled.
                result = _ready(request_id)
                save_request(connection, round_id, 'prepare', request_id, learner_id,
                             params, 'done', result)
                return result
            # The designated console holds a paper the office has not verified yet.
            result = _pending('prepare', request_id)
            save_request(connection, round_id, 'prepare', request_id, learner_id,
                         params, 'pending', result)
            return result

        result = _ready(request_id)
        save_request(connection, round_id, 'prepare', request_id, learner_id,
                     params, 'done', result)
        return result


def submit_office_answer(path, round_id, learner_id, request_id, answer, client):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    request_id = require_text(request_id, 'request_id')
    answer = require_text(answer, 'answer')
    params = {'learner_id': learner_id, 'answer': answer}
    with office_write(path) as connection:
        previous = get_request(connection, round_id, 'office_submit', request_id)
        if previous is not None:
            result, settled = _replay(previous, params)
            if settled:
                return result
        else:
            exam = require_exam(connection, round_id)
            require_open_round(connection, round_id)
            if exam['learner_id'] != learner_id:
                raise ApiError(409, 'exam_learner_conflict')

        exam = require_exam(connection, round_id)
        existing = get_answer(connection, round_id)
        if existing is not None:
            raise ApiError(409, 'answer_already_submitted')

        envelope = client.get_exam_answer(round_id)
        if envelope is not None and envelope.get('answer_receipt') is not None:
            raise ApiError(409, 'answer_already_submitted')
        if envelope is None and has_successful_prepare(connection, round_id):
            # A pack is known to be installed but the site cannot be consulted.
            # An offline first submission cannot be ruled out.
            result = _pending('office_submit', request_id)
            save_request(connection, round_id, 'office_submit', request_id, learner_id,
                         params, 'pending', result)
            return result

        receipt = answer_receipt(round_id, learner_id, request_id, answer, 'office')
        connection.execute('''
            INSERT INTO exam_answers
              (round_id, answer_id, learner_id, request_id, answer, source)
            VALUES (:round_id, :answer_id, :learner_id, :request_id, :answer, 'office')
        ''', receipt)
        client.deliver_exam_answer(receipt)
        result = {'status': 'submitted', 'answer_receipt': receipt}
        save_request(connection, round_id, 'office_submit', request_id, learner_id,
                     params, 'done', result)
        return result


def _ingest_answer(connection, exam, site_answer):
    if not isinstance(site_answer, dict):
        return
    required = ('answer_id', 'round_id', 'learner_id', 'request_id', 'answer', 'source')
    if any(not isinstance(site_answer.get(key), str) or not site_answer[key].strip()
           for key in required):
        return
    if (site_answer['round_id'] != exam['round_id']
            or site_answer['learner_id'] != exam['learner_id']
            or site_answer['source'] not in ('office', 'console')):
        return
    existing = get_answer(connection, exam['round_id'])
    if existing is not None:
        if existing != site_answer:
            raise ApiError(409, 'answer_conflict')
        return
    connection.execute('''
        INSERT INTO exam_answers
          (round_id, answer_id, learner_id, request_id, answer, source)
        VALUES (:round_id, :answer_id, :learner_id, :request_id, :answer, :source)
    ''', site_answer)


def _ingest_reveal(connection, exam, site_reveal):
    if not isinstance(site_reveal, dict):
        return None
    required = ('receipt_id', 'round_id', 'learner_id', 'console_id', 'request_id',
                'answer_id', 'explanation')
    if any(not isinstance(site_reveal.get(key), str) or not site_reveal[key].strip()
           for key in required):
        return None
    if (site_reveal['round_id'] != exam['round_id']
            or site_reveal['learner_id'] != exam['learner_id']
            or site_reveal['console_id'] != exam['console_id']):
        return None
    answer = get_answer(connection, exam['round_id'])
    if answer is None or site_reveal['answer_id'] != answer['answer_id']:
        return None
    if site_reveal['explanation'] != exam['explanation']:
        return None
    existing = get_reveal(connection, exam['round_id'])
    if existing is not None:
        if existing != site_reveal:
            raise ApiError(409, 'reveal_conflict')
        return existing
    connection.execute('''
        INSERT INTO exam_reveals
          (round_id, receipt_id, learner_id, console_id, request_id, answer_id, explanation)
        VALUES (:round_id, :receipt_id, :learner_id, :console_id, :request_id,
                :answer_id, :explanation)
    ''', site_reveal)
    return get_reveal(connection, exam['round_id'])


def reconcile_exam(path, round_id, learner_id, client):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    with office_write(path) as connection:
        exam = require_exam(connection, round_id)
        if exam['learner_id'] != learner_id:
            raise ApiError(409, 'exam_learner_conflict')

        answer = get_answer(connection, round_id)
        if answer is None:
            envelope = client.get_exam_answer(round_id)
            if envelope is not None and envelope.get('answer_receipt') is not None:
                _ingest_answer(connection, exam, envelope['answer_receipt'])
                answer = get_answer(connection, round_id)
        elif answer['source'] == 'office':
            # The designated console must only reveal against this copy.
            client.deliver_exam_answer(answer)

        reveal = get_reveal(connection, round_id)
        if reveal is None:
            envelope = client.get_exam_reveal(round_id)
            if envelope is not None and envelope.get('reveal_receipt') is not None:
                reveal = _ingest_reveal(connection, exam, envelope['reveal_receipt'])

        answer = get_answer(connection, round_id)
        reveal = get_reveal(connection, round_id)
        if answer is not None and reveal is not None:
            return {'status': 'verified', 'answer_receipt': answer, 'reveal_receipt': reveal}
        result = {'status': 'pending', 'round_id': round_id, 'learner_id': learner_id}
        if answer is not None:
            result['answer_receipt'] = answer
        if reveal is not None:
            result['reveal_receipt'] = reveal
        return result


def lookup_exam_request(path, round_id, learner_id, kind, request_id):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    kind = require_text(kind, 'kind')
    request_id = require_text(request_id, 'request_id')
    if kind not in ('prepare', 'office_submit'):
        raise ApiError(400, 'invalid_kind')
    with office_write(path) as connection:
        exam = require_exam(connection, round_id)
        if exam['learner_id'] != learner_id:
            raise ApiError(409, 'exam_learner_conflict')
        previous = get_request(connection, round_id, kind, request_id)
        if previous is None:
            raise ApiError(404, 'unknown_exam_request')
        return dict(previous['result'])
