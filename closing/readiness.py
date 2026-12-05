from exams.receipts import get_answer, get_exam, get_reveal
from issuance.queries import list_round_grants


def collect_closing_evidence(connection, round_id):
    unsettled = []
    evidence = []
    for grant, outcome in list_round_grants(connection, round_id):
        if outcome is None:
            unsettled.append(grant['grant_id'])
        else:
            evidence.append(outcome)
    return unsettled, evidence


def get_unsettled_grants(connection, round_id):
    unsettled, _ = collect_closing_evidence(connection, round_id)
    return unsettled


def collect_exam_requirements(connection, round_id):
    """Return the missing exam pieces, or None when the round has no exam."""
    exam = get_exam(connection, round_id)
    if exam is None:
        return None
    missing = []
    if get_answer(connection, round_id) is None:
        missing.append('answer')
    if get_reveal(connection, round_id) is None:
        missing.append('reveal')
    return {'learner_id': exam['learner_id'], 'missing': missing} if missing else None


def get_exam_receipts(connection, round_id):
    answer = get_answer(connection, round_id)
    reveal = get_reveal(connection, round_id)
    if answer is None or reveal is None:
        return None
    return {'answer_receipt': answer, 'reveal_receipt': reveal}
