
# Include the MCCB firmware from the same hash-verified linux-firmware
# source archive used by the mwifiex driver packages.
ifeq ($(origin Package/mwifiex-pcie-8997-firmware),undefined)
define Package/mwifiex-pcie-8997-firmware
  $(call Package/firmware-default,Marvell 88W8997 PCIe/USB firmware)
  LICENSE:=LicenseRef-NXP-Firmware
  LICENSE_FILES:=LICENSES/LICENCE.NXP
endef

define Package/mwifiex-pcie-8997-firmware/install
	$(INSTALL_DIR) $(1)/lib/firmware/mrvl
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/mrvl/pcieusb8997_combo_v4.bin $(1)/lib/firmware/mrvl/
	$(INSTALL_DIR) $(1)/usr/share/licenses/mwifiex-pcie-8997-firmware
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/LICENSES/LICENCE.NXP $(1)/usr/share/licenses/mwifiex-pcie-8997-firmware/
endef

$(eval $(call BuildPackage,mwifiex-pcie-8997-firmware))
endif
