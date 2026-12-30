"""Run the pinned 768-token lookup workload on a local Linux dual-P100 host."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from build import BINARY_SHA256, CUDA, DRAFT_NAME, DRAFT_SHA256, check_peer_symbols, require, sha256

MODEL_REVISION = "400b9113d44de8dfb8541a690aebbeaf8f597d3b"
SHARDS = (
    ("Qwen4-35B-A3B-UD-Q4_K_XL-00001-of-00002.gguf", 24719106144,
     "df7f699db92f4950ec820c89925eb40d912ea6a4c3f0388610b37ffe8a9421e6"),
    ("Qwen4-35B-A3B-UD-Q4_K_XL-00002-of-00002.gguf", 11520258240,
     "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4"),
)
RUN_ENV = {
    "PATH": "/usr/bin:/bin",
    "LD_LIBRARY_PATH": f"{CUDA}/lib64",
    "CUDA_CACHE_DISABLE": "1",
    "Q4E_XCHG": "host",
    "Q4E_OFF": "qhead,joint",
    "Q4E_ON": "rec,att1,gdns,leap,leapflow@1-5,mix5,moez,solo,ehw,kdense,kple,i2f@2-8,routerw,ehtwo,khead,dhead,couple",
    "Q4E_DRAFT_DYN": "0",
    "Q4E_PF": "0",
    "Q4E_PARK_MIB": "0",
    "Q4E_TABLES_RAM": "0",
    "Q4E_TABLES_PIN": "0",
    "Q4E_DRAFT_RATE": "1",
    "Q4E_COUPLE": "1",
}
MAX_CONTEXT = 4096
MAX_NEW = 768
TIMEOUT = 240
PROMPT = (
    "<|im_start|>user\u010aWrite\u0120an\u0120original\u01202000\u0120word"
    "\u0120short\u0120story\u0120about\u0120a\u0120lighthouse\u0120keeper"
    "\u0120on\u0120a\u0120remote\u0120island\u0120who\u0120finds\u0120a"
    "\u0120mysterious\u0120letter.\u0120Start\u0120directly\u0120with\u0120the"
    "\u0120story.<|im_end|>\u010a<|im_start|>assistant\u010a<think>\u010a\u010a"
    "</think>\u010a\u010a"
)


def encode_prompt(words):
    vocab = {word: index for index, word in enumerate(words)}
    require("<|im_start|>" in vocab and "<|im_end|>" in vocab, "Chat tokens missing")
    text = PROMPT
    ids = []
    while text:
        width = next((n for n in range(min(16, len(text)), 0, -1) if text[:n] in vocab), 0)
        require(width > 0, "Prompt cannot be encoded with the pinned tokenizer")
        ids.append(vocab[text[:width]])
        text = text[width:]
    require(len(ids) + MAX_NEW + 8 <= MAX_CONTEXT, "Request exceeds context budget")
    return ids


def command(directory, model):
    return [
        str(directory / "q4e"), "--serve", "--native", str(model), "--spec", "7",
        "--mtp", "nextn", "--draft-vocab", str(directory / DRAFT_NAME), "--lookup", "7",
        "--max-context", str(MAX_CONTEXT), "--conversation-cache-mib", "0",
    ]


def verified_model(directory):
    for name, size, digest in SHARDS:
        path = directory / name
        require(not path.is_symlink() and path.is_file(), f"Missing or symlinked shard: {name}")
        require(path.stat().st_size == size, f"Size mismatch: {name}")
        require(sha256(path) == digest, f"SHA-256 mismatch: {name}")
    return directory / SHARDS[0][0]


def mem_mib(path, field):
    match = re.search(rf"^{field}:\s+(\d+)\s+kB", path.read_text(), re.M)
    return int(match[1]) / 1024 if match else 0


def free_vram(gpus):
    output = subprocess.check_output([
        "nvidia-smi", "-i", gpus, "--query-gpu=memory.free",
        "--format=csv,noheader,nounits",
    ], env=RUN_ENV, timeout=5, text=True)
    values = [int(value) for value in output.splitlines()]
    require(len(values) == 2, "Expected two GPU memory readings")
    return min(values)


def lookup(process, ids, gpus):
    deadline = time.monotonic() + TIMEOUT
    status = Path(f"/proc/{process.pid}/status")
    sent = False
    tokens = []
    pending = b""
    peak = 0
    min_ram = min_vram = float("inf")
    next_sample = 0
    while time.monotonic() < deadline:
        if time.monotonic() >= next_sample and process.poll() is None:
            min_ram = min(min_ram, mem_mib(Path("/proc/meminfo"), "MemAvailable"))
            require(min_ram >= 5000, "Host memory below 5000 MiB available")
            min_vram = min(min_vram, free_vram(gpus))
            require(min_vram >= 400, "A GPU has less than 400 MiB free")
            if status.exists():
                peak = max(peak, mem_mib(status, "VmHWM"))
                require(mem_mib(status, "VmSwap") == 0, "Engine process is using swap")
            next_sample = time.monotonic() + 0.5
        if not select.select([process.stdout], [], [], 0.5)[0]:
            continue
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            raise ValueError("Engine closed stdout before completing the request")
        *lines, pending = (pending + chunk).split(b"\n")
        for line in lines:
            if line.startswith(b"ERR "):
                raise ValueError(line.decode("utf-8", errors="replace"))
            if line.startswith(b"READY ") and not sent:
                require(line.split()[1] == str(MAX_CONTEXT).encode(), "Unexpected READY context")
                request = f"GEN {MAX_NEW} temperature=0 " + ",".join(map(str, ids)) + "\n"
                process.stdin.write(request.encode("ascii"))
                process.stdin.flush()
                sent = True
            if line.startswith(b"T "):
                tokens.append(int(line.split()[1]))
            if line.startswith(b"DONE "):
                require(sent and len(tokens) == MAX_NEW, "Expected exactly 768 generated tokens")
                print(f"peak RSS MiB {peak:.0f}; min available MiB {min_ram:.0f}; "
                      f"min VRAM MiB {min_vram:.0f}")
                return tokens
    raise ValueError("No complete response within the 240-second run window")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_dir", type=Path)
    parser.add_argument("model_dir", type=Path)
    parser.add_argument("--gpus", required=True, help="two GPU UUIDs in CUDA order, comma-separated")
    args = parser.parse_args()
    require(sys.platform == "linux", "The lookup runner requires Linux")
    gpus = args.gpus.split(",")
    require(len(set(gpus)) == 2 and len(gpus) == 2 and all(
        re.fullmatch(r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", gpu)
        for gpu in gpus
    ), "Supply two distinct full GPU UUIDs")
    directory = args.build_dir.resolve()
    binary = directory / "q4e"
    require(sha256(binary) == BINARY_SHA256, "Binary SHA-256 mismatch")
    check_peer_symbols(binary)
    require(sha256(directory / DRAFT_NAME) == DRAFT_SHA256, "Draft vocabulary SHA-256 mismatch")
    model = verified_model(args.model_dir.resolve())

    from gguf import GGUFReader

    field = GGUFReader(str(model)).fields["tokenizer.ggml.tokens"]
    words = [field.parts[index].tobytes().decode("utf-8") for index in field.data]
    ids = encode_prompt(words)
    with subprocess.Popen(command(directory, model), cwd=directory,
                          env={**RUN_ENV, "CUDA_VISIBLE_DEVICES": args.gpus},
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          start_new_session=True) as process:
        try:
            tokens = lookup(process, ids, args.gpus)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
    token_bytes = ",".join(map(str, tokens)).encode("ascii")
    print(f"tokens {len(tokens)} sha256 {hashlib.sha256(token_bytes).hexdigest()}")
    print("answer", repr("".join(words[token] for token in tokens)[:200]))


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
