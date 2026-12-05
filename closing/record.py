from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ClosingRecord:
    record_id: str
    round_id: str
    lesson_id: int
    request_id: str
    entries: tuple[dict, ...]

    def to_dict(self):
        return {
            'status': 'sealed', 'record_id': self.record_id, 'round_id': self.round_id,
            'lesson_id': self.lesson_id, 'request_id': self.request_id,
            'entries': list(self.entries),
        }


def build_record(round_id, lesson_id, request_id, evidence):
    by_receipt = {}
    for entry in evidence:
        if entry['status'] == 'displayed':
            by_receipt.setdefault(entry['receipt']['receipt_id'], entry)
    ordered = sorted(by_receipt.values(), key=lambda entry: entry['receipt']['sequence'])
    return ClosingRecord(f'closing:{round_id}', round_id, lesson_id, request_id, tuple(ordered))
