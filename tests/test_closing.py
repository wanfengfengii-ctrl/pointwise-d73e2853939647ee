import unittest
from concurrent.futures import ThreadPoolExecutor

from tests.support import ROUND, Lab, LookupGate, expect_error, sample_ids, scenario


class ClosingTests(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())
        self.lab.prepare()

    def test_unsettled_close(self):
        self.assertEqual('issued', self.lab.issue('waiting', 'D')['status'])
        first = self.lab.seal()
        self.assertEqual('pending', first['status'])
        self.assertEqual(['waiting'], first['unsettled'])
        self.assertNotIn('record_id', first)
        self.assertEqual('open', self.lab.office('/round', round_id=ROUND)['status'])
        expect_error(self, self.lab.office, 404, 'unknown_record', '/record', record_id='closing:' + ROUND)
        self.assertEqual('issued', self.lab.issue('another', 'X')['status'])
        self.assertEqual(['another', 'waiting'], self.lab.seal()['unsettled'])

    def test_retry_after_settlement(self):
        self.lab.issue('waiting', 'D')
        self.assertEqual('pending', self.lab.seal('retry')['status'])
        self.assertEqual('unused', self.lab.retire('waiting', 'settle-waiting')['status'])
        record = self.lab.seal('retry')
        self.assertEqual(('sealed', 'retry', []), (record['status'], record['request_id'], record['entries']))
        self.assertEqual(record, self.lab.seal('retry'))
        self.assertEqual(record, self.lab.seal('same-round'))
        self.assertEqual('closed', self.lab.office('/round', round_id=ROUND)['status'])
        expect_error(self, self.lab.issue, 409, 'round_closed', 'after-close', 'D')

    def test_inventory_changed(self):
        self.lab.issue('already-shown', 'D')
        first_display = self.lab.present('already-shown', 'D')
        gate = LookupGate('already-shown')
        self.lab.lookup_gate = gate
        with ThreadPoolExecutor(max_workers=1) as pool:
            closing = pool.submit(self.lab.seal, 'race-close')
            try:
                self.assertTrue(gate.reached.wait(3), 'the real lookup did not reach the response gate')
                self.assertEqual('issued', self.lab.issue('new-grant', 'X')['status'])
            finally:
                self.lab.lookup_gate = None
                gate.release.set()
            result = closing.result(timeout=8)
        self.assertEqual('pending', result['status'])
        self.assertNotIn('record_id', result)
        self.assertEqual(['new-grant'], result['unsettled'])
        self.assertEqual('open', self.lab.office('/round', round_id=ROUND)['status'])
        self.lab.retire('new-grant', 'settle-new')
        self.assertEqual([first_display], self.lab.seal('race-close')['entries'])

    def test_read_closed_record(self):
        self.lab.issue('a-d', 'D')
        self.lab.issue('b-x', 'X')
        self.lab.issue('c-d', 'D')
        self.lab.issue('d-unused', 'B', 'C')
        first = self.lab.present('b-x', 'X')
        second = self.lab.present('a-d', 'D')
        third = self.lab.present('c-d', 'D')
        self.assertEqual(second, self.lab.reconcile('a-d'))
        self.assertEqual(second, self.lab.reconcile('a-d'))
        self.assertEqual('unused', self.lab.retire('d-unused', 'settle')['status'])
        sealed = self.lab.seal()
        self.assertEqual('sealed', sealed['status'])
        self.assertEqual([first, second, third], sealed['entries'])
        self.assertEqual([1, 2, 3], [row['receipt']['sequence'] for row in sealed['entries']])
        self.assertEqual(3, len({row['receipt']['receipt_id'] for row in sealed['entries']}))
        self.lab.restart_office()
        self.lab.restart_console()
        restored = self.lab.office('/record', record_id=sealed['record_id'])
        self.assertEqual(sealed, restored)
        self.assertEqual(restored['entries'], self.lab.entries())
        self.assertEqual(restored, self.lab.seal())
        self.assertEqual(first, self.lab.present('b-x', 'X'))
        expected_order = ['X', 'D', 'D']
        onsite_order = sample_ids(self.lab.entries())
        restored_order = sample_ids(restored['entries'])
        self.assertEqual(expected_order, onsite_order)
        self.assertEqual(expected_order, restored_order)
        scenario('v8', {'issue_order': ['a-d', 'b-x', 'c-d', 'd-unused'],
                        'present_order': ['b-x', 'a-d', 'c-d'], 'unused': 'd-unused'},
                 expected_order, onsite_order, expected_order, restored_order,
                 ['display/receipts.py', 'closing/readiness.py', 'closing/record.py', 'closing/history.py'],
                 '按三次实际实显调用手排 X、D、D。两个 D 各持不同原执，重复核回与未用均不追加。')

    def test_unknown_record(self):
        expect_error(self, self.lab.office, 404, 'unknown_record', '/record', record_id='missing')
