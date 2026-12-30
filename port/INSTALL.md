# DIR-X1860 A1 build and installation notes

**Experimental.** A failed upgrade can leave bank 0 unbootable. The other bank was blank on one tested unit. Do not proceed without a working serial console, off-device backups and a recovery plan. Stock web installation and restoration remain unverified.

## Build and test on Linux

Use the [Ubuntu / WSL2 instructions](HANDOFF.md) and a fresh Linux build directory. The [verification report](REPORT.md) records which gates are still open. Wait for both checksum results, the SquashFS checks and the QEMU test. Keep the matching images, SHA256SUMS, configuration and manifest together. Check the local bundle again with `sha256sum -c SHA256SUMS` before any transfer. For the exact local build from 5a3803f, compare both digests with the report as well. New builds can differ, including from locally generated keys. Never substitute images from PR #3.

## Boot without installing

Use only an A1. The [tester in PR #3](https://github.com/fyruz85/openwrt-dir-x1860-a1/pull/3) reported J1 at 115200 8N1, marked RX, gap, VDD, GND, TX from the square pad. Verify logic levels before connecting a compatible UART adapter. Leave VDD disconnected. Connect ground and cross RX/TX.

Interrupt U-Boot. Use a wired TFTP server matching the bootloader network settings. Serve the new initramfs-kernel.bin as a1-ram.bin. Run the second command only after a successful transfer.

```
tftpboot 0x84000000 a1-ram.bin
bootm 0x84000000
```

The TFTP transfer address 0x84000000 is distinct from the FIT kernel load and entry address 0x82000000. Do not save environment changes. Check the serial log, board name, Ethernet ports, label MAC, wireless interfaces and NAND errors. Use an isolated wired connection. Stop on any discrepancy. Confirm the board reports `dlink,dir-x1860-a1` in /tmp/sysinfo/board_name. Check all four LAN ports and WAN with the same known-good cable and gigabit peer. Record negotiated rates separately from throughput. Verify the MACs against stock, both bands, HTTPS access and a WireGuard handshake in a controlled network. Do not make a persistent installation while any check is unresolved.

## Back up before writing

From the RAM system inspect /proc/mtd and run fw_printenv bank_id. Stop on warnings, unreadable data or anything except bank_id=0 or bank_id=1. Record the original bank. From a Linux PC, save all exposed partitions to a new private directory.

```sh
set -eu
umask 077
mkdir a1-before-install
cd a1-before-install
router=root@192.168.1.1
ssh "$router" cat /proc/mtd > layout.txt
ssh "$router" fw_printenv bank_id > bank.txt 2>bank.err
test ! -s bank.err
test "$(wc -l <bank.txt)" -eq 1
grep -Exq 'bank_id=[01]' bank.txt
ssh "$router" cat /etc/fw_env.config > fw_env.config
test "$(grep -c '^mtd[0-9]*:' layout.txt)" -eq 8
while read -r id size erase name; do
    case "$id" in mtd[0-9]*:) ;; *) continue ;; esac
    dev=${id%:}
    ssh -n "$router" "cat /dev/$dev" > "$dev.bin"
    test "$(wc -c < "$dev.bin")" -eq "$((0x$size))"
done < layout.txt
sha256sum mtd*.bin > SHA256SUMS
sha256sum -c SHA256SUMS
```

Compare layout.txt with the [expected partition table](REPORT.md#expected-nand-map). Stop if mtd1, mtd3 and mtd4 are not config, kernel and ubi respectively. Check that fw_env.config has one entry for /dev/mtd1, offset 0x0, environment and erase sizes both 0x20000. Check the serial log for ECC errors. Compare the file list with layout.txt. Keep a second verified copy offline. These logical MTD reads omit NAND spare bytes and any unmapped space. They are not a guaranteed bare-chip restore. Never publish the dumps.

## Persistent installation

Boot the patched RAM image first, even if running an older test build. The running system supplies the upgrade handler. Earlier binaries linked in PR #3 lack these checks. Copy only the matching A1 squashfs sysupgrade image to /tmp/a1.bin on the router, verify its SHA-256 there, then run on the router

```sh
sysupgrade -n -T /tmp/a1.bin && sysupgrade -n /tmp/a1.bin
```

This erases settings and replaces bank 0, potentially your only stock copy. Never force validation. Keep power stable. The handler checks the tar and bank, invalidates the previous kernel, writes the UBI root and kernel, then changes bank 1 to 0 only after reported success and a stable bank reading. It verifies the environment change. There is no full NAND readback or automatic rollback. If boot fails, return to UART/TFTP RAM boot and inspect logs before further writes.

After reboot check bank_id=0, Ethernet, both radios and settings persistence. Set a root password before connecting WAN. LAN and WAN use read-only Devdata with individual environment fallbacks. Missing WAN defaults to LAN + 1. Wi-Fi uses LAN + 2 and LAN + 4.

## Recovery after a failed boot or upgrade

1. Keep the serial log. Record the last completed stage and any UBI, ECC, FIT or environment warning. The failure handler can reboot the router. A failed write may already have erased the previous kernel even if bank_id is unchanged.
2. Interrupt U-Boot and repeat the UART/TFTP RAM boot above with the previously verified RAM image. If the transfer fails, check the isolated link, server address and filename. Do not run bootm on a partial transfer.
3. From RAM, inspect /proc/mtd, dmesg, /etc/fw_env.config and `fw_printenv bank_id` again. Compare them with the saved originals. Treat a failed environment write or failed confirmation as an unknown bank state. Do not set bank_id manually or assume firmware2 boots.
4. Stop on any mismatch, CRC warning or unexplained NAND error. Diagnose the failed stage before another write. If UART cannot reach U-Boot, keep the original dumps and seek board-specific recovery help. Stock emergency web recovery and raw NAND restoration have not been verified. Never write logical dumps back as raw NAND images.

## Provenance

Based on [idiazraz's A1 port](https://github.com/fyruz85/openwrt-dir-x1860-a1/pull/3) and [Theo Crowley's hardware fixes](https://github.com/theocrowley24/openwrt/commit/ebf9846017ae592bdc5bd8ebb198708e765c9847). The tester reported RAM boot, persistent installation, Ethernet and Wi-Fi. LAN3 linked at 100 Mbps on that unit. The bank transition was simulated. This revision changes the write handling and omits the stock factory packaging.
