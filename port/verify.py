from pathlib import Path
import hashlib, json, subprocess as sp, tarfile, zlib, lzma
import os, shutil, tempfile

if not __debug__:
    raise SystemExit("Verification requires Python assertions enabled")

BOARD = "dlink_dir-x1860-a1"
DEVICE = "dlink,dir-x1860-a1"
KERNEL_LIMIT = 0x400000
UBI_SIZE = 0x2700000
# 128 KiB eraseblocks, 2 KiB pages, two header pages per block.
# Even this upper bound ignores bad blocks, internal volumes and overlay.
ROOT_LIMIT = (UBI_SIZE // 0x20000) * (0x20000 - 2 * 2048)


def check_metadata(info):
    # Device/nand inherits Device/dsa-migration. The legacy list is prose.
    assert info["metadata_version"] == "1.1"
    assert info["compat_version"] == "1.1"
    assert info["new_supported_devices"] == [DEVICE]
    version = info["version"]
    assert version["version"] == "25.12.6"
    assert version["target"] == "ramips/mt7621"
    assert version["board"] == BOARD


def check_sha(image, sums):
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    matches = []
    for line in sums.splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2 and fields[1].removeprefix("*").removeprefix("./") == image.name:
            matches.append(fields[0])
    assert matches == [digest], (image.name, matches)
    print(image.name, image.stat().st_size, digest)
    return digest


def check_tar(image):
    prefix = "sysupgrade-" + BOARD + "/"
    with tarfile.open(image, "r:") as archive:
        members = archive.getmembers()
        names = [prefix + part for part in ("kernel", "root", "CONTROL")]
        assert sorted(m.name for m in members if m.isfile()) == sorted(names)
        assert all(m.isfile() or (m.isdir() and m.name == prefix[:-1]) for m in members)
        kernel, root, control = (archive.getmember(name) for name in names)
        assert 0 < kernel.size <= KERNEL_LIMIT, kernel.size
        assert 0 < root.size < ROOT_LIMIT, root.size
        assert archive.extractfile(control).read() == f"BOARD={BOARD}\n".encode()
        k = archive.extractfile(kernel).read()
        r = archive.extractfile(root).read()
        assert k.startswith(b"\xd0\x0d\xfe\xed") and r.startswith(b"hsqs")
        print("NAND kernel", len(k), "bytes, spare", KERNEL_LIMIT - len(k))
        print("SquashFS", len(r), "bytes, actual UBI capacity depends on NAND")
        return k, r


def check_root(src, port):
    # Extract the trees under inspection as the build user. Recreating
    # /dev/console would require mknod and cause unsquashfs to exit 2.
    sp.run(["unsquashfs", "-no-progress", "-no-xattrs", "-d", "fs", "root",
            "bin", "etc", "lib", "sbin", "usr", "www"], check=True)
    fs = Path("fs").resolve()
    for pattern in (
        "bin/busybox", "usr/bin/wg", "lib/netifd/proto/wireguard.sh",
        "www/luci-static/resources/protocol/wireguard.js", "www/cgi-bin/luci",
        "usr/sbin/uhttpd", "usr/sbin/fw_printenv", "usr/sbin/fw_setenv",
        "sbin/sysupgrade", "sbin/mtd", "usr/sbin/ubiupdatevol",
        "lib/upgrade/nand.sh", "lib/upgrade/stage2", "lib/upgrade/fwtool.sh",
        "usr/sbin/ubiformat", "usr/sbin/ubirmvol", "usr/sbin/ubimkvol", "usr/sbin/ubiattach",
        "lib/modules/*/wireguard.ko*", "lib/modules/*/mt7915e.ko*",
        "lib/firmware/mediatek/mt7915_wa.bin", "lib/firmware/mediatek/mt7915_wm.bin",
        "lib/firmware/mediatek/mt7915_rom_patch.bin",
    ):
        assert any(p.resolve().is_relative_to(fs) and p.is_file() and p.stat().st_size
                   for p in fs.glob(pattern)), pattern
    bb = fs / "bin/busybox"
    header = bb.read_bytes()[:20]
    assert header[:6] == b"\x7fELF\x01\x01" and header[18:20] == b"\x08\x00"
    assert any(line.split()[:2] == ["list", "listen_https"] and ":443" in line
               for line in (fs / "etc/config/uhttpd").read_text().splitlines())
    base = src / "target/linux/ramips/mt7621/base-files"
    for path in ("lib/upgrade/platform.sh", "etc/board.d/02_network",
                 "etc/hotplug.d/ieee80211/10_fix_wifi_mac"):
        assert (fs / path).read_bytes() == (base / path).read_bytes(), path
    env = (fs / "etc/uci-defaults/30_uboot-envtools").read_text()
    a1_env = env.split(DEVICE + ")", 1)[1].split(";;", 1)[0]
    assert 'ubootenv_add_uci_config "/dev/mtd1" "0x0" "0x20000" "0x20000"' in a1_env
    print("SquashFS drivers, firmware, networking and upgrade files passed")
    # Only map the guest loader/libraries. Let ash execute host helper utilities.
    prefix = Path("qemu").resolve()
    prefix.mkdir()
    (prefix / "lib").symlink_to(fs / "lib", target_is_directory=True)
    sp.run(["qemu-mipsel", "-L", prefix, bb, "ash", port / "test.sh"], cwd=src,
           env={**os.environ, "A1_TARGET_ROOT": str(prefix), "A1_TARGET_BUSYBOX": str(bb)},
           check=True, timeout=300)
    print("Target BusyBox ash and tar passed under qemu-mipsel")


def get(file,node,key,typ="s"):
    return sp.check_output(["fdtget","-t",typ,str(file),node,key],text=True).strip()
def nodes(file,node):
    return sp.check_output(["fdtget","-l",str(file),node],text=True).split()
def data(file,node,key):
    return bytes(int(v,16) for v in get(file,node,key,"bx").split())


def verify(scratch):
    port = Path(__file__).resolve().parent
    work = Path.cwd()
    src = work / "src"
    out = src / "bin/targets/ramips/mt7621"
    if not out.is_dir():
        raise SystemExit("Run from the build directory containing src/ after make completes")
    os.chdir(scratch)
    ram, = out.glob("*-dlink_dir-x1860-a1-initramfs-kernel.bin")
    upgrade, = out.glob("*-dlink_dir-x1860-a1-squashfs-sysupgrade.bin")
    sums = (out / "sha256sums").read_text()
    digests = {image: check_sha(image, sums) for image in (ram, upgrade)}
    sp.run([src / "staging_dir/host/bin/fwtool", "-i", "metadata.json", upgrade], check=True)
    info = json.loads(Path("metadata.json").read_text())
    print(info)
    check_metadata(info)
    kernel, root = check_tar(upgrade)
    Path("kernel").write_bytes(kernel)
    Path("root").write_bytes(root)
    assert ram.stat().st_size > len(kernel), "Expected an embedded initramfs"
    for image in [ram,Path("kernel")]:
        with image.open("rb") as stream:
            assert stream.read(4) == b"\xd0\x0d\xfe\xed", image
            fit_length = int.from_bytes(stream.read(4), "big")
        assert 40 <= fit_length <= image.stat().st_size, (image, fit_length)
        config=get(image,"/configurations","default")
        assert config=="config@1",config
        for part in ["kernel","fdt"]:
            node="/images/"+get(image,"/configurations/"+config,part)
            hashes=nodes(image,node)
            assert len(hashes) == 2
            assert {get(image,node+"/"+h,"algo") for h in hashes} == {"crc32","sha1"}
            assert get(image,node,"type") == ("kernel" if part == "kernel" else "flat_dt")
            assert get(image,node,"arch") == "mips"
            dest="ram" if image==ram else "nand"
            path=Path(dest+"-"+part)
            sp.run(["dumpimage","-T","flat_dt","-p",str(nodes(image,"/images").index(node.split("/")[-1])),"-o",path,image],check=True,stdout=sp.DEVNULL)
            blob=path.read_bytes()
            for h in hashes:
                algo=get(image,node+"/"+h,"algo")
                check=zlib.crc32(blob).to_bytes(4,"big") if algo=="crc32" else hashlib.new(algo,blob).digest()
                assert check==data(image,node+"/"+h,"value")
            if part=="kernel":
                assert get(image,node,"os")=="linux"
                assert get(image,node,"entry","x")=="82000000"
                assert get(image,node,"load","x")=="82000000"
                assert get(image,node,"compression")=="lzma"
                print(dest,"decompressed kernel",len(lzma.decompress(blob,format=lzma.FORMAT_ALONE)))
            else:
                assert get(image,node,"compression")=="none"
            print(dest,node,"FIT hashes passed")
    assert Path("ram-fdt").read_bytes()==Path("nand-fdt").read_bytes()
    dt="ram-fdt"
    assert get(dt,"/","compatible").split()[0]=="dlink,dir-x1860-a1"
    def traverse(node):
        yield node
        for n in nodes(dt,node):
            yield from traverse(node.rstrip("/")+"/"+n)
    partitions,=[n for n in traverse("/") if n.endswith("/partitions") and "nand" in n]
    layout={"bootloader":(0,0x80000),"config":(0x80000,0x80000),"factory":(0x100000,0x80000),"kernel":(0x180000,0x400000),"ubi":(0x580000,0x2700000),"firmware2":(0x2c80000,0x2b00000),"devdata":(0x5780000,0x800000),"user_data":(0x5f80000,0x2000000)}
    for n in nodes(dt,partitions):
        node=partitions+"/"+n
        label=get(dt,node,"label")
        assert tuple(int(v,16) for v in get(dt,node,"reg","x").split())==layout.pop(label)
        props=sp.check_output(["fdtget","-p",dt,node],text=True).split()
        assert ("read-only" in props)==(label not in {"config","kernel","ubi"})
    assert not layout
    all_nodes = list(traverse("/"))
    switch, = [n for n in all_nodes if n.endswith("/switch@1f")]
    for i in range(4):
        port_node, = [n for n in all_nodes
                      if n.startswith(switch + "/") and n.endswith(f"/port@{i}")]
        assert get(dt, port_node, "label") == f"lan{4 - i}"
        assert get(dt, port_node, "status") == "okay"
    wan, = [n for n in all_nodes if n.endswith("/mac@1")]
    assert get(dt, wan, "label") == "wan" and get(dt, wan, "status") == "okay"
    phy, = [n for n in all_nodes if n.endswith("/ethernet-phy@4") and n.startswith(switch + "/")]
    assert get(dt, wan, "phy-handle", "x") == get(dt, phy, "phandle", "x")
    wifi, = [n for n in all_nodes if n.endswith("/pcie@1,0/wifi@0,0")]
    assert get(dt, wifi, "nvmem-cell-names").split() == ["eeprom", "precal"]
    cells = get(dt, wifi, "nvmem-cells", "x").split()
    factory = partitions + "/partition@100000/nvmem-layout/"
    assert cells == [get(dt, factory + name, "phandle", "x")
                     for name in ("eeprom@0", "precal@e10")]
    assert get(dt, factory + "eeprom@0", "reg", "x") == "0 e00"
    assert get(dt, factory + "precal@e10", "reg", "x") == "e10 19c10"
    print("LAN labels, WAN PHY and MT7915 factory cell references passed")
    print("NAND offsets, sizes and read-only flags passed")
    manifest,=out.glob("*.manifest")
    packages={line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
    needed=set("luci luci-ssl luci-proto-wireguard wireguard-tools kmod-wireguard kmod-mt7915-firmware kmod-mt7915e uboot-envtools qrencode busybox ubi-utils uhttpd".split())
    assert needed<=packages,needed-packages
    print("Package checks passed",len(packages))
    check_root(src, port)
    assert sp.check_output(["git", "rev-parse", "HEAD"], cwd=src, text=True).strip() == (
        "64900e756efa667774214f9c6b17c113222e01f7")
    feed_pins = (src / "feeds.conf.default").read_text()
    assert feed_pins == sp.check_output(["git", "show", "HEAD:feeds.conf.default"],
                                        cwd=src, text=True)
    feeds = set()
    for line in feed_pins.splitlines():
        kind, name, url = line.split()
        assert kind == "src-git"
        actual = sp.check_output(["git", "rev-parse", "HEAD"], cwd=src / "feeds" / name,
                                 text=True).strip()
        assert actual == url.rsplit("^", 1)[1], name
        feeds.add(name)
    assert feeds == {"packages", "luci", "routing", "telephony", "video"}
    config = (src / ".config").read_text().splitlines()
    for setting in (port / "diffconfig").read_text().splitlines():
        assert setting in config, setting
    bundle = Path(tempfile.mkdtemp(prefix="verified-", dir=work))
    for item in (ram, upgrade, manifest, src / ".config", src / "feeds.conf.default", port / "diffconfig", Path("metadata.json")):
        shutil.copyfile(item, bundle / item.name)
    (bundle / "SHA256SUMS").write_text("".join(
        f"{digest}  {image.name}\n" for image, digest in digests.items()))
    sp.run(["sha256sum", "-c", "SHA256SUMS"], cwd=bundle, check=True)
    print("Verified local outputs:", bundle)


if __name__ == "__main__":
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="a1-verify-") as scratch:
        try:
            verify(scratch)
        finally:
            os.chdir(previous)
