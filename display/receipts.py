from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class DisplayReceipt:
    receipt_id: str
    sequence: int
    sample_id: str
    name: str
    text: str


@dataclass(frozen=True, slots=True)
class GrantOutcome:
    round_id: str
    grant_id: str
    status: str
    learner_id: str | None = None
    console_id: str | None = None
    receipt: DisplayReceipt | None = None

    def to_dict(self):
        result = {'status': self.status, 'round_id': self.round_id, 'grant_id': self.grant_id}
        if self.status != 'pending':
            result.update(learner_id=self.learner_id, console_id=self.console_id)
        if self.receipt is not None:
            result['receipt'] = asdict(self.receipt)
        return result


def outcome_from_row(row):
    receipt = None
    if row['status'] == 'displayed':
        receipt = DisplayReceipt(
            f"{row['round_id']}:{row['sequence']}", row['sequence'],
            row['sample_id'], row['name'], row['text'],
        )
    return GrantOutcome(
        row['round_id'], row['grant_id'], row['status'], row['learner_id'], row['console_id'], receipt,
    )


def lookup_outcome(connection, round_id, grant_id):
    row = connection.execute('''
        SELECT outcome.*, installed.learner_id, installed.console_id
        FROM terminal_outcomes AS outcome
        JOIN installed_grants AS installed USING (round_id, grant_id)
        WHERE outcome.round_id = ? AND outcome.grant_id = ?
    ''', (round_id, grant_id)).fetchone()
    if row is None:
        return GrantOutcome(round_id, grant_id, 'pending')
    return outcome_from_row(row)


def read_terminal_entries(connection, round_id, console_id=None):
    query = '''
        SELECT outcome.*, installed.learner_id, installed.console_id
        FROM terminal_outcomes AS outcome
        JOIN installed_grants AS installed USING (round_id, grant_id)
        WHERE outcome.round_id = ? AND outcome.status = 'displayed'
    '''
    parameters = [round_id]
    if console_id is not None:
        query += ' AND installed.console_id = ?'
        parameters.append(console_id)
    rows = connection.execute(query + ' ORDER BY outcome.sequence', parameters)
    return [outcome_from_row(row).to_dict() for row in rows]
