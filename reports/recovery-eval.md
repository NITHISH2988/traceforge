# TraceForge recovery eval

Scenarios per profile: 8
Seed base: 42
Profiles: healthy, timeout, slow, http_5xx, partial, stale, duplicate, mixed

## Overall

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 62.5% | 0.0% | 407.9 | 0.00 |
| resilient | 100.0% | 84.4% | 50.0% | 866.3 | 0.25 |

## By fault profile

### healthy

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 100.0% | n/a | 6.7 | 0.00 |
| resilient | 100.0% | 100.0% | n/a | 6.1 | 0.00 |

### timeout

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 25.0% | 0.0% | 408.1 | 0.00 |
| resilient | 100.0% | 50.0% | 33.3% | 938.5 | 0.38 |

### slow

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 100.0% | n/a | 192.0 | 0.00 |
| resilient | 100.0% | 100.0% | n/a | 189.6 | 0.00 |

### http_5xx

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 62.5% | 0.0% | 5.9 | 0.00 |
| resilient | 100.0% | 87.5% | 66.7% | 146.3 | 0.50 |

### partial

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 50.0% | 0.0% | 6.0 | 0.00 |
| resilient | 100.0% | 62.5% | 25.0% | 181.7 | 0.25 |

### stale

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 37.5% | n/a | 6.2 | 0.00 |
| resilient | 100.0% | 75.0% | 60.0% | 196.1 | 0.50 |

### duplicate

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 50.0% | 0.0% | 7.0 | 0.00 |
| resilient | 100.0% | 100.0% | n/a | 6.9 | 0.00 |

### mixed

| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |
|---|---:|---:|---:|---:|---:|
| naive | 100.0% | 75.0% | 0.0% | 408.8 | 0.00 |
| resilient | 100.0% | 100.0% | 100.0% | 326.8 | 0.38 |

## Notes

Recovery rate is the share of runs whose first tool attempt failed but still produced the ground-truth order status. The resilient agent uses timeouts, retries with backoff and jitter, a circuit breaker, payload validation, and idempotency keys.
