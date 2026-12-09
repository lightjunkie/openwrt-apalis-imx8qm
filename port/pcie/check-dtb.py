#!/usr/bin/env python3
"""Report PCIe wiring in the Apalis V1.1 Eval DTB shipped in the installer."""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path


def strings(value):
    return value.rstrip(b"\0").decode("ascii").split("\0")


def cells(value):
    return tuple(n for n, in struct.iter_unpack(">I", value))


def nodes_from_dtb(data):
    magic, size, off, names, _, version, _, _, names_len, tree_len = struct.unpack_from(">10I", data)
    if magic != 0xD00DFEED or size != len(data) or version < 17:
        raise ValueError("invalid flattened device tree header")
    end = off + tree_len
    if not (40 <= off < end <= size and names + names_len <= size):
        raise ValueError("invalid flattened device tree block offsets")
    nodes = {}
    stack = []
    names_end = names + names_len
    while off + 4 <= end:
        token, = struct.unpack_from(">I", data, off)
        off += 4
        if token == 1:  # FDT_BEGIN_NODE
            stop = data.index(b"\0", off, end)
            name = data[off:stop].decode("ascii")
            off = (stop + 4) & ~3
            path = f"{stack[-1].rstrip('/')}/{name}" if stack else "/"
            if path in nodes:
                raise ValueError(f"duplicate node {path}")
            nodes[path] = {}
            stack.append(path)
        elif token == 2 and stack:  # FDT_END_NODE
            stack.pop()
        elif token == 3 and stack:  # FDT_PROP
            count, keyoff = struct.unpack_from(">II", data, off)
            off += 8
            if off + count > end or keyoff >= names_len:
                raise ValueError("invalid property offsets")
            key = data[names + keyoff:data.index(b"\0", names + keyoff, names_end)].decode("ascii")
            nodes[stack[-1]][key] = data[off:off + count]
            off += (count + 3) & ~3
        elif token == 9 and not stack and "/" in nodes:  # FDT_END
            return nodes
        elif token != 4:  # FDT_NOP
            raise ValueError(f"invalid FDT token {token}")
    raise ValueError("missing FDT_END")


def enabled(nodes, path):
    while path:
        if nodes[path].get("status", b"okay\0") not in (b"okay\0", b"ok\0"):
            return False
        path = path.rsplit("/", 1)[0] or ("/" if path != "/" else "")
    return True


def inspect_host(nodes, handles, address, lane):
    # The first argument of reg is the DBI base, with 1 or 2 address cells.
    host_paths = []
    for path, props in nodes.items():
        if strings(props.get("device_type", b"")) != ["pci"]:
            continue
        parent = path.rsplit("/", 1)[0] or "/"
        width, = cells(nodes[parent].get("#address-cells", b"\0\0\0\2"))
        reg = props.get("reg", b"")
        if width in (1, 2) and len(reg) >= 4 * width and int.from_bytes(reg[:4 * width], "big") == address:
            host_paths.append(path)
    if len(host_paths) != 1:
        return {"issues": [f"expected one host at {address:#x}, found {len(host_paths)}"]}
    path, = host_paths
    props = nodes[path]
    issues = []
    if not enabled(nodes, path):
        issues.append("host or ancestor disabled")
    if "fsl,imx8q-pcie" not in strings(props.get("compatible", b"")):
        issues.append("missing mainline i.MX8Q host compatible")
    for key in ("power-domains", "clocks", "ranges", "interrupts"):
        if not props.get(key):
            issues.append(f"missing {key}")
    if not {"mstr", "slv", "dbi"}.issubset(strings(props.get("clock-names", b""))):
        issues.append("missing required DBI, master or slave clock")
    clocks = cells(props.get("clocks", b""))
    for i in range(0, len(clocks), 2):
        clock_path = handles.get(clocks[i])
        if not clock_path or i + 1 >= len(clocks):
            issues.append("unresolved LPCG clock reference")
            break
        clock = nodes[clock_path]
        if (not enabled(nodes, clock_path) or "fsl,imx8qxp-lpcg" not in strings(clock.get("compatible", b""))
                or cells(clock.get("#clock-cells", b"")) != (1,)
                or clocks[i + 1] not in cells(clock.get("clock-indices", b""))):
            issues.append("invalid LPCG provider or clock index")
            break
    if not props.get("pinctrl-0") or not (props.get("reset-gpio") or props.get("reset-gpios")):
        issues.append("missing Apalis pin control or endpoint reset")
    phy = cells(props.get("phys", b""))
    phy_path = handles.get(phy[0]) if phy else None
    if not phy_path:
        issues.append("unresolved HSIO PHY reference")
    else:
        phy_props = nodes[phy_path]
        if not enabled(nodes, phy_path) or "fsl,imx8qm-hsio" not in strings(phy_props.get("compatible", b"")):
            issues.append("missing enabled mainline i.MX8QM HSIO PHY")
        # The three PHY specifier cells select lane, PHY_TYPE_PCIE and controller.
        if phy[1:] != (lane, 2, lane) or cells(phy_props.get("#phy-cells", b"")) != (3,):
            issues.append("unexpected lane, PHY type or controller ID")
        if phy_props.get("fsl,hsio-cfg") != b"pciea-pcieb-sata\0":
            issues.append("unexpected HSIO lane mux")
        if phy_props.get("fsl,refclk-pad-mode") != b"input\0":
            issues.append("expected external HSIO reference clock")
    return {"node": path, "phy": phy_path, "issues": issues}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dtb", type=Path)
    parser.add_argument("--require-pcie", action="store_true", help="fail on incomplete mainline PCIe wiring")
    args = parser.parse_args()
    data = args.dtb.read_bytes()
    nodes = nodes_from_dtb(data)
    compatibles = strings(nodes["/"].get("compatible", b""))
    if not {"toradex,apalis-imx8-v1.1-eval", "fsl,imx8qm"}.issubset(compatibles):
        raise ValueError("expected Toradex Apalis iMX8QM V1.1 Eval")
    handles = {cells(props["phandle"])[0]: path for path, props in nodes.items() if "phandle" in props}
    hosts = {
        "carrier_pcie_a": inspect_host(nodes, handles, 0x5F000000, 0),
        "on_module_wifi_pcie_b": inspect_host(nodes, handles, 0x5F010000, 1),
    }
    complete = all(not host["issues"] for host in hosts.values())
    print(json.dumps({"dtb": args.dtb.name, "sha256": hashlib.sha256(data).hexdigest(),
                      "mainline_pcie_dt_complete": complete, "hosts": hosts}, indent=2))
    return 1 if args.require_pcie and not complete else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
        sys.exit(f"PCIe device tree check failed: {error}")
