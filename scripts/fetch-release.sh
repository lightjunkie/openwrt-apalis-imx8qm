#!/usr/bin/env bash
# Run from the port repository. Source trees and signature evidence live in the build directory.
set -euo pipefail
export LC_ALL=C
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
builddir=$(realpath -m "${1:?usage: fetch-release.sh BUILD_DIRECTORY}")
mkdir -p "$builddir/evidence"
cd "$builddir"
download() {
    curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 "$1" -o "$2"
}
download https://downloads.openwrt.org/.versions.json evidence/versions.json
version=$(python3 "$repo/select-release.py" < evidence/versions.json)
printf '%s\n' "$version" > evidence/version
git clone --single-branch --branch "v$version" --filter=blob:none https://github.com/openwrt/openwrt.git openwrt
# Verify the annotated release tag before executing any of its files.
export GNUPGHOME
GNUPGHOME=$(mktemp -d)
trap 'rm -rf -- "$GNUPGHOME"' EXIT
signer=CB3D3FB8071DF89C179B0B43F1B767859CB2EBC7
download "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$signer" "$GNUPGHOME/tag-signers.asc" ||
    download https://github.com/hauke.gpg "$GNUPGHOME/tag-signers.asc"
gpg --batch --import "$GNUPGHOME/tag-signers.asc"
git -C openwrt verify-tag --raw "v$version" 2> evidence/tag-signature.txt
awk -v key="$signer" '$1=="[GNUPG:]" && $2=="VALIDSIG" && ($3==key || $NF==key) {ok=1} END {exit !ok}' evidence/tag-signature.txt
core=$(git -C openwrt rev-parse HEAD)
if [[ "$version" == 25.12.6 && "$core" != 64900e756efa667774214f9c6b17c113222e01f7 ]]; then
    echo "Unexpected commit for the audited baseline" >&2
    exit 1
fi
printf '%s\n' "$core" > evidence/openwrt.commit

# The signed release tree contains the same pinned feed revisions as feeds.buildinfo.
git -C openwrt show HEAD:feeds.conf.default > evidence/feeds.buildinfo
(cd evidence && sha256sum feeds.buildinfo > feeds.sha256)
awk 'NF!=3 || $1!="src-git" || $2!~/^[a-z0-9_-]+$/ || $3!~/^https:\/\/[^ ]+\^[0-9a-f]{40}$/ || seen[$2]++ {exit 1} END {if (!seen["packages"] || !seen["luci"]) exit 1}' evidence/feeds.buildinfo
cp evidence/feeds.buildinfo openwrt/feeds.conf
