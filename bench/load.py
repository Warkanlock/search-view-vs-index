"""Steps that build the data. Each one is a command: see the Makefile."""
import json
import sys
import time
from multiprocessing import Pool

from .db import INDEX, OpenSearch, connect
from .generate import rows
from .spec import TYPES, counts, create_table, create_view, search_text, table, title

CHUNK = 50_000
BULK = 3_000


def _copy(job):
    record_type, first, n = job
    with connect() as db, db.cursor() as cur:
        with cur.copy(f"COPY {table(record_type)} FROM STDIN") as copy:
            copy.write("".join("\t".join(map(str, r)) + "\n" for r in rows(record_type, first, n)))


def _run(sql):
    with connect() as db:
        db.execute("SET max_parallel_maintenance_workers = 0")
        db.execute(sql)


def _each_table(make_sql):
    """Run one statement per table, biggest tables first, 4 at a time."""
    order = sorted(TYPES, key=lambda t: -TYPES[t][0])
    with Pool(4) as pool:
        pool.map(_run, [make_sql(t) for t in order], chunksize=1)


def postgres(total):
    """Tables, rows, the view, and the indexes any application would have."""
    with connect() as db:
        db.execute("DROP VIEW IF EXISTS search_view")
        for t in TYPES:
            db.execute(f"DROP TABLE IF EXISTS {table(t)}")
            db.execute(create_table(t))
    jobs = [
        (t, first, min(CHUNK, n - first + 1))
        for t, n in counts(total).items()
        for first in range(1, n + 1, CHUNK)
    ]
    with Pool(4) as pool:
        for _ in pool.imap_unordered(_copy, jobs):
            pass
    _each_table(lambda t: f"ALTER TABLE {table(t)} ADD PRIMARY KEY (id)")
    _each_table(lambda t: f"CREATE INDEX {table(t)}_recent ON {table(t)} (tenant_id, created_at DESC)")
    _each_table(lambda t: f"VACUUM (ANALYZE) {table(t)}")
    with connect() as db:
        db.execute(create_view())


def trigram():
    """Trigram indexes on the exact text of each arm, plus recency indexes."""
    with connect() as db:
        db.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        db.execute("CREATE EXTENSION IF NOT EXISTS btree_gin")
    _each_table(
        lambda t: f"CREATE INDEX {table(t)}_trgm ON {table(t)} "
        f"USING gin (tenant_id, {search_text(t)} gin_trgm_ops)"
    )
    _each_table(lambda t: f"CREATE INDEX {table(t)}_created ON {table(t)} (created_at DESC)")
    _each_table(lambda t: f"VACUUM (ANALYZE) {table(t)}")


def fulltext():
    """Stored tsvector per table with a GIN index. Replaces the trigram ones."""
    with connect() as db:
        db.execute("DROP VIEW search_view")
        for t in TYPES:
            db.execute(f"DROP INDEX IF EXISTS {table(t)}_trgm")
    _each_table(
        lambda t: f"ALTER TABLE {table(t)} ADD COLUMN tsv tsvector GENERATED ALWAYS AS ("
        f"setweight(to_tsvector('simple', coalesce({title(t)}, '')), 'A') || "
        f"to_tsvector('simple', {search_text(t)})) STORED"
    )
    _each_table(lambda t: f"CREATE INDEX {table(t)}_tsv ON {table(t)} USING gin (tenant_id, tsv)")
    _each_table(lambda t: f"VACUUM (ANALYZE) {table(t)}")
    with connect() as db:
        db.execute(create_view(with_tsv=True))


def _index(job):
    record_type, first, last = job
    client, lines = OpenSearch(), []
    with connect() as db:
        found = db.execute(
            f"SELECT id, tenant_id, created_at, {title(record_type)}, {search_text(record_type)} "
            f"FROM {table(record_type)} WHERE id BETWEEN %s AND %s",
            (first, last),
        ).fetchall()
    for start in range(0, len(found), BULK):
        lines = []
        for id_, tenant, created, head, text in found[start : start + BULK]:
            lines.append(json.dumps({"index": {"_id": f"{record_type}:{id_}"}}))
            lines.append(json.dumps({
                "record_type": record_type, "record_id": id_, "tenant_id": tenant,
                "created_at": created.isoformat(), "title": head, "search_text": text,
            }))
        answer = client.call("POST", f"/_bulk?index={INDEX}", "\n".join(lines) + "\n")
        if answer["errors"]:
            raise RuntimeError("bulk write had errors")


def opensearch():
    """Index every row of Postgres. Default shard count and analyzer."""
    client = OpenSearch()
    client.call("DELETE", f"/{INDEX}?ignore_unavailable=true")
    client.call("PUT", f"/{INDEX}", {
        "settings": {"number_of_replicas": 0, "refresh_interval": "-1"},
        "mappings": {"properties": {
            "record_type": {"type": "keyword"}, "tenant_id": {"type": "keyword"},
            "record_id": {"type": "long"}, "created_at": {"type": "date"},
            "title": {"type": "text"}, "search_text": {"type": "text"},
        }},
    })
    with connect() as db:
        tops = {t: db.execute(f"SELECT max(id) FROM {table(t)}").fetchone()[0] for t in TYPES}
    jobs = [(t, a, a + CHUNK - 1) for t, top in tops.items() for a in range(1, top + 1, CHUNK)]
    with Pool(4) as pool:
        for _ in pool.imap_unordered(_index, jobs):
            pass
    client.call("PUT", f"/{INDEX}/_settings", {"index": {"refresh_interval": "1s"}})
    client.call("POST", f"/{INDEX}/_refresh")
    # Let background merges finish. No force merge: a live index never gets one.
    while client.call("GET", f"/{INDEX}/_stats/merge")["_all"]["total"]["merges"]["current"]:
        time.sleep(2)


if __name__ == "__main__":
    started = time.time()
    step, args = sys.argv[1], [int(a) for a in sys.argv[2:]]
    {"postgres": postgres, "trigram": trigram, "fulltext": fulltext, "opensearch": opensearch}[step](*args)
    print(f"{step}: {time.time() - started:.0f} s", flush=True)
