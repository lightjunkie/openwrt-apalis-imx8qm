#!/bin/bash
set -euo pipefail

OPENWRT_DIR="${1:?Fehler: Aufruf: $0 <openwrt-verzeichnis>}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> Konfiguration laden"
cp "$REPO_DIR/configs/apalis-imx8qm.config" "$OPENWRT_DIR/.config"

echo "==> defconfig ausfuehren"
make -C "$OPENWRT_DIR" defconfig

echo "==> Bootloader kopieren"
mkdir -p "$OPENWRT_DIR/bin/targets/imx/cortexa53"
cp "$REPO_DIR/firmware/imx-boot-toradex_apalis_imx8qm" \
   "$OPENWRT_DIR/bin/targets/imx/cortexa53/imx-boot-toradex_apalis_imx8qm"

echo "==> Build-Vorbereitung abgeschlossen."
