#!/bin/bash
set -euo pipefail

OPENWRT_DIR="${1:?Fehler: Aufruf: $0 <openwrt-verzeichnis>}"
PATCHES_DIR="$(cd "$(dirname "$0")/../patches" && pwd)"

echo "==> Patches aus: $PATCHES_DIR"

PATCH_COUNT=$(ls "$PATCHES_DIR"/*.patch 2>/dev/null | wc -l)
if [ "$PATCH_COUNT" -eq 0 ]; then
    echo "WARNUNG: Keine .patch Dateien gefunden!"
    exit 0
fi

echo "==> $PATCH_COUNT Patches gefunden"

for patch in "$PATCHES_DIR"/*.patch; do
    echo "  Anwenden: $(basename "$patch")"
    git -C "$OPENWRT_DIR" apply --whitespace=fix "$patch"
done

echo "==> Alle Patches erfolgreich angewendet."
