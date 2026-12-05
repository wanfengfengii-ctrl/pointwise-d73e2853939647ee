import argparse
from contextlib import closing

from display.console_store import initialize_display_schema, open_display_store
from display.install import install_grant
from display.present import present_example
from display.receipts import lookup_outcome, read_terminal_entries
from display.retire import retire_grant
from exams.console import (
    install_exam_pack,
    lookup_site_request,
    read_answer_for_office,
    read_reveal_for_office,
    reveal_exam,
    store_office_answer,
    submit_site_answer,
)
from exams.schema import initialize_console_exam_schema
from http_json import ApiError, JsonHandler, JsonServer, encode_json, require_text


def show_console(path, round_id, console_id=None):
    round_id = require_text(round_id, 'round_id')
    if console_id is not None:
        console_id = require_text(console_id, 'console_id')
    with closing(open_display_store(path)) as connection:
        return read_terminal_entries(connection, round_id, console_id)


class ConsoleHandler(JsonHandler):
    def dispatch(self, route, body):
        path = self.server.db_path
        if route == '/install':
            return install_grant(path, body)
        if route == '/entries':
            return {'entries': show_console(path, body.get('round_id'), body.get('console_id'))}
        if route == '/exam/install':
            return install_exam_pack(path, body)
        if route == '/exam/answer':
            return store_office_answer(path, body)
        if route == '/exam/office/answer':
            return read_answer_for_office(
                path, require_text(body.get('round_id'), 'round_id'),
            )
        if route == '/exam/office/reveal':
            return read_reveal_for_office(
                path, require_text(body.get('round_id'), 'round_id'),
            )
        if route == '/exam/submit':
            return submit_site_answer(
                path, body.get('round_id'), body.get('learner_id'),
                body.get('console_id'), body.get('request_id'), body.get('answer'),
            )
        if route == '/exam/reveal':
            return reveal_exam(
                path, body.get('round_id'), body.get('learner_id'),
                body.get('console_id'), body.get('request_id'), body.get('answer_id'),
            )
        if route == '/exam/lookup':
            return lookup_site_request(
                path, body.get('round_id'), body.get('learner_id'),
                body.get('console_id'), body.get('kind'), body.get('request_id'),
            )
        if route not in ('/present', '/lookup', '/retire'):
            raise ApiError(404, 'unknown_route')
        round_id = require_text(body.get('round_id'), 'round_id')
        grant_id = require_text(body.get('grant_id'), 'grant_id')
        if route == '/present':
            outcome = present_example(path, round_id, grant_id, body.get('console_id'), body.get('sample_id'))
        elif route == '/retire':
            outcome = retire_grant(path, round_id, grant_id, body.get('request_id'))
        else:
            with closing(open_display_store(path)) as connection:
                outcome = lookup_outcome(connection, round_id, grant_id)
        return outcome.to_dict()


def serve_console(path, port=0, *, handler_class=ConsoleHandler):
    with closing(open_display_store(path)) as connection:
        initialize_display_schema(connection)
        initialize_console_exam_schema(connection)
    return JsonServer(port, handler_class, path)


def main(argv=None):
    parser = argparse.ArgumentParser(description='青禾课堂现场实显服务')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8012)
    parser.add_argument('--show-round')
    parser.add_argument('--console-id')
    args = parser.parse_args(argv)
    if args.show_round is not None:
        print(encode_json(show_console(args.db, args.show_round, args.console_id)))
        return
    if args.console_id is not None:
        parser.error('--console-id requires --show-round')
    with serve_console(args.db, args.port) as server:
        print(f'现场端 http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
