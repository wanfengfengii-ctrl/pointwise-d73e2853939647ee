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

    def _post(self, route, body):
        try:
            result = request_json(self.base_url, route, body, timeout=self.timeout)
        except (URLError, OSError, HTTPException, ValueError):
            return None
        return result if isinstance(result, dict) else None
