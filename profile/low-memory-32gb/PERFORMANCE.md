# Optional 32 GiB performance experiment

This profile uses **Junk GPU Lab's unmodified [404 Engine](https://github.com/junkgpulab/404-engine/tree/373bc238f7bd149e5b40360995bccf234e03bc3b)**, derived from [Scream P100](https://github.com/Megla123/Scream-P100). It adds a reproducible test harness. The [standard host-only profile](README.md) remains the default.

[Measured results and first-run effects](PERFORMANCE_RESULTS.md)

## Two different binaries

| | Standard | Performance experiment |
|---|---|---|
| Source | Peer calls removed | Original CUDA source |
| PCIe peer access | Not used | Can be attempted **even for `--stage host`** |
| Source archive SHA-256 | `8b497395ce518c86723271c8715d96b685e6a90cf2db4b0af7ae4ce2182303e6` | `b382f3537800a8e5a8057fed718d886d5be19d3fcfe34a43835e2937e9a68d4a` |
| Reference executable SHA-256 | `e910abe639a76ece2e7e5310b7f288e6ea87bf5b5b37015377a6e65bd18c4627` | `d7951df8ef80db7aed7545025233ae24d19af17485487604e0b1c64bbd80d9a8` |

Use the standard profile on a normal IOMMU-enabled Linux host. The performance experiment targets the specific bare-metal Intel test configuration only. [NVIDIA's Linux IOMMU guidance](https://docs.nvidia.com/cuda/archive/12.9.1/cuda-c-programming-guide/index.html#iommu-on-linux) is relevant here. Disabling DMA isolation changes host security. These scripts do not configure boot options, power limits or cooling. They expect a dedicated test host already configured with `intel_iommu=off`, no IOMMU group on either selected PCI device, two idle 125 W PCIe P100s, working thermal supervision and verified bidirectional peer transfers. The checks are not a hardware qualification tool.

## Reproduce

Use the same model, Python `gguf` dependency, compiler and CUDA environment as in the [standard profile](README.md). Run from this directory. Use a new output directory. `--prepare-only` on the build command stops before compilation.

```sh
python3 -B test_performance.py -v
python3 -B build_performance.py /path/to/new-build
python3 -B performance.py /path/to/new-build /path/to/model-dir --gpus "$GPU0,$GPU1" --stage peer --context 4096
```

`GPU0` and `GPU1` are full GPU UUIDs. Use one process at a time. `--stage host` and `--stage peer` compare exchange on the same performance binary. Subsequent peer stages are cumulative: `joint`, `leap`, `flow` (`leapflow@1-5`), `mix5`, `solo`. The runner checks the actual transport message and rejects fallback. A switch by itself does not prove a specific kernel ran. `Q4E_FOLD=0` throughout; the published standard run uses different switches. Do not attribute the entire gap between profiles to peer transfer.

`--context 4096` tests 48 input tokens. `--context 65536` tests 48, 4096, 8192, 16384, 32768 and 64000 input tokens in order. The extra tokens are repetitive weather records. Each input is followed by 768 greedy story tokens twice, with a different short request between generations. Conversation cache is disabled. The runner requires zero reused prompt tokens and matching token hashes within a pair. Compare hashes across processes separately. First means first at that input length, not necessarily a cold OS cache. Decode speed excludes loading and prefill. Memory readings are sampled, not continuous.