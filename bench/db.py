import http.client
import json
import os

import psycopg

DSN = os.environ.get("BENCH_DSN", "postgresql://postgres:bench@127.0.0.1:55432/bench")
OS_HOST = os.environ.get("BENCH_OPENSEARCH", "127.0.0.1:59200")
INDEX = "records"


def connect():
    # Without this, psycopg prepares a query that repeats, and Postgres may then
    # reuse a generic plan that ignores the search term. Here that plan walked the
    # recency indexes and took more than 20 seconds for a record number.
    return psycopg.connect(DSN, autocommit=True, prepare_threshold=None)


class OpenSearch:
    """A tiny keep-alive client, to avoid measuring a library."""

    def __init__(self):
        self.http = http.client.HTTPConnection(OS_HOST, timeout=600)

    def call(self, method, path, body=None):
        if isinstance(body, dict):
            body = json.dumps(body)
        kind = "application/x-ndjson" if path.startswith("/_bulk") else "application/json"
        self.http.request(method, path, body, {"Content-Type": kind})
        response = self.http.getresponse()
        data = json.loads(response.read())
        if response.status >= 400:
            raise RuntimeError(f"{method} {path}: {response.status} {data}")
        return data
