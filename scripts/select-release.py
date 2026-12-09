"""Select a supported, non-prerelease OpenWrt version from the official index."""
import json
import re
import sys

version = json.load(sys.stdin)["stable_version"]
if not isinstance(version, str) or not re.fullmatch(r"25\.12\.(0|[1-9][0-9]*)", version):
    sys.exit(f"Review MCCB compatibility with the new stable series: {version!r}")
if int(version.rsplit(".", 1)[1]) < 6:
    sys.exit("Refusing a release older than the audited 25.12.6 baseline")
print(version)
