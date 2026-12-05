import json
from contextlib import ExitStack
from http.client import RemoteDisconnected
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from urllib.error import HTTPError, URLError

from display.local_console import ConsoleHandler, serve_console
from http_json import request_json
from rounds.local_office import serve_office


ROUND = 'sat-am'
SAMPLES = Path(__file__).resolve().parents[1] / 'samples'


def sample(filename):
    return json.loads((SAMPLES / filename).read_text(encoding='utf-8'))


def sample_ids(entries):
    return [entry['receipt']['sample_id'] for entry in entries]


def expect_error(test, operation, status, code, *args, **kwargs):
    with test.assertRaises(HTTPError) as caught:
        operation(*args, **kwargs)
    with caught.exception as response:
        test.assertEqual(status, response.code)
        test.assertEqual({'status': 'error', 'code': code}, json.load(response))


def scenario(case_id, supplied, expected, actual, downstream_expected, downstream_actual, paths, oracle):
    event = {
        'case_id': case_id, 'input': supplied, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': paths, 'oracle': oracle,
    }
    print('POINTWISE_SCENARIO ' + json.dumps(event, ensure_ascii=False, sort_keys=True))


class LookupGate:
    def __init__(self, grant_id):
        self.grant_id = grant_id
        self.reached = Event()
        self.release = Event()


class ObservedConsole(ConsoleHandler):
    def dispatch(self, route, body):
        result = super().dispatch(route, body)
        gate = self.server.lab.lookup_gate
        if route == '/lookup' and gate is not None and body.get('grant_id') == gate.grant_id:
            gate.reached.set()
            if not gate.release.wait(5):
                raise TimeoutError('test did not release the completed lookup')
        return result

    def reply(self, status, result):
        lab = self.server.lab
        if (self.path == '/present' and lab.drop_for == (result.get('round_id'), result.get('grant_id'))
                and status == 200 and result.get('status') == 'displayed'):
            lab.drop_for = None
            self.close_connection = True
            return
        if (lab.exam_drop_for is not None and self.path == lab.exam_drop_for and status == 200):
            lab.exam_drop_for = None
            self.close_connection = True
            return
        super().reply(status, result)


class Lab:
    def __init__(self):
        self.office_server = self.console_server = None
        self.office_port = self.console_port = 0
        self.lookup_gate = self.drop_for = None
        self.exam_drop_for = None

    def __enter__(self):
        with ExitStack() as startup:
            directory = Path(startup.enter_context(TemporaryDirectory(prefix='qinghe-class-')))
            self.office_path = directory / 'office.sqlite3'
            self.console_path = directory / 'console.sqlite3'
            startup.callback(self.stop_console)
            startup.callback(self.stop_office)
            self.start_console()
            self.start_office()
            self.cleanup = startup.pop_all()
        return self

    def __exit__(self, *exc):
        if self.lookup_gate is not None:
            self.lookup_gate.release.set()
        return self.cleanup.__exit__(*exc)

    @staticmethod
    def run(server):
        worker = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        worker.start()
        return worker

    @staticmethod
    def stop(server, worker):
        server.shutdown()
        server.server_close()
        worker.join()

    @property
    def console_url(self):
        return f'http://127.0.0.1:{self.console_port}'

    def start_console(self):
        server = serve_console(self.console_path, self.console_port, handler_class=ObservedConsole)
        server.lab = self
        self.console_port = server.server_port
        self.console_worker = self.run(server)
        self.console_server = server

    def stop_console(self):
        if self.console_server is not None:
            self.stop(self.console_server, self.console_worker)
            self.console_server = None

    def restart_console(self):
        self.stop_console()
        self.start_console()

    def start_office(self):
        server = serve_office(self.office_path, self.console_url, self.office_port)
        self.office_port = server.server_port
        self.office_worker = self.run(server)
        self.office_server = server

    def stop_office(self):
        if self.office_server is not None:
            self.stop(self.office_server, self.office_worker)
            self.office_server = None

    def restart_office(self):
        self.stop_office()
        self.start_office()

    def office(self, route, **fields):
        return request_json(f'http://127.0.0.1:{self.office_port}', route, fields, timeout=8)

    def console(self, route, **fields):
        return request_json(self.console_url, route, fields, timeout=8)

    def prepare(self):
        lesson = self.office('/publish', **sample('lesson.json'))
        self.office('/open', lesson_id=lesson['lesson_id'], **sample('round.json'))
        return lesson

    def issue(self, request_id, *candidates, round_id=ROUND, learner_id='lin', console_id='east'):
        return self.office('/issue', round_id=round_id, learner_id=learner_id, console_id=console_id,
                           request_id=request_id, candidates=list(candidates))

    def present(self, grant_id, sample_id, *, round_id=ROUND, console_id='east'):
        return self.console('/present', round_id=round_id, grant_id=grant_id,
                            console_id=console_id, sample_id=sample_id)

    def lose_present_reply(self, grant_id, sample_id):
        self.drop_for = (ROUND, grant_id)
        try:
            self.present(grant_id, sample_id)
        except RemoteDisconnected:
            pass
        except URLError as exc:
            if not isinstance(exc.reason, RemoteDisconnected):
                raise
        else:
            raise AssertionError('the display reply was delivered')
        if self.drop_for is not None:
            raise AssertionError('the fixture did not observe a committed display reply')

    def reconcile(self, grant_id, *, round_id=ROUND):
        return self.office('/reconcile', round_id=round_id, grant_id=grant_id)

    def retire(self, grant_id, request_id):
        return self.office('/retire', round_id=ROUND, grant_id=grant_id, request_id=request_id)

    def entries(self, *, round_id=ROUND, console_id=None):
        return self.console('/entries', round_id=round_id, console_id=console_id)['entries']

    def seal(self, request_id='close'):
        return self.office('/seal', round_id=ROUND, request_id=request_id)

    def open_exam_round(self, round_id='reveal-sat'):
        reveal = sample('reveal.json')
        payload = dict(reveal['round'])
        lesson = self.office('/publish', **sample('lesson.json'))
        self.office('/open', lesson_id=lesson['lesson_id'], **payload)
        return reveal, lesson

    def exam_prepare(self, request_id, *, round_id='reveal-sat', learner_id='lin'):
        return self.office('/exam/prepare', round_id=round_id, learner_id=learner_id,
                           request_id=request_id)

    def exam_office_submit(self, request_id, answer, *, round_id='reveal-sat', learner_id='lin'):
        return self.office('/exam/submit', round_id=round_id, learner_id=learner_id,
                           request_id=request_id, answer=answer)

    def exam_site_submit(self, request_id, answer, *, round_id='reveal-sat',
                         learner_id='lin', console_id='east'):
        return self.console('/exam/submit', round_id=round_id, learner_id=learner_id,
                            console_id=console_id, request_id=request_id, answer=answer)

    def exam_reveal(self, request_id, answer_id, *, round_id='reveal-sat',
                    learner_id='lin', console_id='east'):
        return self.console('/exam/reveal', round_id=round_id, learner_id=learner_id,
                            console_id=console_id, request_id=request_id, answer_id=answer_id)

    def exam_reconcile(self, *, round_id='reveal-sat', learner_id='lin'):
        return self.office('/exam/reconcile', round_id=round_id, learner_id=learner_id)

    def exam_lookup_office(self, kind, request_id, *, round_id='reveal-sat', learner_id='lin'):
        return self.office('/exam/lookup', round_id=round_id, learner_id=learner_id,
                           kind=kind, request_id=request_id)

    def exam_lookup_site(self, kind, request_id, *, round_id='reveal-sat',
                         learner_id='lin', console_id='east'):
        return self.console('/exam/lookup', round_id=round_id, learner_id=learner_id,
                            console_id=console_id, kind=kind, request_id=request_id)
