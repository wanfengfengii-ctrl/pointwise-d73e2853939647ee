import json


def get_issue_request(connection, round_id, request_id):
    row = connection.execute('''
        SELECT learner_id, console_id, candidates_json, status, grant_json
        FROM issue_requests WHERE round_id = ? AND request_id = ?
    ''', (round_id, request_id)).fetchone()
    if row is None:
        return None
    return {
        'learner_id': row['learner_id'],
        'console_id': row['console_id'],
        'candidates': json.loads(row['candidates_json']),
        'status': row['status'],
        'grant': json.loads(row['grant_json']) if row['grant_json'] is not None else None,
    }


def get_grant(connection, round_id, grant_id):
    request = get_issue_request(connection, round_id, grant_id)
    return request['grant'] if request is not None else None


def get_grant_outcome(connection, round_id, grant_id):
    row = connection.execute('''
        SELECT outcome_json FROM grant_evidence WHERE round_id = ? AND grant_id = ?
    ''', (round_id, grant_id)).fetchone()
    return json.loads(row['outcome_json']) if row is not None else None


def get_learner_evidence(connection, round_id, learner_id):
    rows = connection.execute('''
        SELECT requests.candidates_json, evidence.outcome_json
        FROM issue_requests AS requests
        LEFT JOIN grant_evidence AS evidence
          ON evidence.round_id = requests.round_id AND evidence.grant_id = requests.request_id
        WHERE requests.round_id = ? AND requests.learner_id = ? AND requests.status = 'issued'
    ''', (round_id, learner_id))
    confirmed = set()
    outstanding = []
    for row in rows:
        if row['outcome_json'] is None:
            outstanding.append(tuple(json.loads(row['candidates_json'])))
            continue
        outcome = json.loads(row['outcome_json'])
        if outcome['status'] == 'displayed':
            confirmed.add(outcome['receipt']['sample_id'])
    return confirmed, outstanding


def list_round_grants(connection, round_id):
    rows = connection.execute('''
        SELECT requests.grant_json, evidence.outcome_json
        FROM issue_requests AS requests
        LEFT JOIN grant_evidence AS evidence
          ON evidence.round_id = requests.round_id AND evidence.grant_id = requests.request_id
        WHERE requests.round_id = ? AND requests.status = 'issued'
        ORDER BY requests.request_id
    ''', (round_id,))
    return [
        (json.loads(row['grant_json']),
         json.loads(row['outcome_json']) if row['outcome_json'] is not None else None)
        for row in rows
    ]
