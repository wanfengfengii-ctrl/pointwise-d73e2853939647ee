import json
import unittest
from http.client import RemoteDisconnected
from urllib.error import URLError

from http_json import request_json
from reveal_lab import answer_lab
from tests.support import Lab, expect_error


EXAM_ROUND = 'reveal-sat'
LEARNER = 'lin'
EAST = 'east'
WEST = 'west'


class ExamTestBase(unittest.TestCase):
    lab_factory = None

    def setUp(self):
        self.stack = self.enterContext(self.lab_factory())
        if isinstance(self.stack, tuple):
            self.lab, self.link = self.stack
        else:
            self.lab, self.link = self.stack, None
        self.reveal, self.lesson = self.lab.open_exam_round()
        self.answers = self.reveal['answers']
        self.explanation = self.reveal['round']['exam']['explanation']

    def first_answer(self):
        return self.answers['first']

    def second_answer(self):
        return self.answers['second']

    def office_submit(self, request_id, answer):
        return self.lab.exam_office_submit(request_id, answer)

    def site_submit(self, request_id, answer, console_id=EAST):
        return self.lab.exam_site_submit(request_id, answer, console_id=console_id)

    def do_reveal(self, request_id, answer_id, console_id=EAST):
        return self.lab.exam_reveal(request_id, answer_id, console_id=console_id)

    def drop_exam_reply(self, route):
        self.lab.exam_drop_for = route

    def assert_remote_drop(self, operation):
        try:
            operation()
        except RemoteDisconnected:
            pass
        except URLError as exc:
            if not isinstance(exc.reason, RemoteDisconnected):
                raise
        else:
            raise AssertionError('the response was delivered')
        self.assertIsNone(self.lab.exam_drop_for)


class DirectExamTests(ExamTestBase):
    lab_factory = staticmethod(Lab)

    def test_open_validates_exam_binding(self):
        bad = {
            'round_id': 'bad-learner',
            'participants': [{'learner_id': 'yu', 'consoles': [EAST]}],
            'exam': {'learner_id': LEARNER, 'console_id': EAST, 'explanation': '解析。'},
        }
        expect_error(self, self.lab.office, 404, 'unknown_participant', '/open',
                     lesson_id=self.lesson['lesson_id'], **bad)
        bad['round_id'] = 'bad-console'
        bad['participants'] = [{'learner_id': LEARNER, 'consoles': [WEST]}]
        expect_error(self, self.lab.office, 409, 'console_not_bound_to_learner', '/open',
                     lesson_id=self.lesson['lesson_id'], **bad)
        bad['round_id'] = 'bad-text'
        bad['participants'] = [{'learner_id': LEARNER, 'consoles': [EAST]}]
        bad['exam']['console_id'] = EAST
        bad['exam']['explanation'] = '   '
        expect_error(self, self.lab.office, 400, 'invalid_explanation', '/open',
                     lesson_id=self.lesson['lesson_id'], **bad)

    def test_open_and_round_queries_hide_explanation(self):
        current = self.lab.office('/round', round_id=EXAM_ROUND)
        self.assertNotIn('exam', current)
        self.assertNotIn('explanation', json.dumps(current, ensure_ascii=False))

    def test_prepare_without_site_is_pending(self):
        self.lab.stop_console()
        result = self.lab.exam_prepare('prep-1')
        self.assertEqual({'status': 'pending', 'kind': 'prepare', 'request_id': 'prep-1'}, result)
        self.lab.start_console()
        ready = self.lab.exam_prepare('prep-1')
        self.assertEqual({'status': 'ready', 'request_id': 'prep-1'}, ready)
        self.assertEqual(ready, self.lab.exam_prepare('prep-1'))

    def test_office_first_when_site_down_and_no_prepare(self):
        self.lab.stop_console()
        submitted = self.office_submit('office-1', self.first_answer())
        receipt = submitted['answer_receipt']
        self.assertEqual('submitted', submitted['status'])
        self.assertEqual('office', receipt['source'])
        self.assertEqual('answer:' + EXAM_ROUND, receipt['answer_id'])
        self.assertEqual(self.first_answer(), receipt['answer'])
        self.assertEqual(EXAM_ROUND, receipt['round_id'])
        self.assertEqual(LEARNER, receipt['learner_id'])
        self.assertEqual('office-1', receipt['request_id'])
        # Replaying the same number after a restart returns the original receipt.
        self.lab.restart_office()
        replayed = self.office_submit('office-1', self.first_answer())
        self.assertEqual(submitted, replayed)

        self.lab.start_console()
        # The site has no pack yet, so its own submission is not accepted.
        expect_error(self, self.site_submit, 404, 'exam_pack_missing',
                     'site-early', self.second_answer())
        # Deliver the offline pack; no site paper exists yet, so readiness is confirmed.
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        # Reconciliation pushes the original office paper to the designated console.
        self.lab.exam_reconcile()
        expect_error(self, self.site_submit, 409, 'answer_already_submitted',
                     'site-1', self.second_answer())
        lookup = self.lab.exam_lookup_office('office_submit', 'office-1')
        self.assertEqual(submitted, lookup)
        site_answer = request_json(
            self.lab.console_url, '/exam/office/answer', {'round_id': EXAM_ROUND},
        )['answer_receipt']
        self.assertEqual(receipt, site_answer)

        revealed = self.do_reveal('reveal-1', receipt['answer_id'])
        reveal_receipt = revealed['reveal_receipt']
        self.assertEqual('revealed', revealed['status'])
        self.assertEqual(receipt['answer_id'], reveal_receipt['answer_id'])
        self.assertEqual(self.explanation, reveal_receipt['explanation'])
        self.assertEqual(EAST, reveal_receipt['console_id'])
        self.assertEqual('reveal:' + EXAM_ROUND, reveal_receipt['receipt_id'])

        expect_error(self, self.do_reveal, 409, 'reveal_already_recorded',
                     'reveal-2', receipt['answer_id'])
        expect_error(self, self.do_reveal, 409, 'exam_console_conflict',
                     'reveal-west', receipt['answer_id'], console_id=WEST)
        verified = self.lab.exam_reconcile()
        self.assertEqual('verified', verified['status'])
        self.assertEqual(receipt, verified['answer_receipt'])
        self.assertEqual(reveal_receipt, verified['reveal_receipt'])

        record = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual('sealed', record['status'])
        self.assertEqual(receipt, record['exam']['answer_receipt'])
        self.assertEqual(reveal_receipt, record['exam']['reveal_receipt'])
        restored = self.lab.office('/record', record_id=record['record_id'])
        self.assertEqual(record, restored)

    def test_prepared_pack_allows_offline_site_submission(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        self.lab.stop_office()
        submitted = self.site_submit('site-1', self.first_answer())
        receipt = submitted['answer_receipt']
        self.assertEqual('console', receipt['source'])
        self.assertEqual(self.first_answer(), receipt['answer'])

        # Reveal works fully offline at the designated console.
        revealed = self.do_reveal('reveal-1', receipt['answer_id'])
        reveal_receipt = revealed['reveal_receipt']
        self.assertEqual(self.explanation, reveal_receipt['explanation'])

        # Restarting the console must not lose the committed paper or reveal.
        self.lab.restart_console()
        self.assertEqual(submitted, self.lab.exam_lookup_site('site_submit', 'site-1'))
        self.assertEqual(revealed, self.lab.exam_lookup_site('reveal', 'reveal-1'))

        self.lab.start_office()
        verified = self.lab.exam_reconcile()
        self.assertEqual('verified', verified['status'])
        self.assertEqual(receipt, verified['answer_receipt'])
        self.assertEqual(reveal_receipt, verified['reveal_receipt'])

        # A second paper can never be established at the office.
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-second', self.second_answer())

        record = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual('sealed', record['status'])
        self.assertEqual(receipt, record['exam']['answer_receipt'])
        self.assertEqual(reveal_receipt, record['exam']['reveal_receipt'])

    def test_office_cannot_accept_when_prepared_but_site_unreachable(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        self.lab.stop_console()
        pending = self.office_submit('office-1', self.first_answer())
        self.assertEqual('pending', pending['status'])
        self.lab.start_console()
        # Site has no paper: the same number is now judged and accepted.
        submitted = self.office_submit('office-1', self.first_answer())
        self.assertEqual('submitted', submitted['status'])

    def test_prepare_pushes_office_paper_before_site_can_claim_slot(self):
        # The office takes the paper while the console has no pack yet.
        self.lab.stop_console()
        receipt = self.office_submit('office-1', self.first_answer())['answer_receipt']
        self.lab.start_console()
        # Preparing on a fresh console installs the pack, pushes the office paper,
        # and only then confirms readiness.
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        site = request_json(self.lab.console_url, '/exam/office/answer',
                            {'round_id': EXAM_ROUND})
        self.assertEqual(receipt, site['answer_receipt'])
        # The site cannot substitute its own first submission anymore.
        expect_error(self, self.site_submit, 409, 'answer_already_submitted',
                     'site-1', self.second_answer())

    def test_office_submit_waits_when_site_already_holds_answer(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        site_receipt = self.site_submit('site-1', self.first_answer())['answer_receipt']
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-1', self.first_answer())
        first = self.lab.exam_reconcile()
        self.assertEqual('pending', first['status'])
        self.assertEqual(site_receipt, first['answer_receipt'])
        # Once the site reveal exists as well, the round verifies.
        self.do_reveal('reveal-1', site_receipt['answer_id'])
        verified = self.lab.exam_reconcile()
        self.assertEqual('verified', verified['status'])
        self.assertEqual(site_receipt, verified['answer_receipt'])

    def test_prepare_sees_existing_site_answer(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        self.site_submit('site-1', self.first_answer())
        # A fresh prepare number cannot confirm readiness while the site paper is
        # not yet known to the office.
        pending = self.lab.exam_prepare('prep-2')
        self.assertEqual('pending', pending['status'])
        self.lab.exam_reconcile()
        # Once the same paper is ingested, retrying the number re-judges it ready.
        ready = self.lab.exam_prepare('prep-2')
        self.assertEqual({'status': 'ready', 'request_id': 'prep-2'}, ready)
        self.assertEqual(ready, self.lab.exam_prepare('prep-2'))
        # A settled number always replays its original verdict.
        self.assertEqual(
            {'status': 'ready', 'request_id': 'prep-1'},
            self.lab.exam_prepare('prep-1'),
        )

    def test_conflict_codes_for_reused_numbers(self):
        # Site-first path: the pack enables an offline formal paper.
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        expect_error(self, self.lab.exam_prepare, 409, 'exam_request_conflict',
                     'prep-1', learner_id='yu')
        site = self.site_submit('site-1', self.first_answer())
        expect_error(self, self.site_submit, 409, 'exam_request_conflict',
                     'site-1', self.second_answer())
        expect_error(self, self.site_submit, 409, 'answer_already_submitted',
                     'site-2', self.second_answer())
        expect_error(self, self.site_submit, 409, 'exam_console_conflict',
                     'site-west', self.first_answer(), console_id=WEST)

        # The office cannot establish a second formal paper either.
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-1', self.first_answer())
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-2', self.second_answer())
        # Reconciliation keeps the original site paper rather than any late office one.
        self.lab.exam_reconcile()
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-3', self.second_answer())

        revealed = self.do_reveal('reveal-1', site['answer_receipt']['answer_id'])
        expect_error(self, self.do_reveal, 409, 'exam_request_conflict',
                     'reveal-1', 'answer:other')
        expect_error(self, self.do_reveal, 409, 'reveal_already_recorded',
                     'reveal-2', site['answer_receipt']['answer_id'])
        self.assertEqual(revealed, self.lab.exam_lookup_site('reveal', 'reveal-1'))

    def test_reveal_before_submission_is_pending_and_hides_explanation(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        pending = self.do_reveal('reveal-early', 'answer:' + EXAM_ROUND)
        self.assertEqual({'status': 'pending', 'kind': 'reveal', 'request_id': 'reveal-early'},
                         pending)
        self.assertNotIn('explanation', json.dumps(pending, ensure_ascii=False))
        site = self.site_submit('site-1', self.first_answer())
        # The same reveal number completes once the paper arrives.
        revealed = self.do_reveal('reveal-early', site['answer_receipt']['answer_id'])
        self.assertEqual('revealed', revealed['status'])
        self.assertEqual(revealed, self.lab.exam_lookup_site('reveal', 'reveal-early'))

    def test_lookup_semantics(self):
        expect_error(self, self.lab.exam_lookup_office, 404, 'unknown_exam_request',
                     'prepare', 'missing')
        expect_error(self, self.lab.exam_lookup_office, 400, 'invalid_kind',
                     'site_submit', 'missing')
        expect_error(self, self.lab.exam_lookup_site, 404, 'exam_pack_missing',
                     'site_submit', 'missing')
        self.lab.exam_prepare('prep-1')
        expect_error(self, self.lab.exam_lookup_site, 404, 'unknown_exam_request',
                     'site_submit', 'missing')
        expect_error(self, self.lab.exam_lookup_site, 400, 'invalid_kind',
                     'prepare', 'prep-1')

    def test_invalid_fields_and_unknown_rounds(self):
        expect_error(self, self.lab.exam_prepare, 400, 'invalid_request_id', '  ')
        expect_error(self, self.lab.exam_office_submit, 400, 'invalid_answer',
                     'office-1', '   ')
        expect_error(self, self.lab.exam_prepare, 404, 'unknown_exam',
                     'prep-x', round_id='missing-round')
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        expect_error(self, self.lab.exam_site_submit, 400, 'invalid_answer',
                     'site-1', '', round_id=EXAM_ROUND)
        expect_error(self, self.lab.exam_reveal, 400, 'invalid_answer_id',
                     'reveal-1', '', round_id=EXAM_ROUND)
        expect_error(self, self.lab.console, 404, 'unknown_route', '/exam/nope',
                     round_id=EXAM_ROUND)
        expect_error(self, self.lab.office, 404, 'unknown_route', '/exam/nope',
                     round_id=EXAM_ROUND)

    def test_request_numbers_are_partitioned_by_operation(self):
        self.assertEqual('ready', self.lab.exam_prepare('shared-number')['status'])
        # The same identifier belongs to a different operation space.
        submitted = self.site_submit('shared-number', self.first_answer())
        self.assertEqual('submitted', submitted['status'])
        prepared = self.lab.exam_lookup_office('prepare', 'shared-number')
        self.assertEqual('ready', prepared['status'])
        site_lookup = self.lab.exam_lookup_site('site_submit', 'shared-number')
        self.assertEqual(submitted, site_lookup)

    def test_round_isolation(self):
        other = {
            'round_id': 'reveal-pm',
            'participants': [{'learner_id': LEARNER, 'consoles': [EAST]}],
            'exam': {
                'learner_id': LEARNER, 'console_id': EAST,
                'explanation': '下午轮的固定解析。',
            },
        }
        self.lab.office('/open', lesson_id=self.lesson['lesson_id'], **other)
        self.assertEqual('ready',
                         self.lab.exam_prepare('prep-1', round_id='reveal-pm')['status'])
        submitted = self.lab.exam_site_submit(
            'site-1', self.first_answer(), round_id='reveal-pm',
        )
        # Citing the morning round's answer id against this round cannot reveal.
        expect_error(self, self.lab.exam_reveal, 409, 'answer_mismatch',
                     'reveal-cross', 'answer:' + EXAM_ROUND, round_id='reveal-pm')
        correct = self.lab.exam_reveal(
            'reveal-1', 'answer:reveal-pm', round_id='reveal-pm',
        )
        self.assertEqual('answer:reveal-pm',
                         correct['reveal_receipt']['answer_id'])
        self.assertEqual('下午轮的固定解析。',
                         correct['reveal_receipt']['explanation'])
        # Answer ids differ across rounds, and the morning paper is still absent.
        self.assertNotEqual(submitted['answer_receipt']['answer_id'],
                            'answer:' + EXAM_ROUND)
        morning = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-am')
        self.assertEqual('pending', morning['status'])
        self.assertEqual(['answer', 'reveal'], morning['exam_missing']['missing'])

    def test_seal_waits_for_both_receipts(self):
        self.office_submit('office-1', self.first_answer())
        first = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual('pending', first['status'])
        self.assertEqual([], first['unsettled'])
        self.assertEqual({'learner_id': LEARNER, 'missing': ['reveal']}, first['exam_missing'])
        expect_error(self, self.lab.office, 404, 'unknown_record', '/record',
                     record_id='closing:' + EXAM_ROUND)

        # The pack is installed and the site already carries the same office paper,
        # so readiness is confirmed rather than left pending.
        prep = self.lab.exam_prepare('prep-1')
        self.assertEqual('ready', prep['status'])
        receipt = self.office_submit('office-1', self.first_answer())['answer_receipt']
        revealed = self.do_reveal('reveal-1', receipt['answer_id'])
        # Closing pulls the missing evidence itself before sealing.
        record = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual('sealed', record['status'])
        self.assertEqual(receipt, record['exam']['answer_receipt'])
        self.assertEqual(revealed['reveal_receipt'], record['exam']['reveal_receipt'])
        # The same sealing number replays the single original record.
        self.assertEqual(record, self.lab.office('/seal', round_id=EXAM_ROUND,
                                                 request_id='seal-other'))

    def test_closed_round_rejects_new_exam_operations(self):
        receipt = self.office_submit('office-1', self.first_answer())['answer_receipt']
        self.lab.exam_prepare('prep-1')
        self.do_reveal('reveal-1', receipt['answer_id'])
        self.lab.exam_reconcile()
        self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        expect_error(self, self.office_submit, 409, 'round_closed',
                     'office-late', self.second_answer())
        expect_error(self, self.lab.exam_prepare, 409, 'round_closed', 'prep-late')
        # Read-only lookups still return the original pieces.
        self.assertEqual(receipt,
                         self.lab.exam_lookup_office('office_submit', 'office-1')['answer_receipt'])

    def test_normal_round_has_no_exam_gate(self):
        self.lab.office('/open', round_id='plain', lesson_id=self.lesson['lesson_id'],
                        participants=[{'learner_id': LEARNER, 'consoles': [EAST]}])
        expect_error(self, self.lab.office, 404, 'unknown_exam', '/exam/prepare',
                     round_id='plain', learner_id=LEARNER, request_id='prep-1')
        record = self.lab.office('/seal', round_id='plain', request_id='seal-plain')
        self.assertEqual('sealed', record['status'])
        self.assertNotIn('exam', record)
        expect_error(self, self.lab.office, 404, 'unknown_record', '/record',
                     record_id=record['record_id'] + 'x')

    def test_exam_round_keeps_normal_practice_flow(self):
        issued = self.lab.issue('hint-d', 'D', round_id=EXAM_ROUND)
        self.assertEqual('installed', issued['delivery'])
        displayed = self.lab.present('hint-d', 'D', round_id=EXAM_ROUND)
        self.lab.reconcile('hint-d', round_id=EXAM_ROUND)
        receipt = self.office_submit('office-1', self.first_answer())['answer_receipt']
        self.lab.exam_prepare('prep-1')
        self.do_reveal('reveal-1', receipt['answer_id'])
        self.lab.exam_reconcile()
        record = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual('sealed', record['status'])
        self.assertEqual([displayed], record['entries'])
        self.assertEqual(receipt, record['exam']['answer_receipt'])


class _FakeClient:
    def __init__(self, *, answer=None, reveal=None):
        self._answer = answer
        self._reveal = reveal

    def install_exam_pack(self, pack):
        return True

    def deliver_exam_answer(self, receipt):
        return True

    def get_exam_answer(self, round_id):
        if self._answer is None:
            return None
        return {'answer_receipt': self._answer}

    def get_exam_reveal(self, round_id):
        if self._reveal is None:
            return None
        return {'reveal_receipt': self._reveal}


class LinkedExamTests(ExamTestBase):
    lab_factory = staticmethod(answer_lab)

    def test_reconcile_ignores_malformed_site_receipts(self):
        from exams.office import reconcile_exam

        # The round starts without an office-side paper.
        self.lab.office('/open', round_id='other-round', lesson_id=self.lesson['lesson_id'],
                        participants=[{'learner_id': LEARNER, 'consoles': [EAST]}],
                        exam={'learner_id': LEARNER, 'console_id': EAST,
                              'explanation': self.explanation})
        good = {
            'answer_id': 'answer:other-round', 'round_id': 'other-round',
            'learner_id': LEARNER, 'request_id': 'site-1',
            'answer': self.first_answer(), 'source': 'console',
        }
        partial = reconcile_exam(self.lab.office_path, 'other-round', LEARNER,
                                 _FakeClient(answer=good))
        self.assertEqual('pending', partial['status'])
        self.assertEqual(good, partial['answer_receipt'])

        # A reveal whose explanation does not match the fixed one is ignored.
        bad_reveal = {
            'receipt_id': 'reveal:other-round', 'round_id': 'other-round',
            'learner_id': LEARNER, 'console_id': EAST, 'request_id': 'reveal-bad',
            'answer_id': good['answer_id'], 'explanation': '被篡改的解析。',
        }
        result = reconcile_exam(self.lab.office_path, 'other-round', LEARNER,
                                _FakeClient(answer=good, reveal=bad_reveal))
        self.assertEqual('pending', result['status'])
        self.assertEqual(good, result['answer_receipt'])
        self.assertNotIn('reveal_receipt', result)

        # A structurally invalid site answer is ignored rather than ingested.
        malformed = dict(good)
        malformed['answer'] = '   '
        fresh = reconcile_exam(
            self.lab.office_path, EXAM_ROUND, LEARNER, _FakeClient(answer=malformed),
        )
        self.assertEqual('pending', fresh['status'])
        self.assertNotIn('answer_receipt', fresh)

    def test_office_first_then_site_must_use_original_paper(self):
        # No prepare has ever succeeded; office accepts while the console is down.
        self.lab.stop_console()
        receipt = self.office_submit('office-1', self.first_answer())['answer_receipt']
        self.lab.start_console()
        # The site has no pack yet, so its own submission is not accepted.
        expect_error(self, self.site_submit, 404, 'exam_pack_missing',
                     'site-early', self.second_answer())
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        self.lab.exam_reconcile()
        # The site cannot establish its own first paper anymore.
        expect_error(self, self.site_submit, 409, 'answer_already_submitted',
                     'site-1', self.second_answer())
        # Only the original paper can be revealed, and only on the east console.
        expect_error(self, self.do_reveal, 409, 'answer_mismatch',
                     'reveal-bad', 'answer:other-round')
        revealed = self.do_reveal('reveal-1', receipt['answer_id'])
        self.assertEqual(receipt['answer_id'], revealed['reveal_receipt']['answer_id'])
        expect_error(self, self.do_reveal, 409, 'exam_console_conflict',
                     'reveal-west', receipt['answer_id'], console_id=WEST)

    def test_lost_site_submit_reply_replays_after_restart(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        self.lab.stop_office()
        self.drop_exam_reply('/exam/submit')
        self.assert_remote_drop(lambda: self.site_submit('site-1', self.first_answer()))
        self.lab.restart_console()
        submitted = self.lab.exam_lookup_site('site_submit', 'site-1')
        self.assertEqual('submitted', submitted['status'])
        receipt = submitted['answer_receipt']
        # Same number same parameters returns the committed receipt.
        self.assertEqual(submitted, self.site_submit('site-1', self.first_answer()))

        self.drop_exam_reply('/exam/reveal')
        self.assert_remote_drop(lambda: self.do_reveal('reveal-1', receipt['answer_id']))
        self.lab.restart_console()
        revealed = self.lab.exam_lookup_site('reveal', 'reveal-1')
        self.assertEqual('revealed', revealed['status'])
        self.assertEqual(receipt['answer_id'], revealed['reveal_receipt']['answer_id'])

        self.lab.start_office()
        verified = self.lab.exam_reconcile()
        self.assertEqual('verified', verified['status'])
        self.assertEqual(receipt, verified['answer_receipt'])
        # The office must never make the second answer official.
        expect_error(self, self.office_submit, 409, 'answer_already_submitted',
                     'office-second', self.second_answer())
        record = self.lab.office('/seal', round_id=EXAM_ROUND, request_id='seal-1')
        self.assertEqual(self.first_answer(), record['exam']['answer_receipt']['answer'])
        self.assertEqual(receipt, record['exam']['answer_receipt'])
        self.assertEqual(revealed['reveal_receipt'], record['exam']['reveal_receipt'])

    def test_office_submit_lost_reply_does_not_double_commit(self):
        self.link.arm('after', '/exam/answer')
        submitted = self.office_submit('office-1', self.first_answer())
        self.assertEqual('submitted', submitted['status'])
        # The console answer delivery response was lost but the paper exists.
        site = request_json(self.lab.console_url, '/exam/office/answer',
                            {'round_id': EXAM_ROUND})
        self.assertEqual(submitted['answer_receipt'], site['answer_receipt'])
        self.assertEqual(submitted, self.office_submit('office-1', self.first_answer()))

    def test_reconcile_through_broken_link_is_pending(self):
        self.assertEqual('ready', self.lab.exam_prepare('prep-1')['status'])
        site_receipt = self.site_submit('site-1', self.first_answer())['answer_receipt']
        self.link.arm('before', '/exam/office/answer')
        self.assertEqual('pending', self.lab.exam_reconcile()['status'])
        self.do_reveal('reveal-1', site_receipt['answer_id'])
        verified = self.lab.exam_reconcile()
        self.assertEqual('verified', verified['status'])
        self.assertEqual(site_receipt, verified['answer_receipt'])


if __name__ == '__main__':
    unittest.main()
