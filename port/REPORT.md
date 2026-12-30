# DIR-X1860 A1 build and verification report

**30 December 2026 • OpenWrt 25.12.6 • Experimental**

A clean local build produced both images on Ubuntu 24.04.5 LTS, WSL2 kernel 6.18.58.1. No physical router was accessed. Compilation and image storage were local. GitHub Actions and artifact storage were not used.

## Image results

Both SHA-256 digests matched the OpenWrt build's sha256sums. These values identify this run only.

| Output | Bytes | SHA-256 |
| --- | ---: | --- |
| openwrt-ramips-mt7621-dlink_dir-x1860-a1-initramfs-kernel.bin | 8,085,257 | `4829e95ec0af0cafa5d485540d2e51e859f47d3ea39b390d575166f3b0ec56ff` |
| openwrt-ramips-mt7621-dlink_dir-x1860-a1-squashfs-sysupgrade.bin | 8,284,719 | `abcd3dd9ba89096f66da11fc5d2fcad93597756a8a780e9296005fbb9854aace` |

The sysupgrade tar contains a **3,454,493-byte installed kernel**. It occupies 82.36% of the 4,194,304-byte partition, leaving **739,811 bytes** before NAND eraseblock rounding and bad blocks. At 128 KiB per block it spans 27 of 32 eraseblocks. The separate RAM image is loaded via TFTP. The SquashFS member is 4,825,088 bytes. Actual UBI capacity, ECC status and the bad-block map depend on the unit.

## Build inputs

Project [5a3803f](https://github.com/fyruz85/openwrt-dir-x1860-a1/commit/5a3803ffc9e1686a06df9244586b1b3856920183) on `fix/dir-x1860-a1` supplied the device patch, diffconfig and build scripts. The [handoff](HANDOFF.md) describes how to repeat the build. The Linux ext4 work directory had 955 GiB logical space available with about 328 GiB free on the backing drive. Linux saw 24 logical CPUs, 15 GiB RAM and 4 GiB swap. Automatic scheduling selected 11 jobs. The run from dependency setup through the first verification attempt took 15 min 20 s (06:18:44–06:34:04 UTC).

The selected release is [OpenWrt v25.12.6](https://github.com/openwrt/openwrt/tree/64900e756efa667774214f9c6b17c113222e01f7). Its [feed file](https://github.com/openwrt/openwrt/blob/64900e756efa667774214f9c6b17c113222e01f7/feeds.conf.default) specifies these revisions.

| Feed | Commit |
| --- | --- |
| packages | `093d551675b1119a06ef224d419905e8d6b2af1a` |
| luci | `75a306df84a020c57a631ef5b4c02ace56d93387` |
| routing | `48c808034414a2112cf9d5261a20a320e8d0d170` |
| telephony | `2618106d5846a4a542fdf5809f0d3ed228ce439b` |
| video | `094bf58da6682f895255a35a84349a79dab4bf95` |

All five fetched commit IDs matched. The build confirmed all twelve requested settings after defconfig. The feed scan reported missing Prosody dependencies and a WeeChat dependency cycle. Neither was selected. The build proceeded through host tools, MIPS toolchain, Linux, packages, image generation, package indexing and checksums.

## Verification record

| Check | Result |
| --- | --- |
| Verifier regressions | All four Python groups passed. Synthetic cases cover device identity, release, checksum mismatches, duplicate or invalid tar members and the exact 4 MiB limit. |
| Host BusyBox | The patched shell passed mocked upgrade and MAC tests, including malformed and changing bank values, bad CRC, wrong environment mapping, failed invalidation, UBI preparation failures, root and kernel failures, failed switch and failed confirmation. The test compares complete event sequences. No tested pre-switch failure reached the switch event. |
| Metadata | fwtool reported version 25.12.6, revision r33311-981c978eff, ramips/mt7621, board dlink_dir-x1860-a1, compatibility 1.1 and dlink,dir-x1860-a1 in new_supported_devices. CONTROL matched. |
| FIT | Both images used config@1, MIPS Linux, LZMA and load/entry 0x82000000. CRC32 and SHA-1 matched for each kernel and FDT. The decompressed RAM and NAND kernel payloads measured 16,099,972 and 11,528,836 bytes respectively. |
| DTB | Identical across both images. The A1 compatible string, all eight partition ranges and protection flags, switch labels, WAN PHY reference and MT7915 EEPROM and precalibration references passed. |
| Manifest | 164 packages. Required LuCI, HTTPS, WireGuard, LuCI WireGuard integration, QR generation, MT7915 firmware and driver, U-Boot environment tools, BusyBox, UBI utilities and uHTTPd entries were present. |
| SquashFS | Independent archive integrity check passed. SquashFS 4.0, XZ, 262,144-byte blocks, 4,824,388 bytes used and 700 bytes zero padding. The archive reader processed 1,116 files without creating device nodes. |
| Embedded initramfs | Extracted 1,246 entries from the LZMA-compressed newc archive inside the decompressed RAM kernel. Verified init, MIPS little-endian BusyBox, networking tools and the A1 upgrade handler. |
| File comparison | 31 selected files were byte-identical in RAM and SquashFS. The platform upgrade script, 02_network and Wi-Fi hotplug script matched the patched Linux source byte for byte. The fw_setenv symlink pointed to fw_printenv. The uHTTPd config listens on port 443. |
| Linux build | Kernel 6.12.112 with MT7621 NAND, UBI, UBIFS, JFFS2, SquashFS, MT7530 DSA, MediaTek Ethernet and gigabit PHY support built in. WireGuard is a module. Both images contain the mt7915e, mt76, mt76-connac-lib and wireguard modules, plus all three MT7915 firmware files. |
| Target execution | Pending. No successful Linux recheck log was available after the original extraction error. The independent image checks above do not run the compiled MIPS BusyBox. Require the QEMU run in [HANDOFF.md](HANDOFF.md) before considering a hardware trial. |

## Independent checks

The exported binaries, package manifest, profiles and three buildinfo files matched all seven original OpenWrt checksums. The profiles matched both image names, lengths and digests. The full .config contained all twelve requested settings. The source and five individual feed HEADs matched the pins above.

The independent reader validated both FITs and the sysupgrade trailer CRC, and checked that the two DTBs share SHA-256 `ad4f19efbf2d6cdc391799ad480650ab289f6f0d4d042c201525bcd3d66a10d1`. Six negative tests on temporary copies rejected a changed FIT magic value, a changed FIT kernel payload, a changed sysupgrade kernel, modified metadata, an invalid trailer CRC and a checksum mismatch. The first five cases used fresh outer digests so the internal checks were exercised.

See [HANDOFF.md](HANDOFF.md) for a repeatable independent test. A byte match between images confirms their contents. It cannot establish that networking, radio calibration, persistence or power-loss handling works on a physical A1.

## Findings and limitations

The first verifier attempted to recreate the character device /dev/console. Ubuntu correctly denied the operation for the regular build user and unsquashfs returned 2 after creating 902 files and 213 symlinks. The [corrected verifier](https://github.com/fyruz85/openwrt-dir-x1860-a1/commit/4494694347a60a7b89457a40e2fdc14a23c194f8) requests the six directory trees under inspection and still treats any extraction failure as fatal. The correction affects host verification only.

U-Boot tools warned that the `@` in the FIT configuration name prevents signing. The port preserves the bootloader-facing config@1 convention. Image hashes verify content integrity. They do not establish secure boot or authenticate the author.

## Expected NAND map

Offsets and sizes in bytes from the A1 DTS. The map ends at 0x7f80000. Logical dumps of these partitions do not cover the entire 128 MiB chip.

| MTD | Label | Offset | Size | DTS access |
| --- | --- | --- | --- | --- |
| 0 | bootloader | 0x0000000 | 0x0080000 | Read-only |
| 1 | config | 0x0080000 | 0x0080000 | Writable for U-Boot environment |
| 2 | factory | 0x0100000 | 0x0080000 | Read-only |
| 3 | kernel | 0x0180000 | 0x0400000 | Writable |
| 4 | ubi | 0x0580000 | 0x2700000 | Writable |
| 5 | firmware2 | 0x2c80000 | 0x2b00000 | Read-only |
| 6 | devdata | 0x5780000 | 0x0800000 | Read-only |
| 7 | user_data | 0x5f80000 | 0x2000000 | Read-only |

## Remaining hardware risks

[PR #3](https://github.com/fyruz85/openwrt-dir-x1860-a1/pull/3) describes a related build on one unit. The contributor reported UART/TFTP boot, NAND installation, working radios, and gigabit on WAN and LAN1, LAN2 and LAN4. LAN3 negotiated 100 Mbps. Recheck each port with the same peer and cable. Verify label, LAN, WAN and both Wi-Fi addresses against stock, calibration, LuCI HTTPS, WireGuard, buttons, settings persistence and recovery separately.

Bank 1 was blank on that unit. The 1-to-0 transition was simulated only. A reported error should stop the handler before the switch, but kernel invalidation can already leave bank 0 unbootable. A false success from a device, power loss, bad blocks or a partially written environment can defeat software checks. There is no atomic rollback or full NAND readback. See [INSTALL.md](INSTALL.md) for backup requirements and recovery limits. Keep the branch experimental.
