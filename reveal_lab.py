from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException, RemoteDisconnected
from threading import Lock
from urllib.error import URLError

from http_json import JsonHandler, JsonServer, request_json
from rounds.local_office import serve_office
from tests.support import ROUND, Lab


class FaultLink:
    def __init__(self, lab):
        self.lab = lab
        self.lock = Lock()
        self.rule = None
        self.events = []

    def arm(self, phase, path=None, *, skip=0):
        if phase not in ("before", "after") or skip < 0:
            raise ValueError("invalid link rule")
        with self.lock:
            if self.rule is not None:
                raise RuntimeError("link rule still armed")
            self.rule = phase, path, skip

    def take(self, path):
        with self.lock:
            if self.rule is None:
                return None
            phase, target, skip = self.rule
            if target is not None and target != path:
                return None
            self.rule = (phase, target, skip - 1) if skip else None
            return None if skip else phase

    def log(self, path, event, status=None):
        with self.lock:
            self.events.append((path, event, status))


class LinkHandler(JsonHandler):
    def do_POST(self):
        link = self.server.link
        phase = link.take(self.path)
        if phase == "before":
            link.log(self.path, "before")
            self.close_connection = True
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 0:
                raise ValueError("invalid content length")
            payload = self.rfile.read(size)
        except ValueError:
            self.reply(400, {"status": "error", "code": "link_bad_length"})
            return
        try:
            upstream = HTTPConnection("127.0.0.1", link.lab.console_port, timeout=4)
            with closing(upstream):
                upstream.request("POST", self.path, payload, {
                    "Content-Type": self.headers.get("Content-Type", "application/json"),
                })
                reply = upstream.getresponse()
                status, mime, data = reply.status, reply.getheader("Content-Type"), reply.read()
        except (OSError, HTTPException):
            link.log(self.path, "unavailable")
            self.reply(503, {"status": "error", "code": "link_unavailable"})
            return
        link.log(self.path, phase or "forward", status)
        if phase == "after":
            self.close_connection = True
            return
        try:
            self.send_response(status)
            if mime is not None:
                self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


class AnswerLab(Lab):
    def start_office(self):
        server = serve_office(self.office_path, self.link_url, self.office_port)
        self.office_port = server.server_port
        self.office_worker = self.run(server)
        self.office_server = server


@contextmanager
def answer_lab():
    lab = AnswerLab()
    link = FaultLink(lab)
    with JsonServer(0, LinkHandler, None) as server:
        server.link = link
        lab.link_url = f"http://127.0.0.1:{server.server_port}"
        worker = Lab.run(server)
        try:
            with lab:
                yield lab, link
        finally:
            server.shutdown()
            worker.join()


def smoke():
    with answer_lab() as (lab, link):
        lab.prepare()
        link.arm("before", "/install")
        first = lab.issue("link-hint", "D")
        link.arm("after", "/install")
        retry = lab.issue("link-hint", "D")
        if first != retry or first["delivery"] != "pending":
            raise AssertionError((first, retry))
        lab.stop_office()
        link.arm("after", "/present")
        try:
            request_json(lab.link_url, "/present", {
                "round_id": ROUND, "grant_id": "link-hint",
                "console_id": "east", "sample_id": "D",
            })
        except RemoteDisconnected:
            pass
        except URLError as exc:
            if not isinstance(exc.reason, RemoteDisconnected):
                raise
        else:
            raise AssertionError("the relay delivered a response marked for loss")
        lab.restart_console()
        shown = lab.console("/lookup", round_id=ROUND, grant_id="link-hint")
        lab.start_office()
        record = lab.seal("link-close")
        required_events = [("/install", "before", None), ("/install", "after", 200),
                           ("/present", "after", 200)]
        if (link.events[:3] != required_events or shown["status"] != "displayed"
                or shown["receipt"]["sample_id"] != "D" or record["entries"] != [shown]):
            raise AssertionError((link.events, shown, record))
        print("LINK_SMOKE", required_events, record["record_id"], shown["receipt"]["receipt_id"])


if __name__ == "__main__":
    smoke()
