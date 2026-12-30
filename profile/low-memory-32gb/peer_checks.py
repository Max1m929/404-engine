"""Check the two explicitly selected P100s before any peer-capable engine starts."""
import os
from pathlib import Path
import re
import subprocess
from build import require


def check_domain(cmdline, devices):
    require("intel_iommu=off" in cmdline.split(), "Expected an Intel test boot without IOMMU")
    require(len(devices) == 2 and len(set(devices)) == 2, "Two PCI functions required")
    for path in devices:
        require(path.is_dir() and not os.path.lexists(path / "iommu_group"),
                "Missing PCI device or active IOMMU group; use the standard build")


def preflight(gpus):
    query = ["nvidia-smi", "-i", gpus, "--query-gpu=uuid,pci.bus_id,name,power.limit,"
             "utilization.gpu,memory.free,temperature.gpu", "--format=csv,noheader,nounits"]
    output = subprocess.check_output(query, text=True, timeout=8)
    devices = {}
    for line in output.splitlines():
        uid, pci, name, limit, util, free, temp = map(str.strip, line.split(","))
        require(re.fullmatch(r"0000[0-9A-Fa-f]{4}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-7]", pci),
                "Malformed PCI address")
        require(name == "Tesla P100-PCIE-16GB" and float(limit) == 125 and int(util) == 0
                and int(free) >= 15000 and 0 < int(temp) < 60, "Expected idle 125 W PCIe P100s")
        devices[uid] = Path("/sys/bus/pci/devices") / pci[4:].lower()
    require(len(devices) == 2 and set(devices) == set(gpus.split(",")), "GPU UUID mismatch")
    check_domain(Path("/proc/cmdline").read_text(), list(devices.values()))


def exchange(stderr):
    markers = [line for line in stderr.splitlines() if b"exchange through" in line]
    require(len(markers) == 1 and markers[0].startswith(b"q4e: exchange through card to card (p2p),"),
            "Peer transport not confirmed")
    print(markers[0].decode("ascii"))