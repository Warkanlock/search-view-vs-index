"""Time the same searches against one setup and append them to results/.

Every search means the same thing everywhere: all the words must match, and the
last one may be unfinished, because people search while they type.
"""
import json
import math
import random
import statistics
import sys
import threading
import time
from pathlib import Path

from .db import INDEX, OpenSearch, connect
from .generate import WORDS
from .spec import TYPES, table

RESULTS = Path(__file__).parent.parent / "results"
LIMIT = 20
SCOPES = {"all records": None, "largest tenant": 1, "1% tenant": 17}


def terms(db, per_kind):
    """Search terms per scope, taken from the data so that they have results."""
    rng, out = random.Random("terms"), {}
    for scope, tenant in SCOPES.items():
        where = f"WHERE tenant_id = {tenant}" if tenant else ""
        orders = db.execute(
            f"SELECT number, customer FROM orders_t {where} ORDER BY md5(id::text) LIMIT {per_kind}"
        ).fetchall()
        out[scope] = {
            "record number": [number for number, _ in orders],
            "company name": [customer for _, customer in orders],
            "unfinished name": [customer[:-3] for _, customer in orders],
            "common word": rng.sample(WORDS[5:50], per_kind),
            "two words": [" ".join(rng.sample(WORDS[20:300], 2)) for _ in range(per_kind)],
            "no match": [f"qx{rng.randrange(10**6):06d}" for _ in range(per_kind)],
        }
    return out


class Like:
    """What the original kind of view does: ILIKE, newest first, no ranking."""

    def __init__(self):
        self.db = connect()

    def _where(self, term, tenant):
        words = term.split()
        sql = " AND ".join(["search_text ILIKE %s"] * len(words))
        return sql + (f" AND tenant_id = {tenant}" if tenant else ""), [f"%{w}%" for w in words]

    def search(self, term, tenant):
        where, args = self._where(term, tenant)
        return self.db.execute(
            f"SELECT search_id, record_type, record_id, title FROM search_view "
            f"WHERE {where} ORDER BY created_at DESC LIMIT {LIMIT}", args).fetchall()

    def count(self, term, tenant):
        where, args = self._where(term, tenant)
        return self.db.execute(f"SELECT count(*) FROM search_view WHERE {where}", args).fetchone()[0]


class FullText(Like):
    """Postgres full-text search through the same view, ranked by ts_rank."""

    def _where(self, term, tenant):
        query = " & ".join(term.lower().split()) + ":*"
        sql = "tsv @@ to_tsquery('simple', %s)"
        return sql + (f" AND tenant_id = {tenant}" if tenant else ""), [query]

    def search(self, term, tenant):
        where, args = self._where(term, tenant)
        return self.db.execute(
            f"SELECT search_id, record_type, record_id, title FROM search_view WHERE {where} "
            f"ORDER BY ts_rank(tsv, to_tsquery('simple', %s)) DESC, created_at DESC LIMIT {LIMIT}",
            args + args).fetchall()


class Index:
    """OpenSearch ranks and returns IDs, then Postgres returns the records."""

    def __init__(self):
        self.db, self.client = connect(), OpenSearch()

    def _query(self, term, tenant):
        text = {"match_bool_prefix": {"search_text": {"query": term, "operator": "and"}}}
        query = {"must": [text], "should": [{"match": {"title": {"query": term, "boost": 2}}}]}
        if tenant:
            query["filter"] = [{"term": {"tenant_id": str(tenant)}}]
        return {"bool": query}

    def search(self, term, tenant):
        answer = self.client.call("POST", f"/{INDEX}/_search", {
            "size": LIMIT, "_source": ["record_type", "record_id"], "query": self._query(term, tenant)})
        hits = [(h["_source"]["record_type"], h["_source"]["record_id"]) for h in answer["hits"]["hits"]]
        by_type = {}
        for record_type, record_id in hits:
            by_type.setdefault(record_type, []).append(record_id)
        found = {}
        for record_type, ids in by_type.items():
            for row in self.db.execute(f"SELECT * FROM {table(record_type)} WHERE id = ANY(%s)", (ids,)):
                found[record_type, row[0]] = row
        return [found[h] for h in hits if h in found]

    def count(self, term, tenant):
        return self.client.call("POST", f"/{INDEX}/_count", {"query": self._query(term, tenant)})["count"]


SETUPS = {"view": Like, "trigram": Like, "fulltext": FullText, "opensearch": Index}


def summary(times):
    ordered = sorted(times)
    return {
        "median_ms": round(statistics.median(ordered) * 1000, 1),
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1] * 1000, 1),
        "max_ms": round(ordered[-1] * 1000, 1),
        "samples": len(ordered),
    }


def one_client(engine, cases, passes):
    """One warm-up search per term, then `passes` timed ones."""
    out = {}
    for scope, kinds in cases.items():
        for kind, words in kinds.items():
            times = []
            for word in words:
                for n in range(passes + 1):
                    start = time.perf_counter()
                    engine.search(word, SCOPES[scope])
                    if n:
                        times.append(time.perf_counter() - start)
            out.setdefault(scope, {})[kind] = summary(times)
            print(f"  {scope:15} {kind:16} {out[scope][kind]}", flush=True)
    return out


def many_clients(engine_class, cases, clients, seconds):
    """Clients that search without pause in the largest tenant, terms mixed."""
    mix = [w for words in cases["largest tenant"].values() for w in words]
    times, lock, barrier = [], threading.Lock(), threading.Barrier(clients)

    def work(n):
        rng, engine, mine = random.Random(n), engine_class(), []
        barrier.wait()
        end = time.perf_counter() + seconds
        while (start := time.perf_counter()) < end:
            engine.search(rng.choice(mix), 1)
            mine.append(time.perf_counter() - start)
        with lock:
            times.extend(mine)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(clients)]
    started = time.perf_counter()
    [t.start() for t in threads]
    [t.join() for t in threads]
    return {**summary(times), "clients": clients,
            "searches_per_second": round(len(times) / (time.perf_counter() - started), 1)}


def main(setup, per_kind=10, passes=2, clients=8, seconds=30):
    with connect() as db:
        cases = terms(db, per_kind)
        size = db.execute(
            "SELECT sum(pg_table_size(relid)), sum(pg_indexes_size(relid)) FROM pg_stat_user_tables").fetchone()
        rows = sum(db.execute(f"SELECT count(*) FROM {table(t)}").fetchone()[0] for t in TYPES)
    engine = SETUPS[setup]()
    print(setup, flush=True)
    result = {"rows": rows, "postgres_table_bytes": int(size[0]), "postgres_index_bytes": int(size[1])}
    if setup == "opensearch":
        stats = engine.client.call("GET", f"/{INDEX}/_stats/store,docs,segments")["_all"]["primaries"]
        result["opensearch_docs"] = stats["docs"]["count"]
        result["opensearch_bytes"] = stats["store"]["size_in_bytes"]
        result["opensearch_segments"] = stats["segments"]["count"]
    result["one_client"] = one_client(engine, cases, passes)
    result["many_clients"] = many_clients(SETUPS[setup], cases, clients, seconds)
    print("  ", result["many_clients"], flush=True)
    # How many records match, to show that the engines answer the same question.
    result["matches"] = {
        scope: {kind: [engine.count(w, SCOPES[scope]) for w in words[:3]] for kind, words in kinds.items()}
        for scope, kinds in cases.items() if scope != "all records"
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{setup}.json").write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], *map(int, sys.argv[2:]))
