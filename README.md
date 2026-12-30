# 404 Engine on 32 GB RAM — 374 tok/s median on Python tasks, 193.39 tok/s story decode at 64k input

**[Original 80-task Python speed test](profile/low-memory-32gb/PERFORMANCE_RESULTS.md#upstream-python-speed-test-on-32-gb): 374 tok/s median, 401 peak** on two P100s at 125 W each. The upstream server profile ran on 32 GB in a temporary process group with swap disabled for that group. This measures function completion speed, not code correctness.

**[Fresh story prompts](profile/low-memory-32gb/PERFORMANCE_RESULTS.md#upstream-build-with-fresh-story-prompts):** with conversation parking disabled, the upstream build reached **230.26 tok/s at 48 input tokens and 193.39 at 64,000** on repeat. At 64,000, it spent 31.38 s reading and 3.97 s generating 768 tokens, versus 218.22 s and 4.60 s in the earlier Solo profile. No prompt reuse. Output tokens matched within each new pair but differed from the earlier profile.

## Earlier reduced-memory Solo profile

Two Tesla P100 PCIe 16 GB cards at **125 W each**, Qwen4 35B UD-Q4_K_XL, one chat, temperature 0. On [Junk GPU Lab’s original 404 Engine](https://github.com/junkgpulab/404-engine/tree/373bc238f7bd149e5b40360995bccf234e03bc3b), the reduced-memory Solo P2P profile decoded **220.51 tok/s first and 221.52 tok/s on repeat** with 48 input tokens, 4,096 reserved positions and 768 generated tokens. These are decode rates, excluding model load and prompt processing.

**At 64,000 input tokens** in a 65,536-position window, the same Solo profile reached **162.05 tok/s first and 166.91 tok/s on repeat**, versus 79.20 and 123.32 with host exchange on the same binary. The warm run spent **218.22 s on prefill** and **4.60 s on decode**. All 24 generations across six lengths matched the historical token hashes, with zero prompt tokens reused. [Full context series](profile/low-memory-32gb/PERFORMANCE_RESULTS.md#context-series-65536-reserved-positions).

| Same original binary, short prompt | Warm repeat (tok/s) |
|---|---:|
| Host exchange | 152.44 |
| P2P exchange only | 152.80 |
| P2P + Joint + Leap + Flow + Mix5 + Solo | **221.52** |

All 14 generations across seven configurations produced identical token IDs. The Solo configuration was **45.3% faster than host exchange** in this comparison. Switching transport alone gained only 0.24%. These are single pairs, not sustained throughput guarantees. The optimized kernels are upstream’s work; this fork provides the low-memory profiles and measurements.

- **[Standard host-only build](profile/low-memory-32gb/README.md)** — the default recommendation for a normal Linux host with IOMMU enabled.
- **[Optional performance experiment](profile/low-memory-32gb/PERFORMANCE.md)** — for qualified bare-metal P2P systems only. The original binary can probe peers even when host exchange is selected. Read the hardware and DMA-isolation requirements before running it.
- **[Measured stages and method](profile/low-memory-32gb/PERFORMANCE_RESULTS.md)** — first vs repeat, actual transport, draft counts and token hashes.

## Standard host-only profile — 135.01 tok/s on repeat at 64,000 input tokens

This fork adds an optional [32 GB system RAM profile](profile/low-memory-32gb/README.md) to [Junk GPU Lab’s 404 Engine](https://github.com/junkgpulab/404-engine/tree/373bc238f7bd149e5b40360995bccf234e03bc3b). Tested with Qwen4 35B UD-Q4_K_XL, two Tesla P100 PCIe 16 GB cards at 125 W each, host-only inter-GPU exchange, MTP and lookup.

**Decode only, not time to first token.** Each row is one pair of 768-token story generations at temperature 0. Both runs processed the entire input. At 64,000 input tokens the repeat took **223.20 s to read the prompt** and **5.69 s to generate**. The first generation at that length ran at **85.72 tok/s**.

| Window | Input tokens | First at this length (tok/s) | Warm repeat (tok/s) |
|---:|---:|---:|---:|
| 4,096 | 48 | 49.78 | 164.03 |
| 65,536 | 48 | 166.82 | 169.26 |
| 65,536 | 4,096 | 70.44 | 152.84 |
| 65,536 | 8,192 | 75.32 | 150.30 |
| 65,536 | 16,384 | 80.87 | 145.95 |
| 65,536 | 32,768 | 86.38 | 142.66 |
| 65,536 | 64,000 | 85.72 | 135.01 |

Longer prompts use synthetic station records before the same story request. No prompt tokens were reused. Outputs matched within each pair. A repeat is not a guaranteed sustained rate. [Test method, prefill times and capacity results](profile/low-memory-32gb/CONTEXT.md). The bundled lookup script defaults to the short 4,096-window workload.

---

## Original upstream README — Junk GPU Lab

The following performance claims are upstream’s own benchmarks on a different setup.

**Qwen 4 35B at 404 tokens per second and more, on two Tesla P100 cards from 2016.**

> **This needs two Tesla P100 16 GB cards. It does not run on anything else.** Two P40s? [Scream](https://github.com/Megla123/Scream-P100) has a build for your cards.

404 Engine is the Q4E engine of [Scream-P100](https://github.com/Megla123/Scream-P100) with its writing part rewritten for the P100. The model file stays the same, and so do the answers: at temperature 0 all 80 test answers match the original engine word for word.

## Speed

Two P100s, 175 W a card, one chat, temperature 0, through the server, tokens per second:

| Test | 404 Engine |
|---|---|
| 80 short Python tasks (HumanEval+), middle speed | **403** |
| The same 80 tasks, fastest / how many reach 404 | **429** / 36 |
| Python file edit / text file edit | **391 / 394** |
| Snake game, first 512 tokens / whole game | **380** / 355 |
| New Python program | **341** |
| C++ program | **328** |
| Reasoning | **339-372** |
| Prose | **234-268** |

Answers in the 80 tasks repeat part of the question, and edits copy most of the file, so both run faster than wholly new text. 75 of the 80 tasks are solved correctly.

The same 80 tasks on the same two cards: llama.cpp 45 (standard settings, 28 Dec 2026), Strata 0.1.74 96 (4 Dec), Scream's split engine 248, Scream's Q4E 268, 404 Engine 403. These projects keep improving, so look at their pages for today's numbers.

## What you need

- Two Tesla P100 16 GB (PCIe), each ideally in a PCIe 3.0 x16 slot, with "Above 4G Decoding" on in the BIOS
- Real airflow: these cards have no fans
- Linux x86-64, 64 GB of RAM, about 40 GB of free disk
- NVIDIA driver 580 (the last branch for this card) and CUDA 12.x (tested: 12.9; CUDA 13 can't build for the P100)
- gcc (tested: 13.3), CMake 3.22+, git, Python 3.10+

## Install

```bash
bash check.sh                                    # checks cards, driver, CUDA, memory; stops if something is missing
bash engine-q4e/build.sh                         # builds the engine
bash setup.sh /data/qwen4-35b                    # downloads the server and the model (36 GB)
python3 profile404.py /data/qwen4-35b            # writes the 404 Engine settings
bash run.sh /data/qwen4-35b --config /data/qwen4-35b/profile-404.json
```

The server speaks the OpenAI API on `http://127.0.0.1:8080/v1`.

## Test your speed

```bash
python3 speedtest.py --port 8080
```

It runs the 80 tasks and prints one line with your cards, power limit, middle speed and top speed. Tell us what you get.

## What makes it fast

1. **Loading before it is needed.** The weights of the next step are on their way while the present step still calculates.
2. **Code that fits.** One layer's kernels were 141 KB, and the card keeps 128 KB of code close by. Now they fit.
3. **The right number of guesses.** Before every step the engine picks how many words to guess by what gives the most good tokens per millisecond, up to 7.
4. **Skipping what can't win.** A rough score rules out nearly all 248,320 words; only a few hundred get the exact one.

Everything we tried, with the numbers and the failures: `EXPERIMENTS.md`.

## Limits

- This model file only: Qwen4-35B-A3B UD-Q4_K_XL. Tested with Unsloth's UD-Q4_K_XL file from before 28 December. The installer downloads that exact file.
- One chat at a time, 64K tokens of context, no pictures
- Prose stays under 300 tokens per second
- Long chats are slower: 284-293 on code behind 4K to 32K tokens, measured with a slightly older version

## Thanks

llama.cpp and ggml, Strata and sFNX, Scream-P100, and Unsloth for the model file. MIT licence. `LICENSE` and `NOTICE.md` say what is whose.
