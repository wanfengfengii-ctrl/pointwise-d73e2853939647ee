from dataclasses import dataclass

from http_json import ApiError, encode_json, require_array, require_text
from issuance.eligibility import EligibilityVerdict, classify_request
from issuance.queries import get_issue_request, get_learner_evidence
from materials.examples import Example
from materials.queries import get_lesson
from rounds.consoles import require_bound_console
from rounds.office_store import office_write
from rounds.state import require_open_round


@dataclass(frozen=True, slots=True)
class Grant:
    round_id: str
    grant_id: str
    learner_id: str
    console_id: str
    lesson_id: int
    examples: tuple[Example, ...]

    def to_dict(self):
        return {
            'round_id': self.round_id,
            'grant_id': self.grant_id,
            'learner_id': self.learner_id,
            'console_id': self.console_id,
            'lesson_id': self.lesson_id,
            'examples': [example.to_dict() for example in self.examples],
        }


def initialize_issue_schema(connection):
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS issue_requests (
            round_id TEXT NOT NULL,
            request_id TEXT NOT NULL,
            learner_id TEXT NOT NULL,
            console_id TEXT NOT NULL,
            candidates_json TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('issued', 'pending', 'denied')),
            grant_json TEXT,
            PRIMARY KEY (round_id, request_id),
            FOREIGN KEY (round_id, learner_id) REFERENCES participants (round_id, learner_id),
            FOREIGN KEY (round_id, console_id) REFERENCES console_bindings (round_id, console_id),
            CHECK ((status = 'issued') = (grant_json IS NOT NULL))
        );
        CREATE INDEX IF NOT EXISTS learner_issue_status
            ON issue_requests (round_id, learner_id, status);
        CREATE TABLE IF NOT EXISTS grant_evidence (
            round_id TEXT NOT NULL,
            grant_id TEXT NOT NULL,
            receipt_id TEXT,
            sequence INTEGER,
            outcome_json TEXT NOT NULL,
            PRIMARY KEY (round_id, grant_id),
            FOREIGN KEY (round_id, grant_id) REFERENCES issue_requests (round_id, request_id),
            UNIQUE (round_id, receipt_id),
            UNIQUE (round_id, sequence)
        );
    ''')


def issue_grant(path, round_id, learner_id, console_id, request_id, raw_candidates):
    round_id = require_text(round_id, 'round_id')
    learner_id = require_text(learner_id, 'learner_id')
    console_id = require_text(console_id, 'console_id')
    request_id = require_text(request_id, 'request_id')
    candidates = [
        require_text(value, 'sample_id')
        for value in require_array(raw_candidates, 'candidates')
    ]
    if not candidates or len(candidates) != len(set(candidates)):
        raise ApiError(400, 'invalid_candidates')

    with office_write(path) as connection:
        previous = get_issue_request(connection, round_id, request_id)
        if previous is not None:
            original = (previous['learner_id'], previous['console_id'], previous['candidates'])
            if original != (learner_id, console_id, candidates):
                raise ApiError(409, 'issue_request_conflict')
            if previous['status'] != EligibilityVerdict.PENDING:
                return issue_result(request_id, previous['status'], previous['grant'])

        current = require_open_round(connection, round_id)
        require_bound_console(connection, round_id, learner_id, console_id)
        lesson = get_lesson(connection, current['lesson_id'])
        if any(sample_id not in lesson.examples for sample_id in candidates):
            raise ApiError(400, 'unknown_candidate')
        confirmed, outstanding = get_learner_evidence(connection, round_id, learner_id)
        verdict = classify_request(lesson.groups, confirmed, outstanding, candidates)
        grant = None
        if verdict == EligibilityVerdict.ISSUED:
            grant = Grant(
                round_id, request_id, learner_id, console_id, lesson.lesson_id,
                tuple(lesson.examples[sample_id] for sample_id in candidates),
            ).to_dict()
        connection.execute('''
            INSERT INTO issue_requests
              (round_id, request_id, learner_id, console_id, candidates_json, status, grant_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (round_id, request_id) DO UPDATE SET
                status = excluded.status, grant_json = excluded.grant_json
        ''', (round_id, request_id, learner_id, console_id, encode_json(candidates),
              verdict, encode_json(grant) if grant is not None else None))
        return issue_result(request_id, verdict, grant)


def issue_result(request_id, status, grant):
    result = {'status': status, 'request_id': request_id}
    if grant is not None:
        result['grant'] = grant
    return result
