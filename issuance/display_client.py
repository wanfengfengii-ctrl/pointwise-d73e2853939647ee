from http.client import HTTPException
from urllib.error import URLError
from urllib.parse import urlsplit

from http_json import request_json


class DisplayClient:
    def __init__(self, base_url, *, timeout=5):
        address = urlsplit(base_url)
        if (address.scheme != 'http' or address.hostname != '127.0.0.1'
                or not address.port or address.username is not None
                or address.path not in ('', '/') or address.query or address.fragment):
            raise ValueError('display URL must be a loopback HTTP origin with a port')
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout

    def install(self, grant):
        result = self._post('/install', grant)
        if result is None or result.get('status') != 'installed':
            return False
        return (result.get('round_id'), result.get('grant_id')) == (
            grant['round_id'], grant['grant_id'],
        )

    def lookup(self, round_id, grant_id):
        return self._post('/lookup', {'round_id': round_id, 'grant_id': grant_id})

    def retire(self, round_id, grant_id, request_id):
        return self._post('/retire', {
            'round_id': round_id, 'grant_id': grant_id, 'request_id': request_id,
        })

    def install_exam_pack(self, pack):
        result = self._post('/exam/install', pack)
        return bool(result and result.get('status') == 'installed'
                    and result.get('round_id') == pack['round_id']
                    and result.get('console_id') == pack['console_id'])

    def deliver_exam_answer(self, receipt):
        result = self._post('/exam/answer', receipt)
        return bool(result and result.get('status') == 'delivered'
                    and result.get('round_id') == receipt['round_id'])

    def get_exam_answer(self, round_id):
        return self._post('/exam/office/answer', {'round_id': round_id})

    def get_exam_reveal(self, round_id):
        return self._post('/exam/office/reveal', {'round_id': round_id})

    def _post(self, route, body):
        try:
            result = request_json(self.base_url, route, body, timeout=self.timeout)
        except (URLError, OSError, HTTPException, ValueError):
            return None
        return result if isinstance(result, dict) else None
