# PCIe on MCCB product 0037

The Apalis iMX8QM 4 GB WB IT uses PCIe-B for on-module WLAN. PCIe-A reaches the carrier. The archived April 2026 OpenWrt 25.12.2 Eval DTB omitted both hosts. The 24.10 supplier image used downstream bindings for its host controllers and PHYs.

The MCCB build includes the following Linux mainline DTS backports in its kernel patch series. They target the Eval carrier and its SoC and module includes.

| Patch | Source commit | Change |
| --- | --- | --- |
| 910 | [9f7053f6](https://github.com/torvalds/linux/commit/9f7053f67c8aed8eb3b5a5acf671f079d1f43fb1) | Common HSIO and i.MX8QM-specific HSIO clocks, PHYs, power domains and root complexes from Linux 6.13. |
| 911 | [a6301790](https://github.com/torvalds/linux/commit/a6301790885dfbc665bde7c41f01c7db38d4d5a4) | Correct LPCG clock indices for PCIe and SATA. |
| 912 | [e2cfc140](https://github.com/torvalds/linux/commit/e2cfc140ae25cff0aae5a417adef0c0da61951c4) | Toradex Eval lane assignments, power, reference clocks and endpoint reset from Linux 6.16. Hunk context was adjusted to the older board audio descriptions in v6.12.112. |

The patches were applied in order with `git apply --check` and `git apply` against Linux v6.12.112 source files whose Git blob IDs were verified. The in-kernel i.MX PCI host driver matches `fsl,imx8q-pcie`. The Freescale HSIO PHY driver matches `fsl,imx8qm-hsio`. The i.MX8QXP LPCG clock provider, SCU power domains, GPIO-controlled reference clocks and regulator supply are part of the configuration used by this device tree.

The image build compiles the patched device tree and runs `python3 port/pcie/check-dtb.py DTB --require-pcie` on the packaged copy. The report checks both enabled hosts and their clock selectors, PHY specifiers, lane multiplexing, power-domain declarations, interrupt declarations and reset signals.

Before hardware acceptance, confirm carrier routing and the shared RESET_MOCI# line against the MCCB schematic. Record both links after cold start and warm reboot using the serial log and `lspci -nnk`. Check 88W8997 firmware load, determine the EM9191 transport, and exercise traffic and reconnect. Only an actual link and data transfer confirm endpoint operation.
