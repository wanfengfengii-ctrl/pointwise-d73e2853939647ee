import json
from dataclasses import dataclass

from materials.examples import Example
from materials.groups import SolutionGroup


@dataclass(frozen=True, slots=True)
class LessonSnapshot:
    lesson_id: int
    examples: dict[str, Example]
    groups: tuple[SolutionGroup, ...]

    def to_dict(self):
        return {
            'lesson_id': self.lesson_id,
            'examples': [example.to_dict() for example in self.examples.values()],
            'groups': [group.to_dict() for group in self.groups],
        }


def get_lesson(connection, lesson_id):
    row = connection.execute(
        'SELECT examples_json, groups_json FROM lessons WHERE lesson_id = ?',
        (lesson_id,),
    ).fetchone()
    if row is None:
        return None
    examples = {
        raw['sample_id']: Example(**raw) for raw in json.loads(row['examples_json'])
    }
    groups = tuple(
        SolutionGroup(group['group_id'], frozenset(group['members']))
        for group in json.loads(row['groups_json'])
    )
    return LessonSnapshot(lesson_id, examples, groups)
