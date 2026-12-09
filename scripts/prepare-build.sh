#!/usr/bin/env bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
tree=$(realpath "${1:?usage: prepare-build.sh OPENWRT_DIR}")
cd "$tree"
./scripts/feeds update -a
while read -r _ name source; do
    expected=${source##*^}
    actual=$(git -C "feeds/$name" rev-parse HEAD)
    [[ $actual == "$expected" ]] || { echo "Unexpected revision for feed $name: $actual" >&2; exit 1; }
done < feeds.conf
./scripts/feeds install -a

image=target/linux/imx/image
for file in apalis.mk bootscript-toradex_apalis_imx8qm tezi-image.json.in make-tezi.py; do
    install -m 644 "$repo/port/$file" "$image/$file"
done
include='include $(TOPDIR)/target/linux/imx/image/apalis.mk'
grep -Fxq "$include" "$image/cortexa53.mk" || printf '\n%s\n' "$include" >> "$image/cortexa53.mk"
marvell=package/firmware/linux-firmware/marvell.mk
if ! grep -Fq '# MCCB 8997 firmware' "$marvell"; then
    printf '\n# MCCB 8997 firmware\n' >> "$marvell"
    cat "$repo/port/firmware-8997.mk" >> "$marvell"
fi
python3 "$repo/port/kernel-setup.py" "$tree"
patchdir=target/linux/imx/patches-6.12
for patch in "$repo"/port/pcie/patches/*.patch; do
    dest="$patchdir/$(basename "$patch")"
    if [[ -e "$dest" ]] && ! cmp -s "$patch" "$dest"; then
        echo "Upstream patch collision: $dest" >&2
        exit 1
    fi
    install -Dm644 "$patch" "$dest"
done

# The files overlay applies to the single selected MCCB profile.
install -Dm755 "$repo/port/99-mccb-management" files/etc/uci-defaults/99-mccb-management
install -Dm755 "$repo/port/03-mccb-network" files/etc/board.d/03-mccb-network
if [[ ${MCCB_FACTORY_BOOTLOADER:-0} == 1 ]]; then
    loader=imx-boot-toradex_apalis_imx8qm
    (cd "$repo/firmware" && echo "cf57fa162bfeb2d137cb4ef3378a726f285cd7489d4bde7d3a1c873bad622f69  $loader" | sha256sum -c -)
    install -m644 "$repo/firmware/$loader" "$image/$loader"
fi

cp "$repo/configs/apalis-imx8qm.config" .config
make defconfig
# Kconfig can silently drop a nonexistent package or an unsatisfied dependency.
while IFS= read -r line; do
    if [[ $line == CONFIG_*=* ]] && ! grep -Fxq -- "$line" .config; then
        printf 'Required OpenWrt setting missing after defconfig: %s\n' "$line" >&2
        exit 1
    fi
done < "$repo/configs/apalis-imx8qm.config"
