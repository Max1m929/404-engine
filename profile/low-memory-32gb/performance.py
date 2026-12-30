"""Reproduce the 32 GiB series on an already configured, isolated two-P100 test host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tempfile
import time

from build_performance import BINARY_SHA256, DRAFT_NAME, DRAFT_SHA256, check_peer_symbols, require, sha256
from lookup import RUN_ENV, command, encode_prompt, free_vram, mem_mib, verified_model
from peer_checks import exchange, preflight

EXTRAS = ("joint", "leap", "leapflow@1-5", "mix5", "solo")
STAGES = ("host", "peer", "joint", "leap", "flow", "mix5", "solo")
SIZES = (48, 4096, 8192, 16384, 32768, 64000)


def environment(stage):
    count = max(0, STAGES.index(stage) - 1)
    common = "rec,att1,gdns,moez,ehw,kdense,kple,i2f@2-8,routerw,ehtwo,khead,dhead,couple"
    return dict(RUN_ENV, Q4E_XCHG="host" if stage == "host" else "p2p", Q4E_FOLD="0",
                Q4E_ON=",".join((*EXTRAS[:count], common)), Q4E_OFF="qhead" if count else "qhead,joint")


def jobs(prompt, background, cap):
    require(len(prompt) == 48 and len(background) > 100 and background[0] != prompt[0], "Unexpected encoding")
    for size in SIZES if cap == 65536 else (48,):
        pad = size - 48
        seq = prompt[:3] + (background * ((pad + len(background) - 1) // len(background)))[:pad] + prompt[3:]
        require(len(seq) == size and size + 776 <= cap, "Context overflow")
        for rep in ("first", "warm"):
            if size != 48 or rep == "warm":
                yield "reset", background[:8], 1
            yield rep, seq, 768


def padding(words):
    vocab = {word: i for i, word in enumerate(words)}
    text = "".join(f"StationĠ{i}:ĠwindĠ{3*i%31},ĠpressureĠ{980+i%47}.Ċ" for i in range(512))
    ids = []
    while text:
        width = next((i for i in range(min(16, len(text)), 0, -1) if text[:i] in vocab), 0)
        require(width > 0, "Padding could not be encoded")
        ids.append(vocab[text[:width]])
        text = text[width:]
    return ids


def digest(tokens):
    return hashlib.sha256(",".join(map(str, tokens)).encode("ascii")).hexdigest()


def measure(proc, gpus, cap, requests):
    status = Path(f"/proc/{proc.pid}/status")
    deadline = time.monotonic() + 240 + cap / 25
    sample = 0
    peak = 0
    low = free = float("inf")
    pending = b""
    rows = []
    ready = False

    def lines():
        nonlocal pending, sample, peak, low, free
        while time.monotonic() < deadline:
            if time.monotonic() >= sample:
                require(proc.poll() is None, "Engine exited early")
                low = min(low, mem_mib(Path("/proc/meminfo"), "MemAvailable"))
                free = min(free, free_vram(gpus))
                require(low >= 5000 and free >= 400, "Insufficient RAM or VRAM")
                require(re.search(r"^VmSwap:\s+0 kB$", status.read_text(), re.M), "Swap or missing sample")
                peak = max(peak, mem_mib(status, "VmHWM"))
                sample = time.monotonic() + 0.5
            if not select.select([proc.stdout], [], [], 0.5)[0]:
                continue
            data = os.read(proc.stdout.fileno(), 65536)
            require(data, "Unexpected EOF")
            *complete, pending = (pending + data).split(b"\n")
            for line in complete:
                require(not line.startswith(b"ERR "), "Generation failed")
                yield line
        raise ValueError("Benchmark timeout")

    stream = lines()
    for line in stream:
        if line.startswith(b"READY "):
            require(int(line.split()[1]) == cap, "Wrong context")
            ready = True
            break
    require(ready, "Missing READY")
    for rep, ids, limit in requests:
        proc.stdin.write((f"GEN {limit} temperature=0 " + ",".join(map(str, ids)) + "\n").encode("ascii"))
        proc.stdin.flush()
        tokens = []
        for line in stream:
            if line.startswith(b"T "):
                tokens.append(int(line.split()[1]))
            if line.startswith(b"DONE "):
                _, n, prompt, pre, dec, finish, accepted, offered, reused = line.split()
                require(int(n) == len(tokens) == limit and int(prompt) == len(ids) and int(reused) == 0,
                        "Wrong prompt, token count or cache reuse")
                if rep != "reset":
                    require(finish == b"length" and float(dec) > 0 and float(pre) > 0, "Invalid completion")
                    rows.append(dict(n=len(ids), rep=rep, generated=len(tokens), prompt_sha=digest(ids),
                                     sha=digest(tokens), prefill_ms=float(pre), decode_ms=float(dec),
                                     tps=round(768000 / float(dec), 3), accepted=int(accepted),
                                     offered=int(offered), reused=0, finish="length"))
                break
    require(len(rows) == (12 if cap == 65536 else 2), "Incomplete benchmark")
    for a, b in zip(rows[::2], rows[1::2]):
        require(a["sha"] == b["sha"], "Token mismatch between repeats")
    return dict(rows=rows, min_available_mib=low, min_vram_mib=free, peak_rss_mib=peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("--gpus", required=True, help="Two GPU UUIDs in CUDA order, comma-separated")
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--context", type=int, choices=(4096, 65536), default=4096)
    args = parser.parse_args()
    require(sys.platform == "linux", "Linux required")
    require(re.fullmatch(r"GPU-[0-9a-fA-F-]{36},GPU-[0-9a-fA-F-]{36}", args.gpus), "Expected two UUIDs")
    directory = args.build_dir.resolve()
    binary = directory / "q4e"
    require(sha256(binary) == BINARY_SHA256, "Wrong performance binary")
    check_peer_symbols(binary)
    require(sha256(directory / DRAFT_NAME) == DRAFT_SHA256, "Wrong draft vocabulary")
    model = verified_model(args.model_dir.resolve())
    from gguf import GGUFReader
    field = GGUFReader(str(model)).fields["tokenizer.ggml.tokens"]
    words = [field.parts[index].tobytes().decode("utf-8") for index in field.data]
    requests = list(jobs(encode_prompt(words), padding(words), args.context))
    cmd = command(directory, model)
    cmd[cmd.index("--max-context") + 1] = str(args.context)
    env = environment(args.stage)
    preflight(args.gpus)  # The unmodified binary can probe peers even in its host exchange mode.
    with tempfile.TemporaryFile() as log:
        with subprocess.Popen(cmd, cwd=directory, env=dict(env, CUDA_VISIBLE_DEVICES=args.gpus),
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
                              start_new_session=True) as proc:
            try:
                result = measure(proc, args.gpus, args.context, requests)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
        log.seek(0)
        stderr = log.read()
    if args.stage == "host":
        markers = [line for line in stderr.splitlines() if b"exchange through" in line]
        require(len(markers) == 1 and markers[0].startswith(b"q4e: exchange through page-locked host memory,"),
                "Host exchange not confirmed")
    else:
        exchange(stderr)
    print(json.dumps(dict(stage=args.stage, context=args.context, **result), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))