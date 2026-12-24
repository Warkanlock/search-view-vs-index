Rows: 9,600,000. Each cell is the median, then the slowest, of 20 searches.

### Search across all records

| Search | View, no text index | View + trigram indexes | View + full-text indexes | OpenSearch + Postgres lookup |
|---|---:|---:|---:|---:|
| record number | 3.6 s / 4.0 s | 20 ms / 39 ms | 2.7 ms / 14 ms | 6.7 ms / 9.4 ms |
| company name | 3.0 s / 3.7 s | 48 ms / 98 ms | 7.3 ms / 14 ms | 10 ms / 24 ms |
| unfinished name | 3.5 s / 3.7 s | 42 ms / 77 ms | 12 ms / 25 ms | 11 ms / 16 ms |
| common word | 3.8 s / 4.2 s | 554 ms / 660 ms | 440 ms / 1.3 s | 10 ms / 16 ms |
| two words | 3.6 s / 3.8 s | 58 ms / 87 ms | 19 ms / 30 ms | 11 ms / 19 ms |
| no match | 3.2 s / 3.5 s | 5.7 ms / 19 ms | 2.3 ms / 6.0 ms | 2.9 ms / 4.7 ms |

### Search inside the largest tenant

| Search | View, no text index | View + trigram indexes | View + full-text indexes | OpenSearch + Postgres lookup |
|---|---:|---:|---:|---:|
| record number | 3.2 s / 3.6 s | 26 ms / 65 ms | 3.3 ms / 6.9 ms | 4.9 ms / 7.9 ms |
| company name | 766 ms / 807 ms | 58 ms / 89 ms | 12 ms / 21 ms | 7.8 ms / 12 ms |
| unfinished name | 690 ms / 2.8 s | 49 ms / 66 ms | 25 ms / 50 ms | 8.6 ms / 15 ms |
| common word | 6.5 ms / 96 ms | 12 ms / 151 ms | 164 ms / 381 ms | 12 ms / 23 ms |
| two words | 663 ms / 782 ms | 72 ms / 113 ms | 35 ms / 89 ms | 10 ms / 18 ms |
| no match | 2.9 s / 3.3 s | 7.5 ms / 16 ms | 4.7 ms / 9.5 ms | 3.3 ms / 6.2 ms |

### Search inside a tenant with about 1% of the records

| Search | View, no text index | View + trigram indexes | View + full-text indexes | OpenSearch + Postgres lookup |
|---|---:|---:|---:|---:|
| record number | 101 ms / 120 ms | 20 ms / 34 ms | 5.2 ms / 9.8 ms | 4.0 ms / 5.9 ms |
| company name | 98 ms / 119 ms | 34 ms / 44 ms | 5.2 ms / 15 ms | 5.2 ms / 10 ms |
| unfinished name | 89 ms / 113 ms | 30 ms / 42 ms | 11 ms / 32 ms | 6.0 ms / 9.6 ms |
| common word | 13 ms / 107 ms | 16 ms / 34 ms | 102 ms / 217 ms | 7.9 ms / 12 ms |
| two words | 94 ms / 123 ms | 42 ms / 61 ms | 22 ms / 64 ms | 7.0 ms / 12 ms |
| no match | 100 ms / 123 ms | 4.5 ms / 5.2 ms | 2.8 ms / 3.1 ms | 2.8 ms / 4.2 ms |

### 8 clients at the same time, inside the largest tenant

|  | View, no text index | View + trigram indexes | View + full-text indexes | OpenSearch + Postgres lookup |
|---|---:|---:|---:|---:|
| median | 3.0 s | 117 ms | 56 ms | 15 ms |
| 95th percentile | 12.0 s | 284 ms | 1.4 s | 33 ms |
| searches per second | 1.3 | 70.0 | 30.2 | 505.1 |

### Size on disk

| | Tables | Indexes |
|---|---:|---:|
| View, no text index | 1.4 GB | 0.5 GB |
| View + trigram indexes | 1.4 GB | 2.0 GB |
| View + full-text indexes | 3.2 GB | 1.7 GB |
| OpenSearch index | | 2.0 GB |
