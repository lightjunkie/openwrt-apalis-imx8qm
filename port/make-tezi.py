#!/usr/bin/env python3
"""Build a manual Toradex Easy Installer image for MCCB module 0037."""

import argparse
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path


MIB = 1024 * 1024
DTB = "imx8qm-apalis-v1.1-eval.dtb"
BOOTLOADER_SHA256 = "cf57fa162bfeb2d137cb4ef3378a726f285cd7489d4bde7d3a1c873bad622f69"


def write_tar(output, files, epoch, compressed=False):
    mode = "w:xz" if compressed else "w"
    with tarfile.open(output, mode, format=tarfile.USTAR_FORMAT) as archive:
        for name, path in files:
            member = tarfile.TarInfo(name)
            member.size = path.stat().st_size
            member.mode = 0o644
            member.mtime = epoch
            with path.open("rb") as stream:
                archive.addfile(member, stream)


def require_room(used, capacity_mib, name):
    # The installer creates a fresh filesystem. Allow room for allocation units,
    # metadata, and the ext4 reserved blocks in the minimum partition size.
    if used <= 0 or used > capacity_mib * MIB * 0.9:
        raise ValueError(f"{name}: {used} payload bytes do not fit safely in {capacity_mib} MiB")


def build(args):
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._+-]*", args.version):
        raise ValueError("invalid OpenWrt version")
    if args.factory_bootloader:
        if args.bootloader is None:
            raise ValueError("factory installation requires a supplier bootloader")
        supplier_bootloader = args.bootloader.read_bytes()
        if hashlib.sha256(supplier_bootloader).hexdigest() != BOOTLOADER_SHA256:
            raise ValueError("bootloader differs from the MCCB supplier binary")
    with args.kernel.open("rb") as kernel:
        header = kernel.read(64)
    if args.kernel.stat().st_size < MIB or header[56:60] != b"ARM\x64":
        raise ValueError("booti requires an uncompressed ARM64 Linux Image")
    boot_files = [("Image", args.kernel), ("boot.scr", args.script), (DTB, args.dtb)]
    boot_size = sum(path.stat().st_size for _, path in boot_files)
    require_room(boot_size, args.boot_mib, "BOOT")

    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp)
        write_tar(staging / "boot.tar.xz", boot_files, args.epoch, compressed=True)
        raw_tar = staging / "rootfs.tar"
        # Read numeric owners, special files and permissions from the final
        # OpenWrt filesystem. The unprivileged build tree has host metadata.
        with raw_tar.open("wb") as out:
            subprocess.run(["sqfs2tar", "--root-becomes", ".", str(args.rootfs)],
                           stdout=out, check=True)
        with tarfile.open(raw_tar, "r:") as archive:
            root_size = sum(member.size for member in archive if member.isfile())
        require_room(root_size, args.root_mib, "rootfs")
        with raw_tar.open("rb") as src, lzma.open(staging / "rootfs.tar.xz", "wb") as dst:
            shutil.copyfileobj(src, dst, MIB)

        values = {
            "VERSION": args.version,
            "MODE": "factory" if args.factory_bootloader else "reinstall",
            "DESCRIPTION": ("Manual factory installation. Repartitions the eMMC user area and "
                            "overwrites the bootloader with the MCCB supplier binary. "
                            "Requires the V1.1 Eval-compatible carrier."
                            if args.factory_bootloader else
                            "Manual OS reinstall. Repartitions the eMMC user area and keeps the "
                            "existing bootloader. Requires a compatible installed bootloader and "
                            "the V1.1 Eval-compatible carrier."),
            "DATE": datetime.fromtimestamp(args.epoch, timezone.utc).date().isoformat(),
            "BOOT_MIB": args.boot_mib,
            "ROOT_MIB": args.root_mib,
            "BOOT_PAYLOAD_MIB": round(boot_size / MIB, 6),
            "ROOT_PAYLOAD_MIB": round(root_size / MIB, 6),
        }
        template = Path(__file__).with_name("tezi-image.json.in").read_text(encoding="utf-8")
        rendered = re.sub(r"@([A-Z_]+)@", lambda m: str(values[m.group(1)]), template)
        descriptor = json.loads(rendered)
        manifest = staging / "image.json"
        files = [("image.json", manifest), ("boot.tar.xz", staging / "boot.tar.xz"),
                 ("rootfs.tar.xz", staging / "rootfs.tar.xz")]
        if args.factory_bootloader:
            descriptor["blockdevs"].append({
                "name": "mmcblk0boot0",
                "erase": True,
                "content": {"filesystem_type": "raw",
                            "rawfiles": [{"filename": "imx-boot", "dd_options": "seek=0"}]},
            })
            loader_path = staging / "imx-boot"
            loader_path.write_bytes(supplier_bootloader)
            files.append(("imx-boot", loader_path))
        manifest.write_bytes((json.dumps(descriptor, indent=2) + "\n").encode("utf-8"))
        archive_path = staging / "tezi.tar"
        write_tar(archive_path, files, args.epoch)
        os.replace(archive_path, args.output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "kernel", "script", "dtb", "rootfs"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--factory-bootloader", action="store_true",
                        help="include and overwrite the supplier bootloader for factory installation")
    parser.add_argument("--bootloader", type=Path)
    for name in ("epoch", "boot-mib", "root-mib"):
        parser.add_argument("--" + name, type=int, required=True)
    parser.add_argument("--version", required=True)
    build(parser.parse_args())
