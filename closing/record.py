from dataclasses import dataclass

from closing.readiness import get_exam_receipts


@dataclass(frozen=True, slots=True)
class ClosingRecord:
    record_id: str
    round_id: str
    lesson_id: int
    request_id: str
    entries: tuple[dict, ...]
    exam: dict | None = None

    def to_dict(self):
        result = {
            'status': 'sealed', 'record_id': self.record_id, 'round_id': self.round_id,
            'lesson_id': self.lesson_id, 'request_id': self.request_id,
            'entries': list(self.entries),
        }
        if self.exam is not None:
            result['exam'] = self.exam
        return result


def build_record(round_id, lesson_id, request_id, evidence, exam_state=None):
    by_receipt = {}
    for entry in evidence:
        if entry['status'] == 'displayed':
            by_receipt.setdefault(entry['receipt']['receipt_id'], entry)
    ordered = sorted(by_receipt.values(), key=lambda entry: entry['receipt']['sequence'])
    exam = get_exam_receipts(exam_state, round_id) if exam_state is not None else None
    return ClosingRecord(
        f'closing:{round_id}', round_id, lesson_id, request_id, tuple(ordered), exam,
    )
