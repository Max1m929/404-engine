"""Local protocol regression tests. No CUDA, SSH, or model required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import performance as p
from peer_checks import check_domain


class Replay(unittest.TestCase):
    def simulate(self, cap, fault=None):
        jobs = list(p.jobs([1] * 48, [2] * 130, cap))
        chunks = [b"READY %d fixture\n" % cap]
        for i, (_, ids, n) in enumerate(jobs):
            tok = 2 if fault == "mismatch" and i == 2 else 1
            reply = (b"T %d\n" % tok) * n
            reply += b"DONE %d %d 40 4000 length 0 0 %d\n" % (n, len(ids), int(fault == "cache"))
            chunks.extend([reply[:3], reply[3:-3], reply[-3:]])
        proc = Mock(pid=111)
        proc.poll.return_value = None
        with patch.object(p.os, "read", side_effect=chunks), patch.object(p.select, "select", return_value=([1], [], [])), \
                patch.object(p, "mem_mib", return_value=16000), patch.object(p, "free_vram", return_value=1700), \
                patch.object(Path, "read_text", return_value="VmSwap:\t%d kB\n" % int(fault == "swap")):
            return p.measure(proc, "fixture", cap, jobs)

    def test_exact_series(self):
        for cap in (4096, 65536):
            rows = self.simulate(cap)["rows"]
            self.assertEqual([x["n"] for x in rows[::2]], list(p.SIZES) if cap == 65536 else [48])
            self.assertTrue(all(x["tps"] == 192 and not x["reused"] for x in rows))

    def test_reject(self):
        for fault in ("cache", "swap", "mismatch"):
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                self.simulate(4096, fault)

    def test_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            devices = [Path(tmp) / s for s in ("a", "b")]
            for dev in devices:
                dev.mkdir()
            check_domain("intel_iommu=off", devices)
            with self.assertRaises(ValueError):
                check_domain("quiet", devices)
            (devices[1] / "iommu_group").touch()
            with self.assertRaises(ValueError):
                check_domain("intel_iommu=off", devices)

    def test_no_fallback(self):
        with self.assertRaises(ValueError):
            p.exchange(b"q4e: exchange through page-locked host memory, example")


if __name__ == "__main__":
    unittest.main()