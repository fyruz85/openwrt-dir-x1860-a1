# DIR-X1860 A1 build handoff

The clean Ubuntu 24.04.5 WSL2 run built both images from project revision `5a3803f` with 11 jobs. See [REPORT.md](REPORT.md) for measured sizes, checksums and the test record. A checkout of this repository contains no generated firmware or signing keys.

## Start on another PC

Use Ubuntu 24.04 or an Ubuntu WSL2 terminal as a regular user. Build inside your Linux home directory on a case-sensitive filesystem with ample free space (allow 35 GiB or more). Only the source and scripts are in Git. The new PC must rebuild the compiler and packages. No GitHub Actions runner is required.

```bash
sudo apt update
sudo apt install -y build-essential clang flex bison g++ gawk gcc-multilib g++-multilib \
  gettext git libncurses-dev libssl-dev python3 python3-setuptools python3-pyelftools \
  rsync swig unzip zlib1g-dev file wget curl ca-certificates perl patch time \
  busybox bsdextrautils device-tree-compiler u-boot-tools squashfs-tools zstd \
  qemu-user bc libelf-dev python3-dev
cd ~
git clone --single-branch -b fix/dir-x1860-a1 https://github.com/fyruz85/openwrt-dir-x1860-a1.git
cd openwrt-dir-x1860-a1
bash port/build.sh
```

The default parallelism is the smallest of 12 jobs, the Linux CPU count and one job per 1.25 GiB of available Linux memory, with a minimum of one job. Override with JOBS if needed. A failed parallel make is retried once with `-j1 V=s` in the same log. Inspect the first failing command if the retry fails.

The script checks out OpenWrt v25.12.6 at 64900e756efa667774214f9c6b17c113222e01f7, applies a1.patch and runs the shell tests. It fetches the five pinned feed commits from the release's feeds.conf.default via GitHub. It installs feeds before copying diffconfig, checks the selections, compiles, then runs verify.py. The log is ~/a1-25126/build.log. The images are in ~/a1-25126/src/bin/targets/ramips/mt7621/. Use A1_WORK to choose another absolute Linux path without spaces if needed.

The host tests require Ubuntu BusyBox ash. The post-build checks also require qemu-mipsel from qemu-user. The verifier extracts SquashFS in temporary storage and compares installed scripts with the patched tree. It runs the image's ash and tar with host utilities and mocked flash commands. A successful run prints a local verified-* directory containing the images, SHA256SUMS, .config, diffconfig, feed pins, metadata and package manifest. Keep this directory private. A directory from an interrupted run is incomplete until both checksum lines say OK.

The negative tests deliberately reject malformed archives and invalid bank readings. Expect "tar: short read" and "Check the A1 partition map, fw_env.config and bank_id". Look for "A1 upgrade and MAC tests passed". On the first PC, Kconfig reported a WeeChat dependency cycle and missing Prosody dependencies. Neither app was selected. Check the exit status and requested selections before proceeding.

## Resume after a stopped make

Only use these commands if setup and defconfig completed on **this** PC. Keep the same source and configuration. Do not run two make commands in parallel in one tree.

```bash
set -eo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin
cd ~/a1-25126/src
make -j4 2>&1 | tee ../resume.log
cd ..
python3 ~/openwrt-dir-x1860-a1/port/verify.py
```

After changes to a1.patch, use a fresh source tree and A1_WORK directory. A previous checkout can still contain the old handler. For a compile error use make -j1 V=s in src to see the first failing command. For an interrupted setup use a new A1_WORK directory or repair the specific failed step.

## Repeat verification without rebuilding

When make has completed and only the verifier needs a fix, keep the entire Linux tree, including the original feeds, .config, host tools and output checksums. Use the same source patch, test script and diffconfig. From the directory containing src run the corrected verifier as the regular build user.

```bash
cd "${A1_WORK:-$HOME/a1-25126}"
python3 ~/openwrt-dir-x1860-a1/port/verify.py
```

The filesystem inspection extracts bin, etc, lib, sbin, usr and www. This avoids creating device nodes such as /dev/console. Do not run the verifier as root or suppress unsquashfs errors.

## Independent image check

Use Python 3.10 or later with the two locally built images and a SHA256SUMS file containing their two filenames and hashes, separated by two spaces. The following example assumes the verified output directory is the only matching directory under the build root.

```bash
cd ~/openwrt-dir-x1860-a1
python3 port/inspect_images.py "${A1_WORK:-$HOME/a1-25126}"/verified-*
```

The checker reads the embedded LZMA/newc archive to prove that the RAM image contains an initramfs. It checks the FIT contents, DTB identity, sysupgrade CRC, metadata and the SquashFS superblock. For a byte comparison of 31 selected files, provide the path to a 7-Zip executable that supports SquashFS. From the project directory on Windows, for example, run

```powershell
python port/inspect_images.py .\DIR-X1860-A1-25.12.6 --seven-zip 'C:\Program Files\7-Zip\7z.exe'
```

This optional test reads files as streams without extracting device nodes. Use it only for local build outputs. Keep running the Linux verifier for the target BusyBox tests.

## Before merging

1. Confirm make succeeds and both the A1 initramfs and squashfs sysupgrade images are present. Inspect verify.py output for SHA-256, fwtool metadata, FIT hashes and load address, partition sizes, read-only flags and packages. Investigate any failure before using the images. The image checks are offline only.
2. Run port/test.sh under BusyBox ash from the patched source tree. Confirm verify.py also prints "Target BusyBox ash and tar passed under qemu-mipsel". This is a user-mode test with mocked devices.
3. Review [installation and backup precautions](INSTALL.md). On an A1, verify serial RAM boot, the NAND map, wired ports, MACs, Wi-Fi, LuCI and WireGuard. Back up before any persistent installation. Verify persistence and recovery separately. A passing compile cannot establish hardware safety.
4. Keep private partition dumps, build keys, build trees and generated firmware out of Git. Record test results and image hashes before merging. The branch has no stock web installer.
