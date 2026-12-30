from pathlib import Path
import hashlib, json, subprocess as sp, tarfile, zlib, lzma
import os, tempfile

if not __debug__:
    raise SystemExit("Verification requires Python assertions enabled")
src = Path("src").resolve()
out = src / "bin/targets/ramips/mt7621"
if not out.is_dir():
    raise SystemExit("Run from the build directory containing src/ after make completes")
scratch = tempfile.TemporaryDirectory(prefix="a1-verify-")
os.chdir(scratch.name)
ram,=out.glob("*-dlink_dir-x1860-a1-initramfs-kernel.bin")
upgrade,=out.glob("*-dlink_dir-x1860-a1-squashfs-sysupgrade.bin")
for image in [ram,upgrade]:
    sha=hashlib.sha256(image.read_bytes()).hexdigest()
    assert any(line.split()[0]==sha and line.split()[1].lstrip("*./")==image.name for line in (out/"sha256sums").read_text().splitlines())
    print(image.name,image.stat().st_size,sha)
sp.run([src / "staging_dir/host/bin/fwtool","-i","metadata.json",upgrade],check=True)
info=json.loads(Path("metadata.json").read_text())
print(info)
assert "dlink,dir-x1860-a1" in info["supported_devices"]
assert info["version"]["version"]=="25.12.6"
with tarfile.open(upgrade,"r:") as t:
    for part in ("kernel","root","CONTROL"):
        f=t.extractfile("sysupgrade-dlink_dir-x1860-a1/"+part)
        Path(part).write_bytes(f.read())
        print(part,Path(part).stat().st_size)
assert Path("CONTROL").read_text().strip()=="BOARD=dlink_dir-x1860-a1"
assert 0<Path("kernel").stat().st_size<=4194304
assert 0<Path("root").stat().st_size<40894464
def get(file,node,key,typ="s"):
    return sp.check_output(["fdtget","-t",typ,str(file),node,key],text=True).strip()
def nodes(file,node):
    return sp.check_output(["fdtget","-l",str(file),node],text=True).split()
def data(file,node,key):
    return bytes(int(v,16) for v in get(file,node,key,"bx").split())
for image in [ram,Path("kernel")]:
    config=get(image,"/configurations","default")
    assert config=="config@1",config
    for part in ["kernel","fdt"]:
        node="/images/"+get(image,"/configurations/"+config,part)
        hashes=nodes(image,node)
        assert hashes
        dest="ram" if image==ram else "nand"
        path=Path(dest+"-"+part)
        sp.run(["dumpimage","-T","flat_dt","-p",str(nodes(image,"/images").index(node.split("/")[-1])),"-o",path,image],check=True,stdout=sp.DEVNULL)
        blob=path.read_bytes()
        for h in hashes:
            algo=get(image,node+"/"+h,"algo")
            check=zlib.crc32(blob).to_bytes(4,"big") if algo=="crc32" else hashlib.new(algo,blob).digest()
            assert check==data(image,node+"/"+h,"value")
        if part=="kernel":
            assert get(image,node,"arch")=="mips"
            assert get(image,node,"load","x")=="82000000"
            assert get(image,node,"compression")=="lzma"
            print(dest,"decompressed kernel",len(lzma.decompress(blob,format=lzma.FORMAT_ALONE)))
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
print("NAND offsets, sizes and read-only flags passed")
manifest,=out.glob("*.manifest")
packages={line.split()[0] for line in manifest.read_text().splitlines() if line.strip()}
needed=set("luci luci-ssl luci-proto-wireguard wireguard-tools kmod-wireguard kmod-mt7915-firmware kmod-mt7915e uboot-envtools qrencode".split())
assert needed<=packages,needed-packages
print("Package checks passed",len(packages))
