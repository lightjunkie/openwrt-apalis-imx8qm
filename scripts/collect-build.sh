#!/usr/bin/env bash
set -euo pipefail
shopt -s nullglob
repo=$(cd "$(dirname "$0")/.." && pwd)
build=$(realpath "${1:?usage: collect-build.sh BUILD_DIRECTORY}")
cd "$build"
version=$(cat evidence/version)
out=openwrt/bin/targets/imx/cortexa53
images=("$out"/*toradex_apalis_imx8qm*tezi.tar)
kernels=(openwrt/build_dir/target-*/linux-imx_cortexa53/linux-6.12.*/.config)
manifests=("$out"/*.manifest)
sboms=("$out"/*.bom.cdx.json)
if (( ${#images[@]} != 1 || ${#kernels[@]} != 1 || ${#manifests[@]} == 0 || ${#sboms[@]} == 0 )); then
    echo 'Missing or ambiguous MCCB image/kernel, package manifest or CycloneDX SBOM' >&2
    exit 1
fi
python3 "$repo/port/kernel-setup.py" --check-config "${kernels[0]}"
mode_args=()
if [[ ${MCCB_FACTORY_BOOTLOADER:-0} == 1 ]]; then
    mode_args+=(--factory-bootloader)
fi
python3 "$repo/scripts/verify-image.py" "${mode_args[@]}" "${images[0]}" "$version"
for sbom in "${sboms[@]}"; do
    jq -e '.bomFormat == "CycloneDX" and (.components | length > 0)' "$sbom" >/dev/null
done
dtb=imx8qm-apalis-v1.1-eval.dtb
tar -xOf "${images[0]}" boot.tar.xz | tar -xJOf - "$dtb" > "evidence/$dtb"
python3 "$repo/port/pcie/check-dtb.py" "evidence/$dtb" --require-pcie > evidence/pcie.json

mkdir -p candidate
git -C "$repo" rev-parse HEAD > candidate/port.commit
cp "${images[0]}" "${manifests[@]}" "${sboms[@]}" candidate/
cp evidence/{version,openwrt.commit,feeds.buildinfo,feeds.sha256,tag-signature.txt,pcie.json} candidate/
cp "${kernels[0]}" candidate/kernel.config
cp openwrt/.config candidate/openwrt.config
(
    cd candidate
    sha256sum -- * > SHA256SUMS
)
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    {
        echo "### MCCB laboratory candidate for OpenWrt $version"
        echo "PCIe device-tree check: $(jq -r '.mainline_pcie_dt_complete' evidence/pcie.json)"
        echo "Hardware boot, wireless, cellular, GNSS and recovery require a test on a physical MCCB."
    } >> "$GITHUB_STEP_SUMMARY"
fi
