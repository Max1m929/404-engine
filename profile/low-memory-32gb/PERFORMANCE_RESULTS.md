# 404 Engine — single-stream measurements, 30 December 2026

Two Tesla P100 PCIe 16 GiB at 125 W each, Xeon W-2125, 32 GB RAM, Linux 6.8, CUDA 12.9. [Method and profiles](PERFORMANCE.md).

## Upstream Python speed test on 32 GB

**374 tok/s median, 401 peak, 0 of 80 at or above 404.** One run of Junk GPU Lab’s [speedtest.py](https://github.com/junkgpulab/404-engine/blob/373bc238f7bd149e5b40360995bccf234e03bc3b/speedtest.py) against its own server profile. This is a different workload from the story below. The benchmark asks for complete Python functions including signatures and imports. It measures decode speed, not correctness: no generated programs were executed.

- Qwen4 35B UD-Q4_K_XL, one chat, two P100 PCIe 16 GB at 125 W each, 32 GB system RAM. The upstream summary counts all devices reported by `nvidia-smi` and labels them using the first GPU's name. It printed three P100s here; the third device is a Quadro P400. The server config selects GPUs 0 and 1 only.
- Upstream `373bc238`, `engine-q4e/build.sh` with the default Pascal register pass (15 kernels), CUDA 12.9. Binary SHA-256 `fe89a99d5ff538c317435f59181c4e8d134b3608750fafe098423f514f680dc5`. Strata `c62d5e3a15b40ea51c96aae9e8d36928965f53ab` with the matching Qwen4 server patch. One-chat template → `profile404.py` → `run.sh`. No low-memory environment overrides. `qhead` requested, automatic Fold selection, NextN, spec 7, lookup 7, 65,536 positions, 4,096-token prefill chunks. P2P and CUDA graphs confirmed by engine log. Individual kernel launches were not traced.
- The lab ran the process tree in a temporary `systemd-run --user --scope -p MemorySwapMax=0` scope on a cgroup v2 host and checked `memory.swap.max` before launch. The normal profile and a separate `Q4E_TABLES_PIN=1` attempt both tripped our swap guard during load before benchmarking. Locking the PLE table alone did not prevent the server process from swapping. No system-wide swap change. The [P2P prerequisites](PERFORMANCE.md) apply.
- Ready in 195.13 s. Minimum sampled available system memory 9,548 MiB, minimum free VRAM 1,108 MiB per card, peak sampled temperatures 46/47 °C. These are measurements of this run, not minimum requirements.
- Temperature 0, reasoning off, three warm-ups excluded. All 80 measured rates matched native logs within rounding. All 80 finished with `stop`: 13,488 generated tokens, 2,261 windows, 11,201 of 11,972 proposed tokens accepted (93.6%). The first measured request reused 178 prompt tokens from warm-up; the other 79 reused none.

## Upstream build with fresh story prompts

The same upstream build and generated one-chat engine settings as the Python test above, driven directly via the native protocol with fixed prompt token IDs. **One override:** `Q4E_PARK_MIB=0`. With the upstream defaults, `--conversation-cache-mib 0` still allows parking; a preliminary repeat reused 4,095 of 4,096 tokens. We stopped that trial and excluded it from this table. All six measurements below used zero cached prompt tokens and produced 768 tokens in a 65,536-position window.

| Input | Decode tok/s first / repeat | Prefill s first / repeat | Repeat decode s | Repeat prefill + decode s | Previous Solo total s |
|---:|---:|---:|---:|---:|---:|
| 48 | 230.47 / 230.26 | 0.115 / 0.120 | 3.335 | 3.455 | 3.64 |
| 4,096 | 206.45 / 208.00 | 1.914 / 1.914 | 3.692 | 5.606 | 16.82 |
| 64,000 | 193.82 / 193.39 | 31.009 / 31.379 | 3.971 | 35.350 | 222.83 |

The final column uses the earlier Solo repeat at the same reservation and input length, not the 4,096-position short test. At 64,000 input tokens, prefill was 6.95× faster, decode 15.87% faster, and the sum of those two times fell by a factor of 6.30. Model startup (196.82 s for the new run) is excluded. No sampled process swap; at least 1,122 MiB VRAM free per card. The engine reported P2P, CUDA graphs and 4,096-token read chunks.

**Output difference:** all prompt hashes matched the earlier series. Each new pair had identical output token hashes within the pair, but none matched the earlier Solo output at that length. This compares complete configurations, not identical generated sequences or an isolated change to QHead or Fold. No quality equivalence is inferred.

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
