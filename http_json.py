import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import ProxyHandler, Request, build_opener


class ApiError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def require_object(value):
    if not isinstance(value, dict):
        raise ApiError(400, 'object_required')
    return value


def require_array(value, field):
    if not isinstance(value, list):
        raise ApiError(400, 'invalid_' + field)
    return value


def require_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, 'invalid_' + field)
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ApiError(400, 'invalid_' + field) from exc
    return value


def require_positive_int(value, field):
    if type(value) is not int or not 0 < value < 2**63:
        raise ApiError(400, 'invalid_' + field)
    return value


def encode_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def request_json(base_url, route, body, *, timeout=5):
    request = Request(
        base_url + route,
        data=encode_json(body).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    opener = build_opener(ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


class JsonServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, port, handler_class, db_path):
        self.db_path = db_path
        super().__init__(('127.0.0.1', port), handler_class)


class JsonHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            body = self.read_object()
            result = self.dispatch(self.path, body)
        except ApiError as exc:
            self.reply(exc.status, {'status': 'error', 'code': exc.code})
            return
        self.reply(200, result)

    def read_object(self):
        try:
            length = int(self.headers.get('Content-Length', ''))
            if length <= 0:
                raise ValueError('invalid content length')
            payload = self.rfile.read(length)
            if len(payload) != length:
                raise ValueError('incomplete body')
            value = json.loads(payload.decode('utf-8'))
        except ValueError as exc:
            raise ApiError(400, 'invalid_json') from exc
        return require_object(value)

    def reply(self, status, result):
        payload = encode_json(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def log_message(self, format, *args):
        pass
