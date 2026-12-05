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
