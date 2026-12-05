from http_json import ApiError, encode_json, require_positive_int, require_text
from issuance.queries import get_grant, get_grant_outcome
from rounds.office_store import office_write


def verify_outcome(grant, outcome):
    if not isinstance(outcome, dict):
        return None
    status = outcome.get('status')
    if status not in ('displayed', 'unused'):
        return None
    keys = ('round_id', 'grant_id', 'learner_id', 'console_id')
    if any(outcome.get(key) != grant[key] for key in keys):
        return None
    verified = {key: grant[key] for key in keys}
    verified['status'] = status
    receipt = outcome.get('receipt')
    if status == 'unused':
        return verified if receipt is None else None
    if not isinstance(receipt, dict):
        return None
    try:
        receipt_id = require_text(receipt.get('receipt_id'), 'receipt_id')
        sequence = require_positive_int(receipt.get('sequence'), 'sequence')
    except ApiError:
        return None
    for example in grant['examples']:
        if all(receipt.get(key) == value for key, value in example.items()):
            verified['receipt'] = {**example, 'receipt_id': receipt_id, 'sequence': sequence}
            return verified
    return None


def apply_outcome(path, round_id, grant_id, outcome):
    with office_write(path) as connection:
        grant = get_grant(connection, round_id, grant_id)
        if grant is None:
            raise ApiError(404, 'unknown_grant')
        existing = get_grant_outcome(connection, round_id, grant_id)
        verified = verify_outcome(grant, outcome)
        if existing is not None:
            if verified is not None and verified != existing:
                raise ApiError(409, 'outcome_conflict')
            return existing
        if verified is not None:
            receipt = verified.get('receipt', {})
            cursor = connection.execute('''
                INSERT INTO grant_evidence (round_id, grant_id, receipt_id, sequence, outcome_json)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING
            ''', (round_id, grant_id, receipt.get('receipt_id'), receipt.get('sequence'),
                  encode_json(verified)))
            if cursor.rowcount == 1:
                return verified
        return {'status': 'pending', 'round_id': round_id, 'grant_id': grant_id}
