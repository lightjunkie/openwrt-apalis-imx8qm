#!/usr/bin/env python3
"""Validate a TEZI installer without extracting it or accessing block devices."""
import argparse
import fnmatch
import hashlib
import json
import lzma
import math
from pathlib import Path, PurePosixPath
import posixpath
import re
import struct
import sys
import tarfile
import zlib


BOOT_HASH = "cf57fa162bfeb2d137cb4ef3378a726f285cd7489d4bde7d3a1c873bad622f69"
REPO = Path(__file__).resolve().parents[1]
BOOT_BLOB = REPO / "firmware/imx-boot-toradex_apalis_imx8qm"
DTB = "imx8qm-apalis-v1.1-eval.dtb"
MIB = 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def entries(archive):
    seen = set()
    for member in archive:
        path = PurePosixPath(member.name)
        require(not path.is_absolute() and ".." not in path.parts, f"Unsafe member {path}")
        name = str(path)
        require(name not in seen, f"Duplicate archive member {name}")
        seen.add(name)
        yield name, member


def read_small(archive, member):
    require(member.isfile() and member.size <= MIB, f"Expected a small regular file: {member.name}")
    return archive.extractfile(member).read()


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key in TEZI metadata")
    return obj


def verify_layout(layout, version, factory):
    require(set(layout) == {"config_format", "autoinstall", "name", "description", "version",
                            "release_date", "supported_product_ids", "blockdevs"},
            "Unknown or missing TEZI metadata fields; installer hooks are forbidden")
    require(layout["config_format"] == 4, "Unexpected TEZI config format")
    require(layout["version"] == version, "Unexpected TEZI release version")
    require(layout["autoinstall"] is False, "TEZI must use manual installation")
    require(layout["supported_product_ids"] == ["0037"], "TEZI product mismatch")
    devices = layout["blockdevs"]
    by_name = {device["name"]: device for device in devices}
    expected = {"mmcblk0", "mmcblk0boot0"} if factory else {"mmcblk0"}
    require(set(by_name) == expected and len(devices) == len(expected), "Unexpected installer target devices")
    if factory:
        boot0 = by_name["mmcblk0boot0"]
        require(set(boot0) == {"name", "erase", "content"} and boot0["erase"] is True
                and boot0["content"] == {"filesystem_type": "raw", "rawfiles": [
                    {"filename": "imx-boot", "dd_options": "seek=0"}]}, "Unexpected bootloader write")
    emmc = by_name["mmcblk0"]
    require(set(emmc) == {"name", "table_type", "partitions"} and emmc["table_type"] == "dos",
            "Unexpected eMMC operation or partition table")
    parts = emmc["partitions"]
    require(len(parts) == 2, "Expected two eMMC partitions")
    capacities = {}
    for part, label, fs, filename, expand in zip(
            parts, ("BOOT", "rootfs"), ("FAT", "ext4"), ("boot.tar.xz", "rootfs.tar.xz"),
            (False, True)):
        content = part["content"]
        fields = {"partition_size_nominal", "want_maximised", "content"}
        if label == "BOOT":
            fields.add("active")
            require(part.get("active") is True, "BOOT must be the active partition")
        require(set(part) == fields and set(content) == {"label", "filesystem_type", "filename", "uncompressed_size"},
                f"Unexpected operation or hook in {label} partition")
        require((content["label"], content["filesystem_type"], content["filename"])
                == (label, fs, filename), f"Incorrect {label} partition layout")
        require(part["want_maximised"] is expand, f"Incorrect {label} expansion policy")
        size = part["partition_size_nominal"]
        usage = content["uncompressed_size"]
        require(type(size) is int and size > 0, f"Invalid {label} partition size in MiB")
        require(type(usage) in (int, float) and math.isfinite(usage) and 0 < usage <= size,
                f"Invalid {label} uncompressed size in MiB")
        capacities[filename] = size * MIB, usage * MIB
    return capacities


def verify_script(data):
    require(len(data) >= 72, "Truncated U-Boot script")
    magic, crc, _, size, _, _, data_crc = struct.unpack_from(">7I", data)
    header = data[:4] + bytes(4) + data[8:64]
    payload = data[64:]
    require(magic == 0x27051956 and data[30:32] == b"\x06\x00", "Invalid U-Boot script header")
    require(crc == zlib.crc32(header) and data_crc == zlib.crc32(payload)
            and len(payload) == size, "U-Boot script CRC or length mismatch")
    require(all(token in payload for token in (DTB.encode(), b"ttyLP1", b"booti")),
            "Unexpected DTB, serial console or boot command in U-Boot script")
    script_size, end = struct.unpack_from(">II", payload)
    source = (REPO / "port/bootscript-toradex_apalis_imx8qm").read_bytes()
    require(end == 0 and script_size == len(source) and payload[8:8 + script_size] == source
            and payload[8 + script_size:] in (b"", b"\0", b"\0\0", b"\0\0\0"),
            "Compiled U-Boot script differs from the MCCB boot script")


def verify_dtb(data):
    require(len(data) >= 40, "Truncated DTB")
    magic, length, off, strings = struct.unpack_from(">4I", data)
    require(magic == 0xD00DFEED and length == len(data) and 40 <= off < strings < length,
            "Invalid DTB header")
    require(data[off:off + 8] == b"\x00\x00\x00\x01" + bytes(4), "Missing DTB root")
    off += 8
    while off + 12 <= strings:
        token, size, name = struct.unpack_from(">3I", data, off)
        if token != 3:
            break
        off += 12
        require(off + size <= strings and strings + name < length, "Invalid DTB property")
        if data.startswith(b"compatible\0", strings + name):
            compatibles = data[off:off + size].split(b"\0")
            require(b"toradex,apalis-imx8-v1.1-eval" in compatibles and b"fsl,imx8qm" in compatibles,
                    "Incorrect root compatible in the device tree")
            return
        off += (size + 3) & ~3
    raise ValueError("Missing DTB root compatible")


def verify_boot(archive):
    required = {"Image", "boot.scr", DTB}
    usage = 0
    for name, member in entries(archive):
        if member.isdir():
            continue
        require(member.isfile() and name in required, f"Unexpected boot payload {name}")
        required.remove(name)
        usage += member.size
        if name == "Image":
            header = archive.extractfile(member).read(64)
            require(len(header) == 64 and header[56:60] == b"ARM\x64" and member.size > MIB,
                    "Missing uncompressed ARM64 Linux Image")
        elif name == DTB:
            verify_dtb(read_small(archive, member))
        else:
            verify_script(read_small(archive, member))
    require(not required, f"Missing boot files: {sorted(required)}")
    return usage


def verify_root(archive, version):
    policies = {"etc/board.d/03-mccb-network", "etc/uci-defaults/99-mccb-management"}
    required = {"usr/sbin/ModemManager", "usr/sbin/gpsd", "usr/sbin/dropbear", "usr/sbin/uhttpd",
                "lib/firmware/mrvl/pcieusb8997_combo_v4.bin", "etc/openwrt_release", "etc/shadow"} | policies
    old_defaults = {"etc/uci-defaults/99-apalis-wireless", "etc/uci-defaults/99-apalis-network"}
    fixed_wifi_key = re.compile(
        rb"""(?m)^\s*(?:uci\s+(?:-q\s+)?set\s+wireless\.[^\s=]+\.key=|option\s+key\s+)"""
        rb"""['"]?[^$'"\s][^\r\n]*""")
    usage = 0
    regular_paths = set()
    tls_targets = set()
    for name, member in entries(archive):
        require(name not in old_defaults, f"Obsolete first-boot override {name}")
        require(not fnmatch.fnmatchcase(name, "etc/dropbear/dropbear_*_host_key"),
                "An SSH host private key is shared by factory devices")
        if member.isfile():
            usage += member.size
            if member.size:
                regular_paths.add(name)
        if name in {"lib/libustream-ssl.so", "usr/lib/libustream-ssl.so"}:
            target = name
            if member.issym():
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), member.linkname))
            elif member.islnk():
                target = posixpath.normpath(member.linkname)
            tls_targets.add(target.lstrip("/"))
        if name in required:
            require(member.isfile() and member.size > 0, f"Invalid rootfs payload {name}")
            required.remove(name)
        if name == "etc/openwrt_release":
            values = dict(re.findall(r"^(DISTRIB_\w+)='([^']*)'$",
                                     read_small(archive, member).decode(), re.M))
            require(values.get("DISTRIB_RELEASE") == version and values.get("DISTRIB_TARGET") == "imx/cortexa53",
                    "Embedded OpenWrt release or target mismatch")
        elif name in policies:
            source = REPO / "port" / PurePosixPath(name).name
            require(read_small(archive, member) == source.read_bytes(),
                    f"Incorrect image configuration: {name}")
        elif name == "etc/shadow":
            roots = re.findall(rb"^root:([^:]*):", read_small(archive, member), re.M)
            require(len(roots) == 1 and roots[0] in (b"", b"!", b"!!", b"*"),
                    "Unexpected factory root password hash")
        elif member.isfile() and (name.startswith("etc/uci-defaults/") or name == "etc/config/wireless"):
            require(not fixed_wifi_key.search(read_small(archive, member)), "Fixed wireless credential in " + name)
    require(not required, f"Missing rootfs files: {sorted(required)}")
    require(bool(tls_targets & regular_paths), "Missing ustream TLS library or dangling backend link")
    return usage


def verify(path, version, factory):
    suffix = "factory-tezi.tar" if factory else "tezi.tar"
    require(path.name.endswith(f"toradex_apalis_imx8qm-squashfs-{suffix}"),
            "Unexpected artifact name for selected installer mode")
    expected = {"image.json", "boot.tar.xz", "rootfs.tar.xz"}
    if factory:
        expected.add("imx-boot")
        require(hashlib.sha256(BOOT_BLOB.read_bytes()).hexdigest() == BOOT_HASH, "Repository bootloader hash mismatch")
    with tarfile.open(path, mode="r:") as outer:
        files = {name: member for name, member in entries(outer) if not (name == "." and member.isdir())}
        require(set(files) == expected
                and all(member.isfile() for member in files.values()), "Unexpected TEZI contents")
        metadata = json.loads(read_small(outer, files["image.json"]), object_pairs_hook=unique_fields)
        capacities = verify_layout(metadata, version, factory)
        if factory:
            require(files["imx-boot"].size == BOOT_BLOB.stat().st_size
                    and hashlib.sha256(outer.extractfile(files["imx-boot"]).read()).hexdigest() == BOOT_HASH,
                    "Packaged bootloader hash mismatch")
        for filename, (capacity, declared_size) in capacities.items():
            with lzma.open(outer.extractfile(files[filename])) as stream, tarfile.open(fileobj=stream, mode="r|") as inner:
                size = verify_boot(inner) if filename == "boot.tar.xz" else verify_root(inner, version)
                require(size <= capacity, f"Payload exceeds configured partition size: {filename}")
                require(abs(size - declared_size) <= 1, f"Incorrect uncompressed_size: {filename}")
                while stream.read(MIB):
                    pass  # Consume the XZ trailer so a checksum error cannot be hidden by tar EOF.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("version", help="Expected OpenWrt release (e.g. 25.12.6)")
    parser.add_argument("--factory-bootloader", action="store_true",
                        help="Require the factory image with its approved boot0 write")
    args = parser.parse_args()
    try:
        verify(args.image, args.version, args.factory_bootloader)
    except (ValueError, OSError, EOFError, KeyError, TypeError, struct.error, lzma.LZMAError, tarfile.TarError) as exc:
        sys.exit(f"Image verification failed: {exc}")
    print(f"Verified MCCB TEZI image for OpenWrt {args.version}: {args.image.name}")
