"""Reproduce the isolated Pascal host-exchange build from pinned Git blobs."""

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE_COMMIT = "373bc238f7bd149e5b40360995bccf234e03bc3b"
SOURCE_SHA256 = "8b497395ce518c86723271c8715d96b685e6a90cf2db4b0af7ae4ce2182303e6"
BINARY_SHA256 = "e910abe639a76ece2e7e5310b7f288e6ea87bf5b5b37015377a6e65bd18c4627"
DRAFT_SHA256 = "3e3fa1a67d8dbe0989ff682758eb9467ee827174ab3471086b6794b81e50620b"
CUDA = "/usr/local/cuda-12.9"
DRAFT_NAME = "swift-draft.bin"

PEER_API = rb"cuda(?:MemcpyPeer(?:Async)?|Device(?:CanAccessPeer|EnablePeerAccess|DisablePeerAccess))"
PEER_CALL = PEER_API + rb"\([^()\n;]*(?:\(size_t\)[^()\n;]*)?\)"
BUILD_ENV = {"CUDA_VISIBLE_DEVICES": "", "PATH": f"{CUDA}/bin:/usr/bin:/bin"}
BUILD_COMMAND = [
    "nice", "-n", "12", "nvcc", "-O3", "-std=c++17", "-arch=sm_60",
    "-DQ4E_ARCH=60", "-ccbin", "g++-13", "-diag-suppress", "177",
    "--cudart", "shared", "-o", "q4e", "q4e.cu", "gguf_min.cpp",
    "q4e_serve.cpp", "q4e_d2.cu", "q4e_leap.cu", "q4e_long.cu", "q4e_head.cu",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args],
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
    )


def source_archive():
    names = git("ls-tree", "-r", "--name-only", "-z", SOURCE_COMMIT, "--", "engine-q4e/src")
    files = {}
    for path in names.decode("ascii").split("\0")[:-1]:
        name = path.rsplit("/", 1)[-1]
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+", name) and name not in {".", ".."}
                and name not in files, f"Unexpected source name: {path}")
        data = git("show", f"{SOURCE_COMMIT}:{path}")
        if name == "q4e.cu":
            data = data.replace(b"pf::p2p_check();", b"/* disabled */").replace(
                b'p2p = !(xm && std::string(xm) == "host");', b"p2p = false;"
            )
            require(b"p2p = !" not in data, "Unexpected P2P selection")
        if name in {"q4e.cu", "q4e_pf_read.cuh"}:
            data = re.sub(PEER_CALL, b"cudaErrorNotSupported", data)
        require(not re.search(PEER_API + rb"\(", data), f"Peer API call remains in {name}")
        files[name] = data

    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        for name, data in files.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    archive_bytes = output.getvalue()
    require(hashlib.sha256(archive_bytes).hexdigest() == SOURCE_SHA256,
            "Source archive does not match the reference")
    return archive_bytes, files


def check_peer_symbols(binary):
    symbols = subprocess.check_output(["nm", "-D", str(binary)], env=BUILD_ENV)
    require(b"peer" not in symbols.lower(), "Dynamic peer symbols found in q4e")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for sources and build output")
    parser.add_argument("--prepare-only", action="store_true", help="stage verified bytes without CUDA")
    args = parser.parse_args()
    args.output = args.output.resolve()

    archive, files = source_archive()
    draft = git("show", f"{SOURCE_COMMIT}:engine/data/draft_vocab_sl.bin")
    require(hashlib.sha256(draft).hexdigest() == DRAFT_SHA256, "Draft vocabulary hash mismatch")
    args.output.mkdir(mode=0o700)
    (args.output / "src.tar").write_bytes(archive)
    for name, data in files.items():
        (args.output / name).write_bytes(data)
    (args.output / DRAFT_NAME).write_bytes(draft)
    print(f"Verified source archive SHA-256: {SOURCE_SHA256}", flush=True)

    if not args.prepare_only:
        log_path = args.output / "compile.log"
        with log_path.open("wb") as log:
            result = subprocess.run(BUILD_COMMAND, cwd=args.output, env=BUILD_ENV,
                                    stdout=log, stderr=subprocess.STDOUT)
        require(result.returncode == 0, f"nvcc failed; see {log_path}")
        binary = args.output / "q4e"
        check_peer_symbols(binary)
        actual = sha256(binary)
        print(f"Binary SHA-256: {actual}")
        require(actual == BINARY_SHA256, "Binary does not match the reference build")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
