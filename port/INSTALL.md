# DIR-X1860 A1 build and installation notes

**Experimental.** A failed upgrade can leave bank 0 unbootable. The other bank was blank on one tested unit. Do not proceed without a working serial console, off-device backups and a recovery plan. Stock web installation and restoration remain unverified.

## Build and test on Linux

For the automated build and checks see the [handoff guide](HANDOFF.md). For a manual build start in this repository with Git, Python, BusyBox, hexdump and the [OpenWrt build prerequisites](https://openwrt.org/docs/guide-developer/toolchain/install-buildsystem) installed. Use a fresh tree.

```sh
set -e
port="$PWD/port"
git clone --depth 1 --branch v25.12.6 https://github.com/openwrt/openwrt.git ../openwrt-a1
cd ../openwrt-a1
test "$(git rev-parse HEAD)" = 64900e756efa667774214f9c6b17c113222e01f7
git apply --check "$port/a1.patch"
git apply "$port/a1.patch"
busybox ash "$port/test.sh"
./scripts/feeds update -a
./scripts/feeds install -a
cp "$port/diffconfig" .config
make defconfig
make -j"$(nproc)"
```

Use the matching A1 initramfs-kernel.bin and squashfs-sysupgrade.bin under bin/targets/ramips/mt7621. Verify them against the build's sha256sums. Archive the build configuration and feed revisions with the checksums. The release pins its feed commits in feeds.conf.default.

## Boot without installing

Use only an A1. The [tester in PR #3](https://github.com/fyruz85/openwrt-dir-x1860-a1/pull/3) reported J1 at 115200 8N1, marked RX, gap, VDD, GND, TX from the square pad. Verify logic levels before connecting a compatible UART adapter. Leave VDD disconnected. Connect ground and cross RX/TX.

Interrupt U-Boot. Use a wired TFTP server matching the bootloader network settings. Serve the new initramfs-kernel.bin as a1-ram.bin. Run the second command only after a successful transfer.

```
tftpboot 0x84000000 a1-ram.bin
bootm 0x84000000
```

Do not save environment changes. Check the serial log, board name, Ethernet ports, label MAC, wireless interfaces and NAND errors. Stop on any discrepancy. Use an isolated wired connection.

## Back up before writing

From the RAM system inspect /proc/mtd and run fw_printenv bank_id. Stop on warnings, unreadable data or anything except bank_id=0 or bank_id=1. Record the original bank. From a Linux PC, save all exposed partitions to a new private directory.

```sh
set -eu
umask 077
mkdir a1-before-install
cd a1-before-install
router=root@192.168.1.1
ssh "$router" cat /proc/mtd > layout.txt
ssh "$router" fw_printenv bank_id > bank.txt
while read -r id size erase name; do
    case "$id" in mtd[0-9]*:) ;; *) continue ;; esac
    dev=${id%:}
    ssh -n "$router" "cat /dev/$dev" > "$dev.bin"
    test "$(wc -c < "$dev.bin")" -eq "$((0x$size))"
done < layout.txt
sha256sum mtd*.bin > SHA256SUMS
sha256sum -c SHA256SUMS
```

Compare the file list with layout.txt. Keep a second verified copy offline. These logical MTD reads omit NAND spare bytes and any unmapped space. They are not a guaranteed bare-chip restore. Never publish the dumps.

## Persistent installation

Boot the patched RAM image first, even if running an older test build. The running system supplies the upgrade handler. Earlier binaries linked in PR #3 lack these checks. Copy only the matching A1 squashfs sysupgrade image to /tmp/a1.bin on the router, verify its SHA-256 there, then run on the router

```sh
sysupgrade -T /tmp/a1.bin && sysupgrade -n /tmp/a1.bin
```

This erases settings and replaces bank 0, potentially your only stock copy. Never force validation. Keep power stable. The handler checks the tar and bank, invalidates the previous kernel, writes the UBI root and kernel, then changes bank 1 to 0 only after reported success and a stable bank reading. It verifies the environment change. There is no full NAND readback or automatic rollback. If boot fails, return to UART/TFTP RAM boot and inspect logs before further writes.

After reboot check bank_id=0, Ethernet, both radios and settings persistence. Set a root password before connecting WAN. LAN and WAN use read-only Devdata with individual environment fallbacks. Missing WAN defaults to LAN + 1. Wi-Fi uses LAN + 2 and LAN + 4.

## Provenance

Based on [idiazraz's A1 port](https://github.com/fyruz85/openwrt-dir-x1860-a1/pull/3) and [Theo Crowley's hardware fixes](https://github.com/theocrowley24/openwrt/commit/ebf9846017ae592bdc5bd8ebb198708e765c9847). The tester reported RAM boot, persistent installation, Ethernet and Wi-Fi. LAN3 linked at 100 Mbps on that unit. The bank transition was simulated. This revision changes the write handling and omits the stock factory packaging.
