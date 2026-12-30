"""Run with python3 port/test_verify.py. No hardware, images or release keys needed."""
import contextlib
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
import unittest

import verify


class OfflineChecks(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.image = Path(tmp.name) / "fixture.tar"

    def archive(self, size=16, board=verify.BOARD, root=b"hsqsfixture", duplicate=False):
        with tarfile.open(self.image, "w") as out:
            def add(name, payload):
                item = tarfile.TarInfo(f"sysupgrade-{verify.BOARD}/{name}")
                item.size = len(payload)
                out.addfile(item, io.BytesIO(payload))
            add("CONTROL", f"BOARD={board}\n".encode())
            add("kernel", b"\xd0\x0d\xfe\xed".ljust(size, b"\0"))
            add("root", root)
            if duplicate:
                add("root", root)
        with self.image.open("ab") as out:
            out.write(b"simulated trailer")

    def test_kernel_limit(self):
        self.archive(4194304)
        self.assertEqual(len(verify.check_tar(self.image)[0]), 4194304)
        self.archive(4194305)
        self.assertRaises(AssertionError, verify.check_tar, self.image)

    def test_bad_members(self):
        for options in (dict(board="dlink_dir-x1860-b1"), dict(root=b"UBI#"),
                        dict(root=b""), dict(duplicate=True)):
            with self.subTest(options=options):
                self.archive(**options)
                self.assertRaises(AssertionError, verify.check_tar, self.image)

    def test_dsa(self):
        info = dict(metadata_version="1.1", compat_version="1.1",
                    supported_devices=["legacy compatibility warning"],
                    new_supported_devices=[verify.DEVICE],
                    version=dict(board=verify.BOARD, target="ramips/mt7621", version="25.12.6"))
        verify.check_metadata(info)
        for bad in (dict(new_supported_devices=["dlink,dir-x1860-b1"],
                         supported_devices=[verify.DEVICE]),
                    dict(compat_version="1.0"),
                    dict(version=dict(info["version"], target="ramips/mt7620")),
                    dict(version=dict(info["version"], version="25.12.5"))):
            self.assertRaises(AssertionError, verify.check_metadata, {**info, **bad})

    def test_sha256(self):
        self.image.write_bytes(b"fixture")
        sha = hashlib.sha256(b"fixture").hexdigest()
        line = f"{sha} *./fixture.tar\n"
        self.assertEqual(sha, verify.check_sha(self.image, line))
        for sums in ("", line + line, line.replace("./", "../")):
            self.assertRaises(AssertionError, verify.check_sha, self.image, sums)
        self.image.write_bytes(b"modified")
        self.assertRaises(AssertionError, verify.check_sha, self.image, line)


if __name__ == "__main__":
    unittest.main()
