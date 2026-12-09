# SPDX-License-Identifier: GPL-2.0-only

# Use different make targets so switching mode also works in an existing
# build tree. The default installer must never request a bootloader write.
ifeq ($(MCCB_FACTORY_BOOTLOADER),1)
  MCCB_TEZI_IMAGE := factory-tezi.tar
  MCCB_TEZI_ARGS := --factory-bootloader --bootloader "$(TOPDIR)/target/linux/imx/image/imx-boot-toradex_apalis_imx8qm"
else
  MCCB_TEZI_IMAGE := tezi.tar
  MCCB_TEZI_ARGS :=
endif

define Build/apalis-tezi
	SOURCE_DATE_EPOCH="$(SOURCE_DATE_EPOCH)" mkimage -A arm64 -O linux -T script -C none \
		-a 0 -e 0 -d bootscript-toradex_apalis_imx8qm "$@-boot.scr"
	python3 "$(TOPDIR)/target/linux/imx/image/make-tezi.py" \
		--output "$@" --kernel "$(IMAGE_KERNEL)" --script "$@-boot.scr" \
		--dtb "$(KDIR)/image-imx8qm-apalis-v1.1-eval.dtb" --rootfs "$(IMAGE_ROOTFS)" \
		$(MCCB_TEZI_ARGS) \
		--version "$(VERSION_NUMBER)" --epoch "$(SOURCE_DATE_EPOCH)" \
		--boot-mib "$(CONFIG_TARGET_KERNEL_PARTSIZE)" --root-mib "$(CONFIG_TARGET_ROOTFS_PARTSIZE)"
endef

define Device/toradex_apalis_imx8qm
  $(call Device/Default)
  DEVICE_VENDOR := Toradex
  DEVICE_MODEL := Apalis iMX8QM
  DEVICE_VARIANT := MCCB (0037, V1.1 Eval carrier profile)
  SUPPORTED_DEVICES := toradex,apalis-imx8-v1.1-eval
  DEVICE_DTS := imx8qm-apalis-v1.1-eval
  DEVICE_PACKAGES := kmod-can kmod-can-flexcan kmod-can-raw kmod-leds-gpio \
	kmod-gpio-button-hotplug kmod-pps-gpio kmod-rtc-ds1307 kmod-mwifiex-pcie
  KERNEL_INSTALL :=
  FILESYSTEMS := squashfs
  IMAGES := $(MCCB_TEZI_IMAGE)
  IMAGE/$(MCCB_TEZI_IMAGE) := apalis-tezi
endef
TARGET_DEVICES += toradex_apalis_imx8qm
