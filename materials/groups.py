from dataclasses import dataclass

from http_json import ApiError, require_array, require_object, require_text


@dataclass(frozen=True, slots=True)
class SolutionGroup:
    group_id: str
    members: frozenset[str]

    def to_dict(self):
        return {'group_id': self.group_id, 'members': sorted(self.members)}


def validate_groups(raw_groups, examples):
    groups = {}
    for item in require_array(raw_groups, 'groups'):
        row = require_object(item)
        group_id = require_text(row.get('group_id'), 'group_id')
        member_list = require_array(row.get('members'), 'members')
        members = frozenset(require_text(value, 'sample_id') for value in member_list)
        if not members:
            raise ApiError(400, 'empty_group')
        if members.difference(examples):
            raise ApiError(400, 'unknown_group_member')
        if group_id in groups:
            raise ApiError(400, 'duplicate_group_id')
        groups[group_id] = SolutionGroup(group_id, members)
    return tuple(groups.values())
