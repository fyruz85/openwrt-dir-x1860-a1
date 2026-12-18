# OpenWrt 25.12.6 for D-Link DIR-X1860 A1

Unofficial build. Same OpenWrt 25.12.6 release as upstream, plus one
device patch (`0001-ramips-mt7621-add-support-for-D-Link-DIR-X1860-A1.patch`)
that adds the A1. It includes LuCI (HTTPS), WireGuard (`kmod-wireguard`,
`wireguard-tools`, `luci-proto-wireguard`) and the MT7915 Wi-Fi driver.

**Not yet booted on a real A1.** Everything below was checked offline (see
"What was checked"). The first person to flash it is the tester. Read
"If it goes wrong" before you start.

## Files

Images: https://github.com/idiazraz/openwrt-dir-x1860-a1/releases/tag/a1-25.12.6-test1

| File | Use |
|---|---|
| `...-dlink_dir-x1860-a1-initramfs-factory.bin` | Step 1: upload in the **stock D-Link web UI**. Encrypted like a D-Link update. Boots OpenWrt from RAM. |
| `...-dlink_dir-x1860-a1-initramfs-kernel.bin` | Same RAM system, not encrypted (for U-Boot over serial/TFTP). |
| `...-dlink_dir-x1860-a1-squashfs-sysupgrade.bin` | Step 2: flash from the RAM system. This is the permanent install. |
| `sha256sums` | Checksums. |

## How the A1 boots (why two steps)

The A1 has two firmware banks (`firmware` at 0x180000 and `firmware2` at
0x2c80000, 43 MiB each). U-Boot boots the bank named by `bank_id` in its
environment. The stock updater always writes the **other** bank and flips
`bank_id`, so you can't know in advance which bank OpenWrt lands in.

So step 1 is a RAM-only system that runs from either bank. Step 2
(`sysupgrade`) writes OpenWrt into bank 0 and sets `bank_id=0`. Installed
OpenWrt only ever uses bank 0; bank 1, the bootloader, the `factory`
(Wi-Fi calibration) and the D-Link data partitions are mapped read-only.

## Install

Before you start:
- Save your stock settings and note the stock firmware version.
- Download the stock firmware to have it ready, e.g.
  `DIRX1860A1_FW103B07.bin` from D-Link
  (files.dlink.com.au/products/DIR-X1860/REV_A/Firmware/).
- Use a wired PC on a LAN port. Wi-Fi is off after install.

1. **Stock web UI → Management → Upgrade**: upload
   `...initramfs-factory.bin`. Confirm, wait for the reboot (about 3 min).
2. Set the PC to DHCP. OpenWrt answers at **http://192.168.1.1** (user
   `root`, no password). This is the RAM system: nothing is permanent yet.
3. In LuCI: **System → Backup / Flash Firmware → Flash new firmware image**,
   pick `...squashfs-sysupgrade.bin`, **untick "Keep settings"**, flash.
   Or over SSH:
   ```
   scp -O openwrt-*-squashfs-sysupgrade.bin root@192.168.1.1:/tmp/
   ssh root@192.168.1.1 sysupgrade -n /tmp/openwrt-*-squashfs-sysupgrade.bin
   ```
4. Wait about 3 min. OpenWrt is back at 192.168.1.1, now installed. Set a
   root password, then set up Wi-Fi under Network → Wireless.

Later updates: `sysupgrade` with a newer `...squashfs-sysupgrade.bin`.

## If it goes wrong

- **Router comes back on stock after step 1**: nothing was changed that
  matters. Report it (the bank switch didn't happen).
- **No OpenWrt at 192.168.1.1 after step 1 or 3, and no stock UI at
  192.168.0.1**: use the D-Link recovery UI.
  1. PC to static 192.168.0.101 / 255.255.255.0.
  2. Hold reset, power on, release when the power LED blinks orange.
  3. Open http://192.168.0.1 ("D-Link Router Recovery Mode"), upload the
     stock `DIRX1860A1_FW103B07.bin`.
  4. If it refuses the encrypted file, upload the decrypted one:
     ```
     openssl aes-256-cbc -d -nosalt -nopad \
       -K 4f395d571f50651a3d13495200362d030c45785b605f15282a3511595d242a7b \
       -iv 022407512564041b043420134d1c1e0f \
       -in DIRX1860A1_FW103B07.bin -out stock.dec
     head -c $(( 0x$(tail -c 16 stock.dec | head -c 4 | xxd -p) )) stock.dec \
       > DIRX1860A1_FW103B07-decrypted.bin
     ```
     This cuts off the padding and size trailer. For FW103B07 the result
     is 15335690 bytes.
- A serial console (115200 8N1), if you can get to the UART pads, shows
  exactly where it stops. Please send that log if anything fails.

## Please report

Boot log (`dmesg`), `cat /proc/mtd`, `fw_printenv`, `ip link` (do the
MACs look right?), which physical port is lan1..lan4 and wan, and whether
both Wi-Fi bands come up (`iw dev`, `logread | grep mt7915`).

## What was checked (without hardware)

- The factory image, run through D-Link's **own** `encimg` and `fwtool`
  binaries from the stock A1 firmware (under QEMU), decrypts and passes
  the same checks the stock web UI runs (`fw_check.sh`: metadata
  checksum, `fw_sign` = `wrgax10_dlink_dirx1860`; sysupgrade:
  `supported_devices` = `mt7621-rfb-ax-nand`).
- The encryption code decrypts the real stock FW103B07 image byte for byte
  the same as D-Link's tool.
- Flash map, GPIOs and switch layout come from the stock A1 device tree
  (FW1.02–1.10, all identical) and Felix Fietkau's WIP A1 port
  (openwrt/openwrt#18934). Image layout (relocated kernel at 0x82000000,
  FIT + fake squashfs, UBI after 4 MiB) follows upstream's DIR-X1860 B1 and
  COVR-X1860 A1, which use the same Alpha Networks bootloader family.
- FIT configuration is named `config@1`, like stock.

## Known unknowns

- Not booted on an A1 yet.
- LAN port order (lan1..lan4) is from Felix's WIP, not checked on a board.
- Wi-Fi calibration uses `factory` 0x0 (EEPROM) and 0xe10 (precal), like
  the B1/COVR. The stock A1 driver uses the same offsets, but it's not
  proven on an A1 yet. If Wi-Fi fails, Ethernet still works.
- Wi-Fi MACs come from the EEPROM; LAN/WAN MACs from `lanmac`/`wanmac` in
  the U-Boot env.

## Build it yourself

```
git clone -b v25.12.6 https://github.com/openwrt/openwrt.git && cd openwrt
git apply ../0001-ramips-mt7621-add-support-for-D-Link-DIR-X1860-A1.patch
./scripts/feeds update -a && ./scripts/feeds install -a
cp ../diffconfig .config && make defconfig && make -j$(nproc)
```
