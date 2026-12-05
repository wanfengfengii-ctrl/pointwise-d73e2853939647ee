from enum import StrEnum


class EligibilityVerdict(StrEnum):
    ISSUED = 'issued'
    DENIED = 'denied'
    PENDING = 'pending'


def possible_seen_sets(confirmed, outstanding):
    possibilities = {frozenset(confirmed)}
    for choices in outstanding:
        # Expand only the sets from before this voucher. The unchanged sets
        # represent its unused outcome.
        with_choice = {
            seen | {sample_id}
            for seen in possibilities
            for sample_id in choices
        }
        possibilities.update(with_choice)
    return possibilities


def classify_request(groups, confirmed, outstanding, candidates):
    found_safe = False
    found_unsafe = False
    for seen in possible_seen_sets(confirmed, outstanding):
        unsafe = any(
            group.members <= seen | {sample_id}
            for sample_id in candidates
            for group in groups
        )
        if unsafe:
            found_unsafe = True
        else:
            found_safe = True
        if found_safe and found_unsafe:
            return EligibilityVerdict.PENDING
    if found_unsafe:
        return EligibilityVerdict.DENIED
    return EligibilityVerdict.ISSUED
