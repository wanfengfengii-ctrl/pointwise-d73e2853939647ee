from dataclasses import asdict, dataclass

from http_json import ApiError, require_array, require_object, require_text


@dataclass(frozen=True, slots=True)
class Example:
    sample_id: str
    name: str
    text: str

    def to_dict(self):
        return asdict(self)


def collect_examples(raw_examples):
    examples = {}
    for item in require_array(raw_examples, 'examples'):
        row = require_object(item)
        example = Example(
            require_text(row.get('sample_id'), 'sample_id'),
            require_text(row.get('name'), 'name'),
            require_text(row.get('text'), 'text'),
        )
        if example.sample_id in examples:
            raise ApiError(400, 'duplicate_sample_id')
        examples[example.sample_id] = example
    if not examples:
        raise ApiError(400, 'empty_examples')
    return examples
