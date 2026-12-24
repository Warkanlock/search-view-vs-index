# Search view or search index?

A reproducible benchmark that runs the same searches over 9.6 million generated records in two places: a Postgres view with 20 `UNION ALL` arms, and an OpenSearch index with a copy of the same text.

![Median search time for six kinds of search and four setups, with one client and with eight. The values are in results/summary.md.](results/benchmark.svg)

## Results

Median times from [results/summary.md](results/summary.md), which also has the slowest search of each group and a small tenant.

| | View, no text index | View + trigram indexes | View + full-text indexes | OpenSearch + Postgres lookup |
|---|---:|---:|---:|---:|
| Record number, all records | 3.6 s | 20 ms | 2.7 ms | 6.7 ms |
| Company name, all records | 3.0 s | 48 ms | 7.3 ms | 10 ms |
| Common word, all records | 3.8 s | 554 ms | 440 ms | 10 ms |
| 8 clients at once, median | 3.0 s | 117 ms | 56 ms | 15 ms |
| 8 clients at once, 95th percentile | 12.0 s | 284 ms | 1.4 s | 33 ms |
| 8 clients at once, searches per second | 1.3 | 70 | 30 | 505 |

- **The view without a text index takes 3.0 to 3.8 seconds across all records.** Postgres reads every row of the 20 tables for almost every search.
- **Indexes fix most of that inside Postgres.** With one text index per table, the median of every kind of search is under 0.6 seconds. For record numbers and company names across all records, full-text search is faster than OpenSearch.
- **Common words are where the two Postgres options slow down.** Full-text search has to read and score every match before it can return the best 20, and one of the sampled words has 125,103 matches in the largest tenant alone. The trigram setup returns the newest matches and has no relevance ranking.
- **OpenSearch stays between 3 and 12 ms (median) for every kind of search,** ranking included. With 8 clients it completes 7 times more searches per second than the trigram setup.
- **The view wins one case.** For a common word inside the largest tenant it takes 6.5 ms, because it walks the records from newest to oldest and stops after 20 matches.

On this data, response time for one user is a reason to add indexes. The case for a separate search engine is ranking, common words and concurrent load.

## What runs

```mermaid
flowchart LR
    G[Generator<br/>fixed seed] -->|COPY| T[(20 Postgres tables)]
    T --> V[View<br/>20 UNION ALL arms]
    T -->|bulk writes| O[(OpenSearch index)]
    C[Benchmark client] -->|ILIKE or full-text| V
    C -->|1. search| O
    C -->|2. load records by ID| T
```

| Setup | Indexes | Search | Order |
|---|---|---|---|
| View, no text index | primary keys, `(tenant_id, created_at)` | `ILIKE '%word%'` | newest first |
| View + trigram indexes | the above, `(created_at)`, and GIN trigram on the exact text of each arm | `ILIKE '%word%'` | newest first |
| View + full-text indexes | the above without trigram, and GIN on a stored `tsvector` | `to_tsquery` with a prefix | `ts_rank` |
| OpenSearch + Postgres lookup | default analyzer, one shard | `match_bool_prefix` | BM25 |

The OpenSearch times include the second step, which loads the 20 records from Postgres by primary key.

## Data

`bench/spec.py` lists 20 record types, from 0.1% to 24% of the rows, each with its own text columns. All words, names and cities are built from random syllables. Word frequency follows a Zipf curve. The records belong to 200 tenants, and the largest one has about 17% of them.

Each search asks for the first 20 results. All its words must match, and the last one may be unfinished, because people search while they type. Every kind of search uses 10 terms, with one warm-up and two timed runs per term.

## Run it

You need Docker, Python 3.10 or later, 14 GB of memory and about 20 GB of disk.

```sh
make all                 # 9.6 million rows, about 30 minutes
make all ROWS=200000     # a quick check, a few minutes
make clean               # delete the containers and their data
```

The published numbers come from a cloud virtual machine with 4 vCPUs (Intel Xeon, 2.10 GHz) and 15 GB of memory, on 23 December 2026. It ran PostgreSQL 17.12 and OpenSearch 3.10.1. Each container could use 4 CPUs and 6 GB, and only one engine was under load at a time.

## Limits

- The data is synthetic. Real text has longer fields, more languages and typing errors.
- Everything fits in memory. With cold caches or a bigger data set, all the times go up, and the view without a text index has the most to read.
- The client shares the 4 CPUs with the engines, and its 8 clients are threads of one Python process. The throughput numbers are useful to compare the setups and are not a capacity limit.
- Nothing writes while the searches run, so the cost of keeping the indexes up to date is not measured.
- The arms of the view have no joins. A view that joins other tables to build its text would be slower, and a trigram index on one table could not cover that text.
- `ILIKE` finds a word inside a longer one and the other two setups do not, so some counts differ. Each file in `results/` has the number of matches for a sample of the terms.
- The client turns off prepared statements. With them, Postgres switched to a generic plan after a few runs of the same query, and a record number took more than 20 seconds with the trigram indexes in place.
- JIT compilation is off in Postgres, to avoid compiling a plan with 20 arms for each search.

## License

[MIT](LICENSE)
