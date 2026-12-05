from tests.support import Lab, sample_ids, scenario


def main():
    with Lab() as lab:
        lesson = lab.prepare()
        issued_a = lab.issue('hint-a', 'A')
        if issued_a['delivery'] != 'installed':
            raise AssertionError(issued_a)
        lab.present('hint-a', 'A')
        lab.reconcile('hint-a')
        choice = lab.issue('choice', 'B', 'X')
        if choice['delivery'] != 'installed':
            raise AssertionError(choice)
        lab.stop_office()
        lab.lose_present_reply('choice', 'X')
        onsite = sample_ids(lab.entries())
        lab.start_office()
        before = lab.issue('hint-c', 'C', console_id='west')['status']
        compatible = lab.issue('hint-d', 'D', console_id='west')['status']
        verified = lab.reconcile('choice')['receipt']['sample_id']
        after = lab.issue('hint-c', 'C', console_id='west')['status']
        actual = {'C_before': before, 'D_before': compatible, 'verified': verified, 'C_after': after}
        expected = {'C_before': 'pending', 'D_before': 'issued', 'verified': 'X', 'C_after': 'issued'}
        if onsite != ['A', 'X'] or actual != expected:
            raise AssertionError({'onsite': onsite, 'decisions': actual})
        lab.present('hint-c', 'C', console_id='west')
        lab.retire('hint-d', 'close-unused-d')
        record = lab.seal('end-class')
        lab.restart_office()
        restored = lab.office('/record', record_id=record['record_id'])
        displayed = sample_ids(restored['entries'])
        if record != restored or displayed != ['A', 'X', 'C']:
            raise AssertionError(restored)
        print(f"课例 {lesson['lesson_id']}，关轮件 {restored['record_id']}")
        for entry in restored['entries']:
            receipt = entry['receipt']
            print(f"{receipt['sequence']} {entry['console_id']} {receipt['sample_id']} {receipt['text']}")
        scenario('v5.lookup_x', {'confirmed': ['A'], 'choice': ['B', 'X'], 'selected': 'X',
                                 'group': ['A', 'B', 'C']}, expected, actual, ['A', 'X', 'C'], displayed,
                 ['display/present.py', 'issuance/reconcile.py', 'issuance/eligibility.py', 'closing/seal.py'],
                 '核回前 AB 会与 C 补齐解法，AX 与 C 可并存。D 相容并最终未用。')


if __name__ == '__main__':
    main()
