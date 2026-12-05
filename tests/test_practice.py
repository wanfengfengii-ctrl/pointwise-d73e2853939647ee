import unittest

from tests.support import ROUND, Lab, expect_error, sample, sample_ids, scenario


class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lesson = self.lab.prepare()

    def test_single_grant(self):
        issued = self.lab.issue('first', 'A')
        self.assertEqual(('issued', 'installed'), (issued['status'], issued['delivery']))
        displayed = self.lab.present('first', 'A')
        self.assertEqual('displayed', displayed['status'])
        self.assertEqual(1, displayed['receipt']['sequence'])
        self.assertEqual(self.lesson['examples'][0]['text'], displayed['receipt']['text'])
        self.assertEqual(issued, self.lab.issue('first', 'A'))
        self.assertEqual(displayed, self.lab.present('first', 'A'))
        self.assertEqual(displayed, self.lab.reconcile('first'))
        expect_error(self, self.lab.present, 409, 'sample_outside_grant', 'first', 'B')
        self.assertEqual([displayed], self.lab.entries())
        record = self.lab.seal()
        self.assertEqual([displayed], record['entries'])
        self.lab.restart_office()
        self.assertEqual(record, self.lab.office('/record', record_id=record['record_id']))

    def test_issue_replay_target(self):
        original = self.lab.issue('same-id', 'D')
        self.assertEqual(original, self.lab.issue('same-id', 'D'))
        expect_error(self, self.lab.issue, 409, 'issue_request_conflict', 'same-id', 'D', console_id='west')
        expect_error(self, self.lab.issue, 409, 'issue_request_conflict', 'same-id', 'X')
        found = self.lab.office('/grant', round_id=ROUND, grant_id='same-id')
        self.assertEqual('east', found['grant']['console_id'])
        self.assertEqual(original['grant'], found['grant'])
        self.assertEqual(['same-id'], self.lab.seal()['unsettled'])

    def test_invalid_no_sequence(self):
        self.lab.issue('one', 'D')
        expect_error(self, self.lab.present, 409, 'wrong_console', 'one', 'D', console_id='west')
        expect_error(self, self.lab.present, 409, 'sample_outside_grant', 'one', 'X')
        expect_error(self, self.lab.present, 404, 'grant_not_installed', 'bad', 'D')
        self.assertEqual([], self.lab.entries())
        self.assertEqual(1, self.lab.present('one', 'D')['receipt']['sequence'])
        self.lab.issue('two', 'X')
        self.lab.restart_console()
        self.assertEqual(2, self.lab.present('two', 'X')['receipt']['sequence'])

    def test_replay_delivers_previously_uninstalled_grant(self):
        self.lab.stop_console()
        issued = self.lab.issue('deliver-later', 'D')
        self.assertEqual(('issued', 'pending'), (issued['status'], issued['delivery']))
        self.assertEqual('pending', self.lab.reconcile('deliver-later')['status'])
        self.lab.start_console()
        self.assertEqual('pending', self.lab.retire('deliver-later', 'retire-later')['status'])
        replay = self.lab.issue('deliver-later', 'D')
        self.assertEqual(issued['grant'], replay['grant'])
        self.assertEqual('installed', replay['delivery'])
        self.assertEqual('unused', self.lab.retire('deliver-later', 'retire-later')['status'])
        self.assertEqual([], self.lab.entries())

    def test_offline_choice(self):
        self.assertEqual('installed', self.lab.issue('choice', 'B', 'X')['delivery'])
        self.lab.stop_office()
        original = self.lab.present('choice', 'X')
        expect_error(self, self.lab.present, 409, 'choice_conflict', 'choice', 'B')
        self.assertEqual([original], self.lab.entries(console_id='east'))
        self.assertEqual([], self.lab.entries(console_id='west'))
        self.lab.restart_console()
        self.assertEqual(original, self.lab.console('/lookup', round_id=ROUND, grant_id='choice'))
        self.assertEqual(original, self.lab.present('choice', 'X'))
        self.lab.start_office()
        self.assertEqual(original, self.lab.reconcile('choice'))
        self.assertEqual(['X'], sample_ids(self.lab.seal()['entries']))

    def seed_choice(self):
        self.assertEqual('installed', self.lab.issue('first', 'A')['delivery'])
        displayed = self.lab.present('first', 'A')
        self.assertEqual(displayed, self.lab.reconcile('first'))
        self.assertEqual('installed', self.lab.issue('choice', 'B', 'X')['delivery'])

    def assert_pending_c(self):
        pending = self.lab.issue('ask-c', 'C', console_id='west')
        self.assertEqual('pending', pending['status'])
        self.assertNotIn('grant', pending)
        return pending['status']

    def test_lost_choice_reply(self):
        self.seed_choice()
        self.lab.lose_present_reply('choice', 'B')
        self.assertEqual(['A', 'B'], sample_ids(self.lab.entries()))
        before = self.assert_pending_c()
        compatible = self.lab.issue('ask-d', 'D', console_id='west')['status']
        self.assertEqual('issued', compatible)
        self.lab.restart_office()
        self.assertEqual('pending', self.assert_pending_c())
        outcome = self.lab.reconcile('choice')
        after = self.lab.issue('ask-c', 'C', console_id='west')
        actual = {'C_before': before, 'D_before': compatible,
                  'verified': outcome['receipt']['sample_id'], 'C_after': after['status']}
        expected = {'C_before': 'pending', 'D_before': 'issued', 'verified': 'B', 'C_after': 'denied'}
        self.assertEqual(expected, actual)
        self.assertNotIn('grant', after)
        self.assertEqual(after, self.lab.issue('ask-c', 'C', console_id='west'))
        self.assertEqual('unused', self.lab.retire('ask-d', 'unused-d')['status'])
        recorded = sample_ids(self.lab.seal()['entries'])
        self.assertEqual(['A', 'B'], recorded)
        scenario('v5', {'confirmed': ['A'], 'choice': ['B', 'X'], 'group': ['A', 'B', 'C'],
                        'selected': 'B', 'requests': ['C', 'D']}, expected, actual, ['A', 'B'], recorded,
                 ['issuance/eligibility.py', 'issuance/reconcile.py', 'display/present.py', 'closing/seal.py'],
                 '手列 A、AB、AX 三个集合，只有 AB 与 C 补齐组，D 与三个集合均相容。')

    def test_lookup_x(self):
        self.seed_choice()
        self.lab.lose_present_reply('choice', 'X')
        self.assertEqual(['A', 'X'], sample_ids(self.lab.entries()))
        self.assert_pending_c()
        self.assertEqual('issued', self.lab.issue('ask-d', 'D', console_id='west')['status'])
        self.lab.restart_console()
        self.assertEqual('X', self.lab.reconcile('choice')['receipt']['sample_id'])
        self.assertEqual('issued', self.lab.issue('ask-c', 'C', console_id='west')['status'])
        self.lab.present('ask-c', 'C', console_id='west')
        self.lab.retire('ask-d', 'unused-d')
        self.assertEqual(['A', 'X', 'C'], sample_ids(self.lab.seal()['entries']))

    def test_round_isolation(self):
        self.seed_choice()
        self.lab.present('choice', 'B')
        self.lab.reconcile('choice')
        self.assertEqual('denied', self.lab.issue('ask-c', 'C', console_id='west')['status'])
        self.lab.office('/open', round_id='next', lesson_id=self.lesson['lesson_id'],
                        participants=sample('round.json')['participants'])
        self.assertEqual('issued', self.lab.issue('ask-c', 'C', round_id='next', console_id='west')['status'])
        next_display = self.lab.present('ask-c', 'C', round_id='next', console_id='west')
        self.assertEqual(1, next_display['receipt']['sequence'])
        self.assertEqual(['A', 'B'], sample_ids(self.lab.entries()))

    def test_mutually_exclusive_options_and_same_text(self):
        material = sample('lesson.json')
        material['examples'][3]['text'] = material['examples'][1]['text']
        material['groups'] = [{'group_id': 'three-ids', 'members': ['B', 'X', 'C']}]
        version = self.lab.office('/publish', **material)
        self.lab.office('/open', round_id='ids', lesson_id=version['lesson_id'],
                        participants=sample('round.json')['participants'])
        self.assertEqual('issued', self.lab.issue('choice', 'B', 'X', round_id='ids')['status'])
        self.assertEqual('issued', self.lab.issue('ask-c', 'C', round_id='ids', console_id='west')['status'])
        self.lab.present('choice', 'X', round_id='ids')
        self.lab.present('ask-c', 'C', round_id='ids', console_id='west')
        self.lab.reconcile('choice', round_id='ids')
        self.lab.reconcile('ask-c', round_id='ids')
        self.assertEqual('denied', self.lab.issue('now-b', 'B', round_id='ids')['status'])
        self.assertEqual(['X', 'C'], sample_ids(self.lab.entries(round_id='ids')))

    def test_retired_grant(self):
        self.check_retired_grant(restart=False)

    def test_retired_grant_after_restart(self):
        self.check_retired_grant(restart=True)

    def check_retired_grant(self, *, restart):
        self.seed_choice()
        delayed = {'round_id': ROUND, 'grant_id': 'choice', 'sample_id': 'B', 'console_id': 'east'}
        before = self.assert_pending_c()
        unused = self.lab.retire('choice', 'settle-choice')
        self.assertEqual('unused', unused['status'])
        self.assertNotIn('receipt', unused)
        after = self.lab.issue('ask-c', 'C', console_id='west')['status']
        self.assertEqual('issued', after)
        self.assertEqual(2, self.lab.present('ask-c', 'C', console_id='west')['receipt']['sequence'])
        original = None
        if restart:
            original = self.lab.seal()
            self.assertEqual(['A', 'C'], sample_ids(original['entries']))
            self.lab.restart_console()
            self.lab.restart_office()
            self.assertEqual('installed', self.lab.issue('choice', 'B', 'X')['delivery'])
        expect_error(self, self.lab.console, 409, 'grant_unused', '/present', **delayed)
        self.assertEqual(unused, self.lab.console('/lookup', round_id=ROUND, grant_id='choice'))
        self.assertEqual(unused, self.lab.retire('choice', 'settle-choice'))
        self.assertEqual(['A', 'C'], sample_ids(self.lab.entries()))
        self.assertEqual([1, 2], [entry['receipt']['sequence'] for entry in self.lab.entries()])
        record = self.lab.seal()
        recorded = sample_ids(record['entries'])
        self.assertEqual(['A', 'C'], recorded)
        if original is not None:
            self.assertEqual(original, record)
            self.assertEqual(original, self.lab.office('/record', record_id=original['record_id']))
        expected = {'C_before': 'pending', 'settlement': 'unused', 'C_after': 'issued'}
        actual = {'C_before': before, 'settlement': unused['status'], 'C_after': after}
        self.assertEqual(expected, actual)
        scenario('v6.late_after_restart' if restart else 'v6', {'delayed': delayed, 'restarted': restart},
                 expected, actual, ['A', 'C'], recorded,
                 ['display/retire.py', 'display/present.py', 'issuance/reconcile.py', 'closing/seal.py'],
                 '未用先提交，迟到 B 不产生正文、原执或序号，原件只收 A 与 C。')

    def test_display_wins(self):
        self.seed_choice()
        displayed = self.lab.present('choice', 'X')
        self.assertEqual(displayed, self.lab.retire('choice', 'retire-after-display'))
        self.assertEqual(displayed, self.lab.reconcile('choice'))
        self.assertEqual(displayed, self.lab.present('choice', 'X'))
        expect_error(self, self.lab.console, 409, 'retire_request_conflict', '/retire',
                     round_id=ROUND, grant_id='first', request_id='retire-after-display')
        self.assertEqual(['A', 'X'], sample_ids(self.lab.entries()))
