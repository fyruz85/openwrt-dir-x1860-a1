"""Independent check of locally built A1 images. Never boot guest code."""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import re
import struct
import subprocess
import tarfile
import tempfile
import zlib

if not __debug__:
    raise SystemExit("Assertions must be enabled")


def fdt(buf):
    magic, size, pos, strings, _, version, _, _, nstrings, nstruct = struct.unpack_from(">10I", buf)
    assert magic == 0xd00dfeed and version >= 17 and size <= len(buf)
    end = pos + nstruct
    assert end <= size and strings + nstrings <= size
    nodes, stack = {}, []
    while pos < end:
        tag, = struct.unpack_from(">I", buf, pos)
        pos += 4
        if tag == 1:
            zero = buf.index(b"\0", pos, end)
            stack.append(buf[pos:zero].decode("ascii"))
            pos = (zero + 4) & ~3
            name = "/".join(stack) or "/"
            assert name not in nodes
            nodes[name] = {}
        elif tag == 2:
            stack.pop()
        elif tag == 3:
            length, key = struct.unpack_from(">II", buf, pos)
            pos += 8
            assert key < nstrings and pos + length <= end
            stop = buf.index(b"\0", strings + key, strings + nstrings)
            prop = buf[strings + key:stop].decode("ascii")
            node = nodes["/".join(stack) or "/"]
            assert prop not in node
            node[prop] = buf[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif tag == 9:
            assert not stack
            return nodes
        elif tag != 4:
            raise ValueError("Invalid FDT tag")
    raise ValueError("Unterminated FDT")


def fit(buf):
    nodes = fdt(buf)
    assert nodes["/configurations"]["default"] == b"config@1\0"
    cfg = nodes["/configurations/config@1"]
    data = {}
    for kind in ("kernel", "fdt"):
        path = "/images/" + cfg[kind].rstrip(b"\0").decode("ascii")
        img = nodes[path]
        blob = data[kind] = img["data"]
        hashes = {v["algo"]: v["value"] for p, v in nodes.items() if p.startswith(path + "/hash")}
        assert hashes == {b"crc32\0": struct.pack(">I", zlib.crc32(blob)),
                          b"sha1\0": hashlib.sha1(blob).digest()}
        assert img["arch"] == b"mips\0"
        if kind == "kernel":
            assert img["entry"] == img["load"] == bytes.fromhex("82000000")
            assert img["compression"] == b"lzma\0"
    return lzma.decompress(data["kernel"], format=lzma.FORMAT_ALONE), data["fdt"]


def cpio(buf):
    pos, files = 0, {}
    while pos + 110 <= len(buf):
        assert buf[pos:pos + 6] in (b"070701", b"070702")
        size = int(buf[pos + 54:pos + 62], 16)
        length = int(buf[pos + 94:pos + 102], 16)
        pos += 110
        assert length > 0 and buf[pos + length - 1] == 0
        name = buf[pos:pos + length - 1].decode("utf8", "surrogateescape")
        if name == "TRAILER!!!":
            return files
        pos = (pos + length + 3) & ~3
        assert pos + size <= len(buf)
        files[name.removeprefix("./").lstrip("/")] = buf[pos:pos + size]
        pos = (pos + size + 3) & ~3
    raise ValueError("Incomplete newc archive")


def initramfs(kernel):
    # The kernel build embeds the LZMA-alone stream at a linker-defined offset.
    for match in re.finditer(rb"[\x5d\x6d\x6e\x5e\x5a]\x00\x00.[\x00-\x04]", kernel, re.S):
        offset = match.start()
        dictionary = int.from_bytes(kernel[offset+1:offset+5], "little")
        if not 4096 <= dictionary <= 67108864 or dictionary & (dictionary - 1):
            continue
        try:
            dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=96 << 20)
            head = dec.decompress(kernel[offset:offset + 4096], max_length=110)
            if not head.startswith((b"070701", b"070702")):
                continue
            archive = head + dec.decompress(kernel[offset + 4096:], max_length=128 << 20)
            if dec.eof:
                files = cpio(archive)
                if "bin/busybox" in files:
                    return files
        except (lzma.LZMAError, EOFError, ValueError, IndexError, AssertionError):
            continue
    raise ValueError("Embedded LZMA/newc archive not located")


def compare_root(root, files, seven_zip, version):
    """Read selected members as byte streams. Never recreate special nodes."""
    paths = """bin/busybox etc/board.d/02_network etc/hotplug.d/ieee80211/10_fix_wifi_mac
        etc/uci-defaults/30_uboot-envtools lib/upgrade/platform.sh lib/upgrade/nand.sh
        lib/upgrade/stage2 lib/upgrade/do_stage2 lib/upgrade/fwtool.sh lib/upgrade/common.sh
        sbin/sysupgrade usr/bin/wg lib/netifd/proto/wireguard.sh www/cgi-bin/luci
        www/luci-static/resources/protocol/wireguard.js etc/config/uhttpd usr/sbin/uhttpd
        usr/sbin/fw_printenv usr/sbin/ubiupdatevol sbin/mtd usr/sbin/ubiformat
        usr/sbin/ubirmvol usr/sbin/ubimkvol usr/sbin/ubiattach
        lib/firmware/mediatek/mt7915_wa.bin lib/firmware/mediatek/mt7915_wm.bin
        lib/firmware/mediatek/mt7915_rom_patch.bin""".split()
    paths += [f"lib/modules/{version}/{ko}.ko"
              for ko in ("wireguard", "mt76", "mt76-connac-lib", "mt7915e")]
    with tempfile.TemporaryDirectory(prefix="a1-root-") as tmp:
        image = Path(tmp) / "root.squashfs"
        image.write_bytes(root)
        subprocess.run([seven_zip, "t", image], check=True, stdout=subprocess.DEVNULL)
        for path in paths:
            data = subprocess.check_output([seven_zip, "x", "-so", image, Path(path)])
            assert data and data == files[path], path
            if path.endswith(".ko") or path in ("bin/busybox", "usr/bin/wg", "usr/sbin/uhttpd", "sbin/mtd"):
                assert data[:6] == b"\x7fELF\x01\x01" and data[18:20] == b"\x08\x00", path
    print(len(paths), "matching files in SquashFS and initramfs")


def inspect(folder, seven_zip=None):
    ram, = folder.glob("*-dlink_dir-x1860-a1-initramfs-kernel.bin")
    sysup, = folder.glob("*-dlink_dir-x1860-a1-squashfs-sysupgrade.bin")
    hashes = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (ram, sysup)}
    assert sorted((folder/"SHA256SUMS").read_text().splitlines()) == sorted(
        digest + "  " + name for name, digest in hashes.items())
    raw = sysup.read_bytes()
    magic, crc, kind, size = struct.unpack(">4sIB3xI", raw[-16:])
    assert magic == b"FWx0" and kind == 1 and 24 < size < len(raw)
    assert crc == zlib.crc32(raw[:-16]) ^ 0xffffffff
    info = json.loads(raw[-size+8:-16])
    assert info["new_supported_devices"] == ["dlink,dir-x1860-a1"]
    assert info["version"]["version"] == "25.12.6"
    with tarfile.open(sysup, "r:") as t:
        k = t.extractfile("sysupgrade-dlink_dir-x1860-a1/kernel").read()
        root = t.extractfile("sysupgrade-dlink_dir-x1860-a1/root").read()
    assert 0 < len(k) <= 4194304 and root[:4] == b"hsqs"
    assert struct.unpack_from("<HH", root, 28) == (4, 0)
    used, = struct.unpack_from("<Q", root, 40)
    assert 96 <= used <= len(root) and not any(root[used:])
    print("Installed kernel", len(k), "headroom", 4194304 - len(k), "SquashFS used", used)
    rk, rd = fit(ram.read_bytes())
    nk, nd = fit(k)
    assert rd == nd and rk != nk
    dt = fdt(rd)
    assert dt["/"]["compatible"].split(b"\0")[0] == b"dlink,dir-x1860-a1"
    print("DTB SHA256", hashlib.sha256(rd).hexdigest())
    print("Decompressed RAM and NAND kernels", len(rk), len(nk))
    files = initramfs(rk)
    print("RAM filesystem entries", len(files))
    assert files["bin/busybox"].startswith(b"\x7fELF\x01\x01")
    for path in ("init", "sbin/sysupgrade", "lib/upgrade/platform.sh",
                 "usr/bin/wg", "lib/netifd/proto/wireguard.sh", "usr/sbin/uhttpd",
                 "www/luci-static/resources/protocol/wireguard.js",
                 "usr/sbin/fw_printenv", "usr/sbin/ubiupdatevol", "sbin/mtd"):
        assert path in files, path
    assert b"dlink_a1_flash()" in files["lib/upgrade/platform.sh"]
    for module in ("mt7915e", "wireguard"):
        assert any(p.startswith("lib/modules/") and "/" + module + ".ko" in p for p in files), module
    if seven_zip:
        versions = {p.split("/")[2] for p in files if p.startswith("lib/modules/") and p.endswith(".ko")}
        version, = versions
        assert re.fullmatch(r"[0-9.]+", version)
        compare_root(root, files, seven_zip, version)
    print("Independent FIT, embedded RAM filesystem and SquashFS header checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="A1 image pair and two-line SHA256SUMS")
    parser.add_argument("--seven-zip", help="7-Zip executable for cross-image file comparison")
    args = parser.parse_args()
    inspect(args.folder, args.seven_zip)
