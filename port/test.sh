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
dd if=root of=root_padded bs=1024 conv=sync 2>/dev/null
sed '/^\. /d' "$lib/upgrade/nand.sh" "$lib/functions/system.sh" > helpers
sed -n '/^dlink_dir_x1860_a1_get_devdata_macs()/,/^board_config_update/{ /^board_config_update/d; p; }' "$base/etc/board.d/02_network" >>helpers
. ./helpers
. "$lib/upgrade/common.sh"
sed 's|/etc/fw_env\.config|./fw_env.config|g' "$base/lib/upgrade/platform.sh" >platform
grep -q 'dlink_a1_flash()' platform || exit 1
. ./platform
# With QEMU the shell and tar come from the image. Other utilities are host tools.
tar() {
	if [ -n "$A1_TARGET_BUSYBOX" ]; then
		qemu-mipsel -L "$A1_TARGET_ROOT" "$A1_TARGET_BUSYBOX" tar "$@" || return 1
	else
		busybox tar "$@" || return 1
	fi
	# Simulate a producer reporting an error after delivering its output.
	case "$fail:$3" in
	control:*/CONTROL) return 1 ;;
	root_pipe:*/root|kernel_pipe:*/kernel) [ ! -s events ] || return 1 ;;
	esac
	return 0
}
dd() {
	command dd "$@" || return 1
	[ "$fail:$1" != 'dd:if=/dev/zero' ]
}
board_name() { echo dlink,dir-x1860-a1; }
find_mtd_index() {
	case "$1" in
	config) echo 1 ;;
	kernel) echo 3 ;;
	ubi) [ "$fail" = map ] || echo 4 ;;
	esac
}
fw_printenv() {
	[ "$1" = bank_id ] || return 1
	if [ -s events ]; then
		case "$fail" in
		late_crc) echo 'bad CRC' >&2 ;;
		changed) echo bank_id=0; return 0 ;;
		late_read) return 1 ;;
		esac
	fi
	[ "$fail" != duplicate ] || echo bank_id=0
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
sync() { [ "$fail" != sync ] || [ ! -s events ]; }
mtd() {
	[ "$*" = 'write - kernel' ] || return 1
	cat >payload
	if [ -s events ]; then
		cmp kernel payload && event kernel
	else
		[ "$(wc -c <payload)" -eq 4096 ] && event invalidate
	fi
}
# Exercise the A1 wrappers even when the upstream helper swallows errors.
# Only dummy executables exist in the replacement PATH.
mkdir fakebin
for tool in ubiformat ubirmvol ubimkvol; do
	printf '#!/bin/sh\nexit 1\n' >"fakebin/$tool"
	chmod +x "fakebin/$tool"
done
nand_upgrade_prepare_ubi() {
	[ "$1" = 1024 ] && [ "$2" = squashfs ] && [ -z "$3" ] && [ "$4" = 0 ] || return 1
	event prepare || return 1
	case "$fail" in
	ubiformat)
		PATH="$PWD/fakebin"
		device=$(ubiformat || :; echo ubi0)
		[ -n "$device" ] || return 1
		;;
	ubirmvol|ubimkvol)
		PATH="$PWD/fakebin"
		"$fail" || :
		;;
	esac
	return 0
}
nand_find_ubi() { [ "$fail" = ubi ] || echo ubi0; }
nand_find_volume() { [ "$fail" = volume ] || echo ubi0_0; }
ubiupdatevol() {
	cat >root_payload
	[ "$*" = '/dev/ubi0_0 -s 1024 -' ] && cmp root_padded root_payload && event root
}
nand_do_upgrade_failed() { echo failed >>events; }
nand_do_upgrade_success() { echo success >>events; }

check() {
	echo '/dev/mtd1 0x0 0x20000 0x20000 ' >fw_env.config
	case "$2" in
	bad_env) echo '/dev/mtd2 0x0 0x20000 0x20000' >fw_env.config ;;
	extra_env) cat fw_env.config >extra; cat extra >>fw_env.config ;;
	esac
	echo "$1" >bank
	fail=$2
	: >events
	platform_do_upgrade "$4"
	case "$3" in
	*switch*) ;;
	*) [ "$(cat bank)" = "$1" ] || exit 1 ;;
	esac
	actual=$(tr '\n' ' ' <events)
	[ "$actual" = "$3 " ] || {
		echo "bank=$1 fault=$2 expected [$3] got [$actual]" >&2
		exit 1
	}
}
ok='invalidate prepare root kernel'
check 0 none "$ok success" image
check 1 none "$ok switch success" image
for id in 2 01 -1 '' '1 ' '0x1'; do
	check "$id" none failed image
done
check 1 duplicate failed image
check 1 map failed image
check 1 bad_env failed image
check 1 extra_env failed image
check 1 control failed image
check 1 dd 'invalidate failed' image
check 1 crc failed image
check 1 read failed image
check 1 wrong failed root
check 1 invalidate 'invalidate failed' image
for fault in prepare ubiformat ubirmvol ubimkvol; do
	check 1 "$fault" 'invalidate prepare failed' image
done
check 1 ubi 'invalidate prepare failed' image
check 1 volume 'invalidate prepare failed' image
check 1 root 'invalidate prepare root failed' image
check 1 kernel "$ok failed" image
check 1 root_pipe 'invalidate prepare root failed' image
check 1 kernel_pipe "$ok failed" image
for fault in changed late_crc late_read sync; do
	check 1 "$fault" "$ok failed" image
done
check 0 root 'invalidate prepare root failed' image
check 0 kernel "$ok failed" image
check 1 switch "$ok switch failed" image
check 1 verify "$ok switch failed" image
fail=crc
platform_check_image image && exit 1 || [ "$?" = 74 ]
fail=none
platform_check_image image
platform_check_image root && exit 1 || [ "$?" = 74 ]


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
# Execute the A1 hotplug logic with all sysfs destinations redirected.
sed -e '/^\. /d' -e 's|/sys${DEVPATH}|./mock${DEVPATH}|g' \
	"$base/etc/hotplug.d/ieee80211/10_fix_wifi_mac" >wifi
get_mac_label() { echo 02:aa:bb:cc:dd:fe; }
mkdir -p mock/phy0 mock/phy1
for phy in 0 1; do
	( set +e; ACTION=add; DEVPATH="/phy$phy"; . ./wifi; : )
done
[ "$(cat mock/phy0/macaddress)" = 02:aa:bb:cc:de:00 ]
[ "$(cat mock/phy1/macaddress)" = 02:aa:bb:cc:de:02 ]
echo 'A1 upgrade and MAC tests passed'
