# DIR-X1860 A1 build and verification report

**30 December 2026 • Development only • No firmware produced in this run**

The starting branch was `fix/dir-x1860-a1` at `8c989bcb195155cb493887387624dc49efc0753f`. The local Windows session had no working WSL distribution. WSL installation failed and the shell could not resolve GitHub, Ubuntu or OpenWrt download hosts. The GitHub connection supplied individual source files for an offline audit. The local directory is a partial source snapshot. No Linux build started. No router was contacted.

## Build inputs

The selected release is [OpenWrt v25.12.6](https://github.com/openwrt/openwrt/tree/64900e756efa667774214f9c6b17c113222e01f7). Its [feed file](https://github.com/openwrt/openwrt/blob/64900e756efa667774214f9c6b17c113222e01f7/feeds.conf.default) specifies these revisions.

| Feed | Commit |
| --- | --- |
| packages | `093d551675b1119a06ef224d419905e8d6b2af1a` |
| luci | `75a306df84a020c57a631ef5b4c02ace56d93387` |
| routing | `48c808034414a2112cf9d5261a20a320e8d0d170` |
| telephony | `2618106d5846a4a542fdf5809f0d3ed228ce439b` |
| video | `094bf58da6682f895255a35a84349a79dab4bf95` |

The host exposed 24 logical processors and 31.4 GiB usable RAM, with over 300 GiB free on each drive. The build wrapper caps automatic parallelism at 12 jobs and reduces it for smaller Linux CPU or memory allocations. The actual Linux filesystem and resources still need checking. Follow [HANDOFF.md](HANDOFF.md) in a fresh Ubuntu tree. The earlier PC's compiler and partially built kernel are outside this checkout.

## Results

| Gate | Result |
| --- | --- |
| Pinned source | Retrieved the eight requested project files and the upstream patch inputs. Local Git blob IDs matched the GitHub responses. The revised patch applied and reversed cleanly. |
| Configuration | Twelve requested settings in diffconfig and five feed specifications checked. No new defconfig, installed manifest or kernel config available. |
| Offline verifier | Four Python unittest groups passed using synthetic inputs. They cover metadata, SHA-256 matching, invalid archive members and the 4,194,304-byte kernel limit. The tests accepted the limit and rejected one additional byte. |
| Source layout | Eight contiguous, eraseblock-aligned DT source partitions checked. The profile specifies config@1, load 0x82000000, 4096 KiB kernel and MT7915 firmware. Compiled FIT and DTB checks remain pending. |
| Upgrade review | Checked the order of the error guards in the patched shell source. A separate local Python model exercised 16,384 combinations of 13 binary pre-switch faults across both starting banks. No modeled pre-switch error permitted a switch. Malformed reads, an intervening bank change, switch failure and failed confirmation were also modeled. This model does not execute the handler. |
| Host and MIPS shell tests | Pending. BusyBox is absent, Git Bash could not start and no target BusyBox exists. The revised port/test.sh still needs runs on Ubuntu and under QEMU. |
| Image verification | Blocked before image generation. Running port/verify.py stopped at the missing target directory as expected. No image sizes, hashes, SquashFS results or installed driver claims are available. |
| Hardware | No testing, flashing or recovery attempt in this session. |

## Changes and checks to run

- The [NAND profile](https://github.com/openwrt/openwrt/blob/64900e756efa667774214f9c6b17c113222e01f7/target/linux/ramips/image/mt7621.mk) inherits DSA compatibility 1.1. The [upstream checker](https://github.com/openwrt/openwrt/blob/64900e756efa667774214f9c6b17c113222e01f7/package/base-files/files/lib/upgrade/fwtool.sh) uses new_supported_devices for this version. The previous verifier read the legacy warning field. The revised checker requires the A1 profile, release and target.
- The A1 handler checks the environment mapping and MTD indices before writing. It checks the CONTROL extraction status, both sides of the invalidation pipeline and UBI preparation commands that [nand.sh](https://github.com/openwrt/openwrt/blob/64900e756efa667774214f9c6b17c113222e01f7/package/base-files/files/lib/upgrade/nand.sh) can otherwise ignore or retry. Its UBI size bound accounts for two page headers per eraseblock. The actual usable space is smaller.
- The expanded host suite checks failed producers and consumers, bad or changed bank readings, environment mapping, failed confirmation, the padded root payload and both radio MAC offsets. Run it again using the image's ash and tar under QEMU. The other utilities run on the host. All flash operations must remain mocked.
- After make, require the target SHA-256 entries, FIT hashes and load/entry values, matching DTBs, partition flags, DSA labels, WAN PHY, calibration references, package list and extracted files to pass. Record the actual kernel size and remaining space from the verifier log. Keep the local verified bundle and build log. Do not publish build keys or device data.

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
