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
