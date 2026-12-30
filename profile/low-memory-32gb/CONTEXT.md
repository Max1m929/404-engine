# Context capacity on a 32 GB workstation

This is a capacity stress test, **not** a retrieval or answer-quality benchmark. Each context size gets a fresh process on the same host, with the same model, host-only binary and flags as [lookup.py](lookup.py), except for the context and request length. The OS page cache is not flushed. The 768-token short-prompt result is a separate workload.

To construct the exact synthetic prompt from the token IDs returned by `encode_prompt`:

```python
n = context - 136  # reserve 128 output tokens and the engine's 8-token margin
filler = ids[4:30]
prompt = ids[:3] + (filler * ((n - len(ids)) // len(filler) + 1))[:n - len(ids)] + ids[3:]
assert len(prompt) == n
```

Set `--max-context` to the selected capacity. Send a single native `GEN 128 temperature=0` request with these comma-separated IDs. Check READY, prompt count, generated count and completion. The bundled short-prompt runner intentionally retains its original 4096/768 assertions.

Process high-water RSS includes reclaimable file-backed pages. Linux MemAvailable also counts reclaimable memory, so the two numbers must not be added. VmSwap refers only to the engine process at sample times. These measurements do not establish the minimum possible RAM or guarantee that other workloads will behave the same way.

## Measured capacity

Dual Tesla P100 PCIe 16 GB, 125 W per card, 32 GB installed RAM (31,771 MiB visible to Linux). One run per size, in ascending order. All five runs kept K/V on the cards, generated all 128 requested tokens and recorded zero process swap. The largest request used 65,528 positions plus the 8-token margin. This is the highest capacity tested, not a measured failure threshold.

|Capacity|Input|Min free GPU 0 / 1 (MiB)|Min MemAvailable (MiB)|Peak RSS (MiB)|Max anonymous (MiB)|Max file-backed (MiB)|Load (s)|Prefill (s)|Decode (tok/s)|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|4096|3960|2422 / 2422|29677|24590|744.1|23791.8|169.38|13.07|40.37|
|8192|8056|2376 / 2376|29645|24600|744.5|23779.3|64.79|25.94|45.55|
|16384|16248|2282 / 2282|29452|24636|745.2|23770.4|64.98|52.91|55.04|
|32768|32632|2094 / 2094|29469|24720|746.6|23765.4|71.74|108.53|64.69|
|65536|65400|1720 / 1720|29199|24902|749.4|23768.6|76.07|224.79|57.26|

The two GGUF shards total 36.24 GB (33.75 GiB). Their size is not a permanent GPU allocation or a private host RAM requirement. File mappings allow Linux to reclaim clean pages. From 4K to 64K the minimum free VRAM fell by 702 MiB per card. At 64K, reading the input took about 3 minutes 45 seconds after loading. Repetition affects speculative decoding; these rates are specific to this synthetic input.

## Story decode: reserved capacity versus actual input

Same model, binary and lookup settings. One process per capacity, 4,096 first. Each pair uses the original lighthouse story request with a 768-token output limit. Longer inputs insert synthetic weather station records after the three opening chat tokens, before the unchanged story request. Generate the padding with the same greedy vocabulary matching as the runner, using the following pre-encoded text, then repeat and truncate the token list to input length minus 48:

```python
text = ''.join('StationĠ%d:ĠwindĠ%d,ĠpressureĠ%d.Ċ' % (i, 3*i%31, 980+i%47) for i in range(512))
```

Within each process, separate successive measurements with a one-token generation from the first eight padding IDs, which start with a different token. All 14 measured requests reported zero reused prompt tokens and generated 768 tokens. Output token IDs matched exactly within each pair. All four 48-token runs matched the original short benchmark.

|Capacity|Input|First decode tok/s|Repeat decode tok/s|Repeat prefill s|Repeat decode s|
|---:|---:|---:|---:|---:|---:|
|4096|48|49.78|164.03|0.16|4.68|
|65536|48|166.82|169.26|0.16|4.54|
|65536|4096|70.44|152.84|13.05|5.03|
|65536|8192|75.32|150.3|26.77|5.11|
|65536|16384|80.87|145.95|54.68|5.26|
|65536|32768|86.38|142.66|111.59|5.38|
|65536|64000|85.72|135.01|223.20|5.69|

First means first at that input length, not necessarily a cold machine. No OS cache flush. Only one pair per length in ascending order. Draft counts varied despite equal outputs within pairs. Neither the reason for the repeat advantage nor the isolated cost of attention can be inferred from these measurements. Decode rates exclude input processing and loading. Minimum free VRAM was 1,720 MiB per card in the 65,536 session; no sampled process swap.
