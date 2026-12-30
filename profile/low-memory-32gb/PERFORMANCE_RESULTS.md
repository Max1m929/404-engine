# 404 Engine — single-stream measurements, 30 December 2026

Two Tesla P100 PCIe 16 GiB at 125 W each, Xeon W-2125, 32 GB RAM, Linux 6.8, CUDA 12.9. [Method and profiles](PERFORMANCE.md).

## Short story: 48 input tokens, 4096 reserved positions

| Stage | First tok/s | Repeat tok/s | vs previous repeat | Accepted / offered (repeat) |
|---|---:|---:|---:|---:|
| host | 150.71 | 152.44 | — | 386 / 769 |
| peer | 48.08 | 152.80 | +0.24% | 386 / 768 |
| joint | 163.68 | 165.74 | +8.46% | 383 / 741 |
| leap | 184.07 | 185.99 | +12.22% | 378 / 706 |
| flow | 189.91 | 191.83 | +3.14% | 378 / 697 |
| mix5 | 215.59 | 220.23 | +14.80% | 368 / 649 |
| solo | 220.51 | 221.52 | +0.59% | 367 / 651 |

The full profile was 45.3% faster on repeat than host exchange on the same binary. Actual order: peer, host, joint, leap, flow, mix5, solo. All 14 generated sequences had the same SHA-256 over comma-separated token IDs: `84fb822e98bb313ab0373f0458d7bc2ec760cdc7443c775ddd57dbf8462c86e3`. All runs used the requested transport and reported zero prompt reuse and zero sampled process swap.

One pair per configuration, not error bars. Stage differences include changes in adaptive draft counts. The first process of each comparison was slow in both orders: in the earlier host-first pair, host ran at 48.32/148.99 and peer at 153.68/155.97 tok/s. Reversing the order moved the slow start to peer. No large standalone transport gain was reproduced.

## Context series: 65536 reserved positions

Each cell lists first / repeat. Prefill excludes model loading. The historical standard column uses the published host-only build.

| Input | Standard tok/s | Host tok/s | Solo tok/s | Host prefill s | Solo prefill s | Solo vs host repeat |
|---:|---:|---:|---:|---:|---:|---:|
| 48 | 166.82 / 169.26 | 150.43 / 152.23 | 214.59 / 220.52 | 0.16 / 0.15 | 0.16 / 0.15 | +44.86% |
| 4096 | 70.44 / 152.84 | 66.99 / 138.93 | 114.53 / 197.68 | 14.85 / 12.85 | 13.83 / 12.93 | +42.29% |
| 8192 | 75.32 / 150.30 | 71.31 / 136.49 | 178.75 / 189.41 | 26.74 / 26.36 | 26.29 / 26.45 | +38.78% |
| 16384 | 80.87 / 145.95 | 77.90 / 133.61 | 181.46 / 185.57 | 53.75 / 53.98 | 53.73 / 53.74 | +38.89% |
| 32768 | 86.38 / 142.66 | 84.13 / 131.03 | 176.91 / 180.00 | 109.94 / 110.13 | 108.86 / 109.18 | +37.37% |
| 64000 | 85.72 / 135.01 | 79.20 / 123.32 | 162.05 / 166.91 | 219.92 / 220.48 | 217.83 / 218.22 | +35.34% |

All 24 generations matched the published prompt and output token hashes for their input length. Every generation completed 768 tokens without prompt reuse. Sampled process swap was zero.

- long-host: 63.93 s to ready; peak sampled process RSS 28719 MiB (includes file-backed mappings), minimum available host memory 29286 MiB, minimum free VRAM [1690.0, 1690.0] MiB.
- long-solo: 61.86 s to ready; peak sampled process RSS 28368 MiB (includes file-backed mappings), minimum available host memory 29406 MiB, minimum free VRAM [1814.0, 1814.0] MiB.
