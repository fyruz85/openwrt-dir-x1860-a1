#!/usr/bin/env bash
# Run from anywhere on Linux. Never overwrite a pre-existing source tree.
set -eo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin
port=$(cd "$(dirname "$0")" && pwd)
work=${A1_WORK:-"$HOME/a1-25126"}
jobs=${JOBS:-4}
[[ $jobs =~ ^[1-9][0-9]*$ && $work = /* && $work != *[[:space:]]* ]] || {
    echo "Use a positive JOBS and an absolute A1_WORK path without spaces." >&2
    exit 2
}
mkdir -p "$work"
cd "$work"
if [[ -e src ]]; then
    echo "src already exists. See port/HANDOFF.md for resume instructions." >&2
    exit 2
fi
exec > >(tee build.log) 2>&1
git clone --depth 1 --branch v25.12.6 https://github.com/openwrt/openwrt.git src
cd src
test "$(git rev-parse HEAD)" = 64900e756efa667774214f9c6b17c113222e01f7
git apply --check "$port/a1.patch"
git apply "$port/a1.patch"
busybox ash "$port/test.sh"

# Use GitHub mirrors at the exact commits specified by the release.
while read -r kind feed url; do
    [[ $kind == src-git ]] || continue
    case "$feed" in
        packages|luci|routing|telephony|video) ;;
        *) echo "Unexpected feed $feed" >&2; exit 1 ;;
    esac
    rev=${url##*^}
    [[ $rev =~ ^[a-f0-9]{40}$ ]]
    git init -q "feeds/$feed"
    git -C "feeds/$feed" remote add origin "https://github.com/openwrt/$feed.git"
    git -C "feeds/$feed" fetch --depth 1 origin "$rev"
    git -C "feeds/$feed" checkout -q --detach FETCH_HEAD
    test "$(git -C "feeds/$feed" rev-parse HEAD)" = "$rev"
done < feeds.conf.default
./scripts/feeds update -i
./scripts/feeds install -a
cp "$port/diffconfig" .config
make defconfig
while IFS= read -r setting; do
    grep -Fxq "$setting" .config || { echo "Missing $setting" >&2; exit 1; }
done < "$port/diffconfig"
echo "All requested settings present"
make -j"$jobs"
cd ..
python3 "$port/verify.py"
