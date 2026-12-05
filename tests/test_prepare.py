import unittest

from tests.support import ROUND, Lab, expect_error, sample


class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.lab = self.enterContext(Lab())

    def test_open_pins_lesson(self):
        original = self.lab.prepare()
        new_input = sample('lesson.json')
        new_input['examples'][0]['text'] = '新版用表格列出两种状态。'
        new_input['groups'][0]['members'] = ['A', 'D']
        latest = self.lab.office('/publish', **new_input)
        self.assertGreater(latest['lesson_id'], original['lesson_id'])
        self.assertNotEqual(original['groups'], latest['groups'])
        current = self.lab.office('/round', round_id=ROUND)
        self.assertEqual(original['lesson_id'], current['lesson_id'])
        self.assertEqual(original, current['lesson'])
        result = self.lab.issue('old-a', 'A')
        self.assertEqual(original['examples'][0], result['grant']['examples'][0])
        self.assertEqual(original['examples'][0]['text'], self.lab.present('old-a', 'A')['receipt']['text'])

    def test_explicit_old_version(self):
        original = self.lab.office('/publish', **sample('lesson.json'))
        change = sample('lesson.json')
        change['examples'][0]['text'] = '新讲义正文。'
        latest = self.lab.office('/publish', **change)
        opening = self.lab.office('/open', lesson_id=original['lesson_id'], **sample('round.json'))
        self.assertNotEqual(latest['lesson_id'], opening['lesson_id'])
        self.assertEqual(original, self.lab.office('/round', round_id=ROUND)['lesson'])
        expect_error(self, self.lab.office, 404, 'unknown_lesson', '/open',
                     round_id='missing-version', lesson_id=latest['lesson_id'] + 1,
                     participants=sample('round.json')['participants'])
        expect_error(self, self.lab.office, 404, 'unknown_round', '/round', round_id='missing-version')

    def test_binding_conflict(self):
        lesson = self.lab.office('/publish', **sample('lesson.json'))
        participants = [{'learner_id': 'lin', 'consoles': ['east']},
                        {'learner_id': 'yu', 'consoles': ['east', 'west']}]
        expect_error(self, self.lab.office, 409, 'console_binding_conflict', '/open',
                     round_id=ROUND, lesson_id=lesson['lesson_id'], participants=participants)
        expect_error(self, self.lab.office, 404, 'unknown_round', '/round', round_id=ROUND)
        participants[1]['consoles'] = ['west']
        self.lab.office('/open', round_id=ROUND, lesson_id=lesson['lesson_id'], participants=participants)
        expected = [{'console_id': 'east', 'learner_id': 'lin'}, {'console_id': 'west', 'learner_id': 'yu'}]
        self.assertEqual(expected, self.lab.office('/round', round_id=ROUND)['bindings'])
        expect_error(self, self.lab.issue, 409, 'console_not_bound_to_learner', 'wrong', 'D', console_id='west')

    def test_restart_keeps_lesson(self):
        original = self.lab.prepare()
        custom = sample('lesson.json')
        custom['examples'][0]['name'] = '教师自定样例'
        custom['examples'][0]['text'] = '保留教师原文。'
        published = self.lab.office('/publish', **custom)
        self.lab.office('/open', round_id='custom', lesson_id=published['lesson_id'],
                        participants=[{'learner_id': 'yu', 'consoles': ['west']}])
        for _ in range(2):
            self.lab.restart_office()
        self.assertEqual(original, self.lab.office('/round', round_id=ROUND)['lesson'])
        current = self.lab.office('/round', round_id='custom')
        self.assertEqual(published, current['lesson'])
        self.assertEqual([{'console_id': 'west', 'learner_id': 'yu'}], current['bindings'])
        next_lesson = self.lab.office('/publish', **sample('lesson.json'))
        self.assertEqual(published['lesson_id'] + 1, next_lesson['lesson_id'])

    def test_unknown_member(self):
        original = self.lab.prepare()
        content = sample('lesson.json')
        content['groups'].append({'group_id': 'bad-group', 'members': ['A', 'Z']})
        expect_error(self, self.lab.office, 400, 'unknown_group_member', '/publish', **content)
        expect_error(self, self.lab.office, 404, 'unknown_lesson', '/lesson', lesson_id=original['lesson_id'] + 1)
        self.assertEqual(original, self.lab.office('/lesson', lesson_id=original['lesson_id']))

    def test_atomic_publish(self):
        original = self.lab.prepare()
        content = sample('lesson.json')
        content['examples'][0]['text'] = '新的边界表内容。'
        content['groups'].append({'group_id': 'empty', 'members': []})
        expect_error(self, self.lab.office, 400, 'empty_group', '/publish', **content)
        expect_error(self, self.lab.office, 404, 'unknown_lesson', '/lesson', lesson_id=original['lesson_id'] + 1)
        self.assertEqual(original, self.lab.office('/lesson', lesson_id=original['lesson_id']))
        content['groups'].pop()
        corrected = self.lab.office('/publish', **content)
        self.assertEqual(original['lesson_id'] + 1, corrected['lesson_id'])
        self.assertEqual(content['examples'], corrected['examples'])
