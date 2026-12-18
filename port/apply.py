#!/usr/bin/env python3
"""Add D-Link DIR-X1860 A1 to an OpenWrt v25.12.x tree: apply.py <openwrt dir>"""
import os
import shutil
import sys

T = sys.argv[1]
H = os.path.dirname(os.path.abspath(__file__))


def edit(path, old, new):
    p = os.path.join(T, path)
    s = open(p).read()
    assert s.count(old) == 1, (path, old[:60])
    open(p, 'w').write(s.replace(old, new))


shutil.copy(os.path.join(H, 'mt7621_dlink_dir-x1860-a1.dts'),
            os.path.join(T, 'target/linux/ramips/dts/'))

MK = 'target/linux/ramips/image/mt7621.mk'
edit(MK, 'define Build/append-netis-n6-metadata\n', r'''DEVICE_VARS += ALPHA_SIGNATURE ALPHA_KEY_IV

# Stock Alpha Networks firmware checks this metadata: it must name the stock
# board and carry the image signature.
define Build/append-alpha-metadata
	( echo -ne '{ \
		"supported_devices": ["mt7621-rfb-ax-nand"], \
		"version": { \
			"dist": "$(call json_quote,$(VERSION_DIST))", \
			"version": "$(call json_quote,$(VERSION_NUMBER))", \
			"revision": "$(call json_quote,$(REVISION))", \
			"board": "$(call json_quote,$(BOARD))" \
		}, \
		"alpha": { \
			"fw_sign": "$(ALPHA_SIGNATURE)", \
			"version": "9.99", \
			"revision": "b99" \
		} }' \
	) > $@.metadata.tmp
	fwtool -I $@.metadata.tmp $@
	rm $@.metadata.tmp
endef

alpha-xor = $(shell X="$(1)"; Y="$(2)"; \
	for((i=0; i<$${#X}; i++)); do \
		printf -v x "%d" "'$${X:i:1}"; \
		printf -v y "%d" "'$${Y:i % $${#Y}:1}"; \
		printf "%02x" $$((x ^ y ^ (i + 1))); \
	done)

# Alpha Networks encimg: zero padding, 16-byte trailer (big-endian payload
# size + 12 zero bytes), AES-256-CBC with key and IV mangled by the signature.
define Build/alpha-encimg
	size=$$(stat -c%s $@); \
	head -c $$((16 - size % 16)) /dev/zero >> $@; \
	perl -e 'print pack("N", $$ARGV[0])' $$size >> $@; \
	head -c 12 /dev/zero >> $@
	$(STAGING_DIR_HOST)/bin/openssl aes-256-cbc -nosalt -nopad \
		-K $(call alpha-xor,$(word 1,$(ALPHA_KEY_IV)),$(ALPHA_SIGNATURE)) \
		-iv $(call alpha-xor,$(word 2,$(ALPHA_KEY_IV)),$(ALPHA_SIGNATURE)) \
		-in $@ -out $@.new
	mv $@.new $@
endef

define Build/append-netis-n6-metadata
''')
edit(MK, 'TARGET_DEVICES += dlink_dir-x1860-b1\n', r'''TARGET_DEVICES += dlink_dir-x1860-b1

define Device/dlink_dir-x1860-a1
  $(Device/nand)
  KERNEL_SIZE := 4096k
  IMAGE_SIZE := 44032k
  DEVICE_VENDOR := D-Link
  DEVICE_MODEL := DIR-X1860
  DEVICE_VARIANT := A1
  DEVICE_DTS_CONFIG := config@1
  DEVICE_PACKAGES := kmod-mt7915-firmware
  KERNEL_LOADADDR := 0x82000000
  KERNEL := kernel-bin | relocate-kernel $(loadaddr-y) | lzma | \
	fit lzma $$(KDIR)/image-$$(firstword $$(DEVICE_DTS)).dtb | \
	append-squashfs4-fakeroot
  ALPHA_SIGNATURE := wrgax10_dlink_dirx1860
  ALPHA_KEY_IV := 9I92bgRMPu+0fgFzo/ZwCyuBTNrtpeQ7 tTc4XS3LiRBq+Muv
  ARTIFACTS := initramfs-factory.bin
  ARTIFACT/initramfs-factory.bin := append-image-stage initramfs-kernel.bin | \
	append-alpha-metadata | alpha-encimg
endef
TARGET_DEVICES += dlink_dir-x1860-a1
''')

NET = 'target/linux/ramips/mt7621/base-files/etc/board.d/02_network'
edit(NET,
     '\tdlink,covr-x1860-a1)\n\t\tucidef_set_interfaces_lan_wan "ethernet" "internet"\n\t\t;;\n',
     '\tdlink,covr-x1860-a1)\n\t\tucidef_set_interfaces_lan_wan "ethernet" "internet"\n\t\t;;\n'
     '\tdlink,dir-x1860-a1)\n\t\tucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"\n\t\t;;\n')
edit(NET,
     '\tdlink,covr-x1860-a1)\n\t\tlabel_mac=$(mtd_get_mac_ascii config2 factory_mac)\n',
     '\tdlink,dir-x1860-a1)\n'
     '\t\tlan_mac=$(mtd_get_mac_ascii config lanmac)\n'
     '\t\twan_mac=$(mtd_get_mac_ascii config wanmac)\n'
     '\t\t[ -n "$wan_mac" ] || wan_mac=$(macaddr_add "$lan_mac" 1)\n'
     '\t\tlabel_mac=$lan_mac\n'
     '\t\t;;\n'
     '\tdlink,covr-x1860-a1)\n\t\tlabel_mac=$(mtd_get_mac_ascii config2 factory_mac)\n')

UP = 'target/linux/ramips/mt7621/base-files/lib/upgrade/platform.sh'
edit(UP, 'platform_do_upgrade() {\n\tlocal board=$(board_name)\n\n\tcase "$board" in\n',
     'platform_do_upgrade() {\n\tlocal board=$(board_name)\n\n\tcase "$board" in\n'
     '\tdlink,dir-x1860-a1)\n'
     '\t\t# OpenWrt lives in bank 0; U-Boot boots the bank named by bank_id.\n'
     '\t\t[ "$(fw_printenv -n bank_id 2>/dev/null)" = 0 ] || \\\n'
     '\t\t\tfw_setenv bank_id 0 || return 1\n'
     '\t\tnand_do_upgrade "$1"\n'
     '\t\t;;\n')

ENV = 'package/boot/uboot-tools/uboot-envtools/files/ramips'
edit(ENV, 'case "$board" in\n',
     'case "$board" in\n'
     'dlink,dir-x1860-a1)\n'
     '\tubootenv_add_uci_config "/dev/mtd1" "0x0" "0x20000" "0x20000"\n'
     '\t;;\n')
print('applied')
