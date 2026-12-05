from http_json import encode_json
from materials.examples import collect_examples
from materials.groups import validate_groups
from materials.queries import LessonSnapshot
from rounds.office_store import office_write


def initialize_material_schema(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS lessons (
            lesson_id INTEGER PRIMARY KEY,
            examples_json TEXT NOT NULL,
            groups_json TEXT NOT NULL
        )
    ''')


def publish_lesson(path, raw_examples, raw_groups):
    examples = collect_examples(raw_examples)
    groups = validate_groups(raw_groups, examples)
    example_data = [example.to_dict() for example in examples.values()]
    group_data = [group.to_dict() for group in groups]
    with office_write(path) as connection:
        cursor = connection.execute(
            'INSERT INTO lessons (examples_json, groups_json) VALUES (?, ?)',
            (encode_json(example_data), encode_json(group_data)),
        )
        return LessonSnapshot(cursor.lastrowid, examples, groups)
