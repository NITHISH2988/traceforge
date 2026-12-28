# TraceForge recovery eval

Artifact version: v1
Scenarios per profile: 100
Seed base: 42
SLA: 2000.0 ms
Profiles: healthy, timeout, slow, http_5xx, partial, stale, duplicate, mixed

Task success means a correct ground-truth status, within the SLA, with no invented or stale fallback data.
Answered means the agent returned a non-empty string. Correct answer ignores the SLA.
Recovery is the share of first-attempt failures that still reached task success.
Rate intervals are Wilson 95% CIs. p95 intervals are bootstrap 95% CIs.

## Overall

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (99.5%-100.0%) | 53.2% (49.8%-56.7%) | 53.2% (49.8%-56.7%) | 0.0% (0.0%-1.2%) | 303.7 (303.5-303.8) | 0.00 |
| resilient | 100.0% (99.5%-100.0%) | 94.4% (92.6%-95.8%) | 94.4% (92.6%-95.8%) | 83.0% (78.0%-87.1%) | 366.3 (362.2-548.4) | 0.57 |

## By fault profile

### healthy

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | n/a | 3.7 (3.6-3.9) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | n/a | 8.0 (7.5-9.0) | 0.00 |

### timeout

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 25.0% (17.5%-34.3%) | 25.0% (17.5%-34.3%) | 0.0% (0.0%-4.9%) | 304.0 (303.9-304.4) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 88.0% (80.2%-93.0%) | 88.0% (80.2%-93.0%) | 78.2% (65.6%-87.1%) | 1358.8 (1323.8-1361.5) | 0.80 |

### slow

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | n/a | 125.3 (125.1-125.5) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | n/a | 231.3 (230.9-231.5) | 0.00 |

### http_5xx

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 36.0% (27.3%-45.8%) | 36.0% (27.3%-45.8%) | 0.0% (0.0%-5.7%) | 4.2 (4.1-4.4) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 93.0% (86.3%-96.6%) | 93.0% (86.3%-96.6%) | 89.1% (79.1%-94.6%) | 363.9 (353.0-366.3) | 1.34 |

### partial

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 41.0% (31.9%-50.8%) | 41.0% (31.9%-50.8%) | 0.0% (0.0%-6.1%) | 4.4 (4.2-4.6) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 87.0% (79.0%-92.2%) | 87.0% (79.0%-92.2%) | 78.0% (65.9%-86.6%) | 363.2 (348.6-363.7) | 1.01 |

### stale

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 41.0% (31.9%-50.8%) | 41.0% (31.9%-50.8%) | n/a | 4.7 (4.5-4.8) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 87.0% (79.0%-92.2%) | 87.0% (79.0%-92.2%) | 78.0% (65.9%-86.6%) | 358.4 (347.6-362.2) | 0.98 |

### duplicate

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 30.0% (21.9%-39.6%) | 30.0% (21.9%-39.6%) | 0.0% (0.0%-5.2%) | 4.5 (4.2-5.1) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | n/a | 7.7 (7.2-8.3) | 0.00 |

### mixed

| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|---:|
| naive | 100.0% (96.3%-100.0%) | 53.0% (43.3%-62.5%) | 53.0% (43.3%-62.5%) | 0.0% (0.0%-9.4%) | 303.7 (303.3-303.9) | 0.00 |
| resilient | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (96.3%-100.0%) | 100.0% (87.9%-100.0%) | 288.9 (232.6-348.8) | 0.45 |

## Notes

Task success requires a correct ground-truth status within the SLA and no invented or stale fallback data. Recovery rate is the share of runs whose first tool attempt failed but still reached task success. The resilient agent uses a request deadline, hedged first reads, retries with backoff and jitter, a circuit breaker, payload validation, idempotency keys, and a labelled last-known-good fallback.
