# Optional 32 GB RAM profile for 404 Engine

This profile stages the exact source archive for the Pascal host-exchange build and runs the original single-request, 768-token lookup workload at temperature 0. It is an opt-in starting point for measuring a 32 GB host. The default 404 build, setup, and server profiles are unchanged.

## Prepare and build

From the repository root, using Python 3.10+ and local Git objects:

```sh
python3 -B profile/low-memory-32gb/build.py ./lowmem-sources --prepare-only
```

This works without CUDA, weights, or network access. The destination must be new. It receives the byte-verified `src.tar`, its flat source files, and `swift-draft.bin` (the existing MIT-licensed draft vocabulary from this repository).

To compile, use Linux x86-64 with CUDA 12.9 at `/usr/local/cuda-12.9`, `g++-13`, GNU `nice` and `nm`. Use a separate new output directory:

```sh
python3 -B profile/low-memory-32gb/build.py ./lowmem-build
```

The build hides all GPUs from the compiler. `build.py` records the full `nvcc` command, including `sm_60`, `Q4E_ARCH=60`, and shared CUDA runtime linkage. It checks dynamic symbols with `nm -D` and requires the historical binary SHA-256. A mismatch fails explicitly and leaves `q4e` and `compile.log` available for inspection; the source archive check is independent of host toolchain differences. The reference build script recorded the CUDA path and compiler major version, but did not record exact toolchain patch levels.

## Run the lookup workload

Use Linux with two Tesla P100 16 GB cards and a compatible driver (see the [main requirements](../../README.md#what-you-need)), `nvidia-smi`, and an already installed Python `gguf` package exposing `GGUFReader`. The historical runner did not record the package version. Supply the two already provisioned model shards in the same directory under the exact filenames below; the runner checks both file sizes and streams their SHA-256 hashes before launch. The profile neither downloads nor bundles weights.

```sh
python3 -B profile/low-memory-32gb/lookup.py ./lowmem-build "$MODEL_DIR" \
  --gpus "$FIRST_GPU_UUID,$SECOND_GPU_UUID"
```

Use an idle machine with both cards reserved for the run, in the intended CUDA order. The runner checks the binary and draft vocabulary and starts the pinned engine directly over stdin/stdout. It uses the GGUF's token table and the original greedy prompt encoding with no separate tokenizer download. It sends `GEN 768 temperature=0` after `READY`, uses MTP `nextn`, `--spec 7` and `--lookup 7`, and requires 768 returned tokens. `lookup.py` is the complete reference for the kernel toggles and child environment; inherited `Q4E_*` settings do not leak into the run.

The local runner uses a 240-second engine run window and checks for at least 5000 MiB of available host RAM, at least 400 MiB free on each card, and no engine process swap. These are run guards. The original host's service, power and remote-client checks are site-specific; arrange for exclusive access before running locally.

### Input pins

| Input | Pin |
| --- | --- |
| 404 source commit | `373bc238f7bd149e5b40360995bccf234e03bc3b` |
| Prepared `src.tar` SHA-256 | `8b497395ce518c86723271c8715d96b685e6a90cf2db4b0af7ae4ce2182303e6` |
| Reference `q4e` executable SHA-256 | `e910abe639a76ece2e7e5310b7f288e6ea87bf5b5b37015377a6e65bd18c4627` |
| Draft vocabulary (`engine/data/draft_vocab_sl.bin`) SHA-256 | `3e3fa1a67d8dbe0989ff682758eb9467ee827174ab3471086b6794b81e50620b` |
| `unsloth/Qwen4-35B-A3B-GGUF` revision, `UD-Q4_K_XL` | `400b9113d44de8dfb8541a690aebbeaf8f597d3b` |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf` (24,719,106,144 bytes) | `df7f699db92f4950ec820c89925eb40d912ea6a4c3f0388610b37ffe8a9421e6` |
| `Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf` (11,520,258,240 bytes) | `419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4` |

## RAM settings

- `Q4E_TABLES_RAM=0` reads the PLE table through the GGUF mapping rather than making an extra RAM copy. Mapped pages still use physical memory while resident and can be evicted. `Q4E_TABLES_PIN=0` leaves the RAM-copy pin setting off.
- `Q4E_PARK_MIB=0` disables the page-locked host parking pool for conversations. `--conversation-cache-mib 0` is retained from the workload; that argument alone leaves the parking budget unchanged.
- `Q4E_PF=0` retains the workload's prefill setting. `--max-context 4096` also limits the K/V positions allocated on the cards.

## Short workload and context capacity

[Separate near-full context measurements](CONTEXT.md) cover 4,096 through 65,536 positions on a 32 GB host.

4096 is the configured maximum for this profile, in tokens. The pinned server checks `prompt_tokens + requested_new_tokens + 8 <= 4096`, including chat/template tokens in the prompt. With `GEN 768` the prompt may contain at most 3320 tokens. The fixed lookup workload exercises a short prompt; it does not measure a context-boundary request or substantiate larger contexts or a general 32 GB hardware requirement.

## Host-only exchange on the reference system

Here “host-only” refers to **inter-GPU exchange** through page-locked host buffers; the model still runs on two GPUs. The reference host used `Q4E_XCHG=host` and a special build that disabled the P2P probe, forced host exchange selection, and removed CUDA peer calls from the staged sources. These changes apply only to the materialized build files and reproduce that host's setup independently of the RAM settings. Systems with working P2P can use the normal upstream build outside this reference profile.

This profile is MIT-licensed under the repository [LICENSE](../../LICENSE). See [NOTICE](../../NOTICE.md) and the [draft vocabulary attribution](../../third_party/sfnx/NOTICE.md).
