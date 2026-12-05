from http.client import RemoteDisconnected
from urllib.error import HTTPError, URLError

from reveal_lab import answer_lab
from tests.support import Lab, sample, sample_ids, scenario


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
    exam_demo()


def exam_demo():
    with answer_lab() as (lab, link):
        reveal = sample('reveal.json')
        payload = dict(reveal['round'])
        lesson = lab.office('/publish', **sample('lesson.json'))
        lab.office('/open', lesson_id=lesson['lesson_id'], **payload)
        round_id = payload['round_id']
        answers = reveal['answers']

        # The pack is prepared while both services are connected.
        ready = lab.exam_prepare('prep-1')
        if ready['status'] != 'ready':
            raise AssertionError(ready)

        # Office goes offline; the learner submits and reveals at east console.
        lab.stop_office()
        submitted = lab.exam_site_submit('site-1', answers['first'])
        receipt = submitted['answer_receipt']
        if receipt['source'] != 'console':
            raise AssertionError(receipt)
        revealed = lab.exam_reveal('reveal-1', receipt['answer_id'])
        reveal_receipt = revealed['reveal_receipt']

        # The site reply is lost; after a console restart the same number replays.
        lab.exam_drop_for = '/exam/submit'
        try:
            lab.exam_site_submit('site-1', answers['first'])
        except (RemoteDisconnected, URLError):
            pass
        else:
            raise AssertionError('the dropped reply was delivered')
        lab.restart_console()
        replayed = lab.exam_lookup_site('site_submit', 'site-1')
        if replayed != submitted:
            raise AssertionError((replayed, submitted))

        # Office recovers behind a broken first link; reconcile stays pending,
        # then verifies both original receipts.
        lab.start_office()
        link.arm('before', '/exam/office/answer')
        if lab.exam_reconcile()['status'] != 'pending':
            raise AssertionError('broken link must stay pending')
        verified = lab.exam_reconcile()
        if (verified['status'] != 'verified'
                or verified['answer_receipt'] != receipt
                or verified['reveal_receipt'] != reveal_receipt):
            raise AssertionError(verified)

        # A second paper can never be established.
        try:
            lab.exam_office_submit('office-second', answers['second'])
        except HTTPError as exc:
            if exc.code != 409:
                raise
        else:
            raise AssertionError('a second formal paper was accepted')

        sealed = lab.office('/seal', round_id=round_id, request_id='seal-exam')
        if sealed['status'] != 'sealed' or sealed['exam']['answer_receipt'] != receipt:
            raise AssertionError(sealed)
        print(f"考试轮 {round_id} 封存 {sealed['record_id']}")
        print(f"答卷 {receipt['answer_id']} 来源 {receipt['source']}：{receipt['answer']}")
        print(f"揭题 {reveal_receipt['receipt_id']} 引用 {reveal_receipt['answer_id']}："
              f"{reveal_receipt['explanation']}")


if __name__ == '__main__':
    main()
