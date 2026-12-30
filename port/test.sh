#!/bin/sh
# Run with busybox ash from a patched v25.12.6 tree. No hardware is accessed.
set -e
TOPDIR=$PWD
export TOPDIR
base=$PWD/target/linux/ramips/mt7621/base-files
lib=$PWD/package/base-files/files/lib
testdir=$(mktemp -d)
trap 'rm -rf "$testdir"' EXIT
cd "$testdir"
printf '\320\015\376\355kernel' > kernel
printf 'hsqsroot' > root
/bin/bash "$TOPDIR/scripts/sysupgrade-tar.sh" --board dlink_dir-x1860-a1 \
	--kernel kernel --rootfs root image
printf 'metadata' >>image
sed '/^\. /d' "$lib/upgrade/nand.sh" "$lib/functions/system.sh" > helpers
sed -n '/^dlink_dir_x1860_a1_get_devdata_macs()/,/^board_config_update/{ /^board_config_update/d; p; }' "$base/etc/board.d/02_network" >>helpers
. ./helpers
. "$lib/upgrade/common.sh"
. "$base/lib/upgrade/platform.sh"
tar() { busybox tar "$@"; }
board_name() { echo dlink,dir-x1860-a1; }
find_mtd_index() { [ "$1" != devdata ] && echo 3; }
fw_printenv() {
	[ "$fail" != crc ] || echo 'bad CRC' >&2
	[ "$fail" != read ] || return 1
	echo "bank_id=$(cat bank)"
}
event() { echo "$1" >>events; [ "$fail" != "$1" ]; }
fw_setenv() {
	[ "$*" = 'bank_id 0' ] && event switch || return 1
	[ "$fail" = verify ] || echo 0 >bank
}
default_do_upgrade() { echo unexpected >>events; exit 1; }
sync() { :; }
mtd() {
	[ "$*" = 'write - kernel' ] || return 1
	cat >payload
	if [ -s events ]; then
		cmp kernel payload && event kernel
	else
		event invalidate
	fi
}
nand_upgrade_prepare_ubi() { event prepare; }
nand_find_ubi() { echo ubi0; }
nand_find_volume() { [ "$fail" = volume ] || echo ubi0_0; }
ubiupdatevol() {
	cat >/dev/null
	[ "$1" = /dev/ubi0_0 ] && event root
}
nand_do_upgrade_failed() { echo failed >>events; }
nand_do_upgrade_success() { echo success >>events; }

check() {
	echo "$1" >bank
	fail=$2
	: >events
	platform_do_upgrade "$4"
	actual=$(tr '\n' ' ' <events)
	[ "$actual" = "$3 " ] || {
		echo "bank=$1 fault=$2 expected [$3] got [$actual]" >&2
		exit 1
	}
}
ok='invalidate prepare root kernel'
check 0 none "$ok success" image
check 1 none "$ok switch success" image
check 2 none failed image
check 1 crc failed image
check 1 read failed image
check 1 wrong failed root
check 1 invalidate 'invalidate failed' image
check 1 prepare 'invalidate prepare failed' image
check 1 volume 'invalidate prepare failed' image
check 1 root 'invalidate prepare root failed' image
check 1 kernel "$ok failed" image
check 1 switch "$ok switch failed" image
check 1 verify "$ok switch failed" image
fail=crc
platform_check_image image && exit 1 || [ "$?" = 74 ]
fail=none
platform_check_image image


mtd_get_mac_ascii() { [ "$2" != lanmac ] || echo 02:aa:bb:cc:dd:00; }
ucidef_set_interface_macaddr() { echo "$1 $2" >>macs; }
ucidef_set_label_macaddr() { echo "label $1" >>macs; }
ramips_setup_macs dlink,dir-x1860-a1 || exit 1
[ "$(cat macs)" = "lan 02:aa:bb:cc:dd:00
wan 02:aa:bb:cc:dd:01
label 02:aa:bb:cc:dd:00" ]
[ -z "$(dlink_check_mac ff:ff:ff:ff:ff:ff)" ]
[ -z "$(dlink_check_mac 00:00:00:00:00:00)" ]
# Keep a valid Devdata WAN when only LAN needs the environment fallback.
dlink_dir_x1860_a1_get_devdata_macs() { wan_mac=02:aa:bb:cc:dd:99; }
: >macs
ramips_setup_macs dlink,dir-x1860-a1 || exit 1
grep -qx 'wan 02:aa:bb:cc:dd:99' macs
grep -qx 'lan 02:aa:bb:cc:dd:00' macs
echo 'A1 upgrade and MAC tests passed'
