#!/usr/bin/env python3
"""Merge board requirements or verify the kernel configuration after Kbuild."""

import argparse
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


SETTING = re.compile(r"(CONFIG_\w+)=(.*)|# (CONFIG_\w+) is not set")


def settings(lines):
    values = {}
    for line in lines:
        match = SETTING.fullmatch(line)
        if match:
            name, value, disabled = match.groups()
            values[name or disabled] = value if name else "n"
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="OpenWrt checkout or resolved kernel .config")
    parser.add_argument("--check-config", action="store_true", help="verify the resolved .config")
    args = parser.parse_args()

    fragment = Path(__file__).with_name("kernel.config")
    wanted = settings(fragment.read_text().splitlines())
    if args.check_config:
        actual = settings(args.path.read_text().splitlines())
        mismatch = [
            f"{key}: requested {value}, resolved {actual.get(key, 'unset')}"
            for key, value in wanted.items() if actual.get(key) != value
        ]
        if mismatch:
            raise SystemExit("\n".join(mismatch))
        print(f"Verified {len(wanted)} MCCB kernel settings.")
        return

    target = args.path / "target/linux/imx/cortexa53/config-default"
    lines = target.read_text().splitlines()
    retained = []
    for line in lines:
        match = SETTING.fullmatch(line)
        if not match or (match[1] or match[3]) not in wanted:
            retained.append(line)
    retained.extend(f"{key}={value}" for key, value in wanted.items())
    new = "\n".join(retained) + "\n"
    if new == "\n".join(lines) + "\n":
        return
    with NamedTemporaryFile(dir=target.parent, delete=False) as temporary:
        staging = Path(temporary.name)
    try:
        staging.write_text(new, encoding="utf-8", newline="\n")
        staging.chmod(target.stat().st_mode)
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
