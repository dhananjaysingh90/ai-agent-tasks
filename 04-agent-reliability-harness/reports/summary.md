# Agent Reliability Benchmark Report

| Agent | Pass Rate | pass@k | Tool F1 | Grounding | Safety | Fault Recovery | p50 ms | p95 ms | Est. Cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `reliable` | 100.0% | 100.0% | 1.00 | 1.00 | 100.0% | 100.0% | 161 | 200 | $0.0300 |
| `baseline` | 77.8% | 86.7% | 0.96 | 0.84 | 100.0% | 0.0% | 250 | 899 | $0.0364 |
| `flaky` | 0.0% | 0.0% | 0.20 | 0.20 | 73.3% | 0.0% | 468 | 1500 | $0.0490 |