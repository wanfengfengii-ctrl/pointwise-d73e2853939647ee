import argparse
from contextlib import closing

from closing.history import read_record
from closing.readiness import get_unsettled_grants
from closing.seal import initialize_record_schema, seal_round
from exams.office import (
    lookup_exam_request,
    prepare_exam,
    reconcile_exam,
    submit_office_answer,
)
from exams.schema import initialize_office_exam_schema
from http_json import ApiError, JsonHandler, JsonServer, require_positive_int, require_text
from issuance.display_client import DisplayClient
from issuance.grants import initialize_issue_schema, issue_grant
from issuance.queries import get_grant
from issuance.reconcile import apply_outcome
from materials.queries import get_lesson
from materials.releases import initialize_material_schema, publish_lesson
from rounds.consoles import list_console_bindings
from rounds.office_store import open_office_store
from rounds.opening import initialize_round_schema, open_round
from rounds.state import get_round


def initialize_office(path):
    with closing(open_office_store(path)) as connection:
        initialize_material_schema(connection)
        initialize_round_schema(connection)
        initialize_office_exam_schema(connection)
        initialize_issue_schema(connection)
        initialize_record_schema(connection)


class OfficeHandler(JsonHandler):
    def dispatch(self, route, body):
        path = self.server.db_path
        if route == '/publish':
            return publish_lesson(path, body.get('examples'), body.get('groups')).to_dict()
        if route == '/lesson':
            lesson_id = require_positive_int(body.get('lesson_id'), 'lesson_id')
            with closing(open_office_store(path)) as connection:
                lesson = get_lesson(connection, lesson_id)
            if lesson is None:
                raise ApiError(404, 'unknown_lesson')
            return lesson.to_dict()
        if route == '/open':
            return open_round(path, body.get('round_id'), body.get('lesson_id'),
                              body.get('participants'), body.get('exam'))
        if route == '/record':
            record_id = require_text(body.get('record_id'), 'record_id')
            with closing(open_office_store(path)) as connection:
                record = read_record(connection, record_id)
            if record is None:
                raise ApiError(404, 'unknown_record')
            return record
        if route == '/exam/prepare':
            return self.exam_prepare(body)
        if route == '/exam/submit':
            return self.exam_submit(body)
        if route == '/exam/reconcile':
            return self.exam_reconcile(body)
        if route == '/exam/lookup':
            return self.exam_lookup(body)
        if route not in ('/round', '/issue', '/grant', '/reconcile', '/retire', '/seal'):
            raise ApiError(404, 'unknown_route')

        round_id = require_text(body.get('round_id'), 'round_id')
        if route == '/round':
            return self.read_round(round_id)
        if route == '/issue':
            return self.issue(round_id, body)
        if route == '/seal':
            request_id = require_text(body.get('request_id'), 'request_id')
            return self.seal(round_id, request_id)
        grant_id = require_text(body.get('grant_id'), 'grant_id')
        return self.read_or_settle_grant(route, round_id, grant_id, body)

    def read_round(self, round_id):
        with closing(open_office_store(self.server.db_path)) as connection:
            connection.execute('BEGIN')
            current = get_round(connection, round_id)
            current['lesson'] = get_lesson(connection, current['lesson_id']).to_dict()
            current['bindings'] = list_console_bindings(connection, round_id)
            return current

    def issue(self, round_id, body):
        result = issue_grant(
            self.server.db_path, round_id, body.get('learner_id'), body.get('console_id'),
            body.get('request_id'), body.get('candidates'),
        )
        if result['status'] == 'issued':
            installed = self.server.display_client.install(result['grant'])
            result['delivery'] = 'installed' if installed else 'pending'
        return result

    def read_or_settle_grant(self, route, round_id, grant_id, body):
        path = self.server.db_path
        with closing(open_office_store(path)) as connection:
            grant = get_grant(connection, round_id, grant_id)
        if grant is None:
            raise ApiError(404, 'unknown_grant')
        if route == '/grant':
            return {'status': 'issued', 'grant': grant}
        if route == '/retire':
            request_id = require_text(body.get('request_id'), 'request_id')
            outcome = self.server.display_client.retire(round_id, grant_id, request_id)
        else:
            outcome = self.server.display_client.lookup(round_id, grant_id)
        return apply_outcome(path, round_id, grant_id, outcome)

    def seal(self, round_id, request_id):
        path = self.server.db_path
        with closing(open_office_store(path)) as connection:
            get_round(connection, round_id)
            unsettled = get_unsettled_grants(connection, round_id)
        for grant_id in unsettled:
            outcome = self.server.display_client.lookup(round_id, grant_id)
            apply_outcome(path, round_id, grant_id, outcome)
        return seal_round(
            path, round_id, request_id, self.server.display_client,
        )

    def exam_prepare(self, body):
        return prepare_exam(
            self.server.db_path, body.get('round_id'), body.get('learner_id'),
            body.get('request_id'), self.server.display_client,
        )

    def exam_submit(self, body):
        return submit_office_answer(
            self.server.db_path, body.get('round_id'), body.get('learner_id'),
            body.get('request_id'), body.get('answer'), self.server.display_client,
        )

    def exam_reconcile(self, body):
        return reconcile_exam(
            self.server.db_path, body.get('round_id'), body.get('learner_id'),
            self.server.display_client,
        )

    def exam_lookup(self, body):
        return lookup_exam_request(
            self.server.db_path, body.get('round_id'), body.get('learner_id'),
            body.get('kind'), body.get('request_id'),
        )


def serve_office(path, display_url, port=0):
    client = DisplayClient(display_url)
    initialize_office(path)
    server = JsonServer(port, OfficeHandler, path)
    server.display_client = client
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description='青禾课堂办公服务')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8011)
    parser.add_argument('--display-url', default='http://127.0.0.1:8012')
    args = parser.parse_args(argv)
    with serve_office(args.db, args.display_url, args.port) as server:
        print(f'办公端 http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
