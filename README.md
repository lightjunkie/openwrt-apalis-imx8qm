# OpenWrt für das MCCB mit Toradex Apalis iMX8QM

Dieses Repository baut einen Labor-Kandidaten für das Modul **0037, Apalis iMX8QM V1.1**, auf einem Eval-kompatiblen MCCB-Träger. Als Vergleich dienen das gebootete OpenWrt 25.12.2 und das ältere Lieferantenimage. Carrier-Schaltplan, Modemtransport und Geräteabnahme bestimmen, welche Funktionen für eine Flotte freigegeben werden können.

## Geprüfter Ausgangsstand am 9. Dezember 2026

| Befund | Nachweis | Auswirkung |
| --- | --- | --- |
| Lieferantenstand | Im Rootfs stehen 24.10-SNAPSHOT, r28182-7121a774f4 und Linux 6.6.94. Die beiden gelieferten 24.10-Verzeichnisse enthalten identische Boot-/Root-Nutzdaten. Nur die automatische Installation unterscheidet sich. | Referenz für Peripherie, Partitionen und Wiederherstellung. 24.10 erreichte im September 2026 sein Supportende. |
| Letzter gemeldeter Boot | Im archivierten Port stehen 25.12.2, r32802-f505120278, Linux 6.12.74 und imx/cortexa53. Der Boot wurde am Gerät berichtet. | Belegt die Bootkette für diesen Stand. Ein neuer Kernel und ein neues Rootfs benötigen einen eigenen Gerätetest. |
| Paketstand | Das Archiv enthält nur die 8897-WLAN-Firmware. Im Lieferantenimage liegen der 8997-Blob, ModemManager und gpsd. Repository-Commit 26753d2 fordert ModemManager und gpsd bereits an. | Die fertige Nutzlast prüfen. Eine Auswahl in der Buildkonfiguration allein belegt keine Funktion. |
| PCIe | Im archivierten Eval-DTB von 25.12.2 fehlen beide Root-Complex-Knoten. Das Lieferanten-DTB hat beide mit anderen Bindings. | Betrifft WLAN und ein über PCIe angebundenes EM9191. Drei Upstream-DTS-Backports binden beide Controller im Installer ein. CI prüft Host, PHY, Clock und Lane-Zuordnung am gepackten DTB. Elektrische Funktion und Carrier-Reset erfordern einen Gerätetest. |
| Erster Netzwerkstart | Der Altpatch aktiviert einen AP mit einem im öffentlichen Git-Verlauf stehenden Schlüssel. | Diesen Schlüssel auf damit provisionierten Geräten ändern. Neue Images enthalten ihn nicht. Altgeräte behalten ihre Konfiguration bis zur Änderung. |
| OTA | Der alte Upgrade-Pfad kann nach fehlgeschlagener Einbindung der Bootpartition das Rootfs schreiben und aktualisiert keine DTBs. | Die Nightlys enthalten einen TEZI-Installer. Für Feld-OTA fehlen eine abgesicherte Umschaltung, Wiederanlauf nach Stromverlust und geprüfter Rollback. |
| Bootloader | Der mitgelieferte Blob stimmt mit dem Lieferantenimage überein. Kennung U-Boot 2024.04-OpenWrt-r28182-7121a774f4, SHA-256 `cf57fa162bfeb2d137cb4ef3378a726f285cd7489d4bde7d3a1c873bad622f69`. | Nightly erhält den vorhandenen Bootloader. Für die Factory-Wiederherstellung ist ein Nachweis der Security-Pflege von U-Boot, SCFW und weiteren Bestandteilen durch den Lieferanten offen. |

Upstream weist 25.12.6 mit Linux 6.12.112 als aktuelle stabile Basis aus. Das Release behebt unter anderem Sicherheitslücken in uHTTPd und Mbed TLS. Welche weiteren Dienste betroffen sind, hängt vom Paketbestand des jeweiligen Images ab. [OpenWrt-Release](https://github.com/openwrt/openwrt/releases/tag/v25.12.6) · [Supportpolitik](https://lists.openwrt.org/pipermail/openwrt-announce/2026-December/000091.html)

## Nightly beziehen

Der Workflow **MCCB nightly** startet täglich um **02:17 UTC**, bei Änderungen auf `main` und manuell. Die Eingangsprüfung wählt das jüngste offiziell veröffentlichte 25.12-Punktrelease ab 25.12.6, prüft die Git-Tag-Signatur und übernimmt die festen Feed-Commits aus dem signierten Release. Bei einer neuen Hauptserie oder einem neuen Signaturschlüssel meldet CI den notwendigen Wartungsschritt. Noch unveröffentlichte Änderungen am Upstream-Wartungszweig werden beim nächsten Release übernommen. [GitHub Actions](https://github.com/lightjunkie/openwrt-apalis-imx8qm/actions/workflows/nightly.yml)

| Artefakt | Verwendung |
| --- | --- |
| `mccb-lab-reinstall-…` | Manueller TEZI-Laborinstaller für provisionierte Module. Formatiert Boot- und Rootpartition auf der eMMC. Der vorhandene Bootloader bleibt erhalten. |
| `mccb-lab-factory-…` | Nur nach manueller Wahl von `factory_bootloader`. Formatiert die eMMC und schreibt zusätzlich den historischen Lieferanten-Bootloader nach `mmcblk0boot0`. Für ein leeres Modul oder gezielte Recovery. |

Das Installer-Artefakt enthält die SHA-256-Prüfsummen, Paketmanifest, CycloneDX-SBOM, Kernel-/OpenWrt-Konfiguration, Quell- und Feed-Revisionen sowie den PCIe-Befund. Der Upstream-Signaturnachweis betrifft den Quellstand. Das eigene TEZI ist noch kein mit einem MCCB-Produktionsschlüssel signiertes Flottenrelease. Die Artefakte liegen 14 Tage in Actions. Ein separater Job erneuert am 1. und 15. jedes Monats den aktiven Zeitplan, weil GitHub ihn bei öffentlichen Repositories nach 60 Tagen Inaktivität deaktivieren kann. [GitHub-Zeitpläne](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Erster Start auf einem Testgerät

1. Produkt-ID 0037, Modulrevision und Eval-kompatible Trägerplatine prüfen. Die ID identifiziert das Modul. Die Beschaltung des Trägers lässt sich daraus allein nicht ableiten. Der bekannte U-Boot-Stand verwendet `fdt_board=eval`.
2. Vor dem Installationstest Konfiguration und bisherige Wiederherstellungsmedien sichern. Auf dem Buildhost im entpackten Actions-Artefakt `sha256sum -c SHA256SUMS` ausführen. Den Inhalt des TEZI-Tars in einen eigenen Ordner auf dem Installationsmedium entpacken. TEZI über den bestehenden Recoveryweg starten, Produkt und Modus am Bildschirm kontrollieren und Installation manuell auswählen.
3. Über die serielle MCCB-Konsole (`ttyLP1`, 115200 Baud) Bootlog, `ubus call system board`, `uname -r`, `ip -br link` und `cat /sys/devices/system/cpu/online` aufnehmen. Gigabit-Ethernet ist für die Erstinbetriebnahme als LAN vorgesehen. Das erste Netzwerkkabel an ein isoliertes Servicenetz anschließen.
4. Lokal mit `passwd` ein gerätespezifisches Root-Passwort setzen. Den berechtigten **öffentlichen** SSH-Schlüssel in `/etc/dropbear/authorized_keys` hinterlegen und Dateimodus 0600 setzen. SSH nimmt auf LAN nur Schlüssel an. LuCI lauscht per HTTPS auf Loopback. Nach erfolgreicher Schlüsselanmeldung lässt sich LuCI z. B. mit `ssh -N -L 8443:127.0.0.1:443 root@192.168.1.1` und `https://localhost:8443` erreichen. Vor Verwendung die tatsächliche LAN-Adresse und den Hostschlüssel an der Konsole prüfen.
5. WLAN nach der Geräteerkennung mit passender Landeskennung und individuellem Zugang einrichten. Beim Modem zunächst `lspci -nnk`, `lsusb -t`, `mmcli -L` und das Kernel-Log erfassen. Anschlussart, Kontrollport und Datenkanal bestimmen. APN, SIM und ModemManager-Verbindung anhand der Geräteinstallation einrichten. Für GNSS anschließend UART oder USB-Empfänger eindeutig zuordnen. Es werden keine SIM-PINs, APNs oder Zugangsschlüssel vorgegeben.

## Abnahme für den Einsatz im Zug

| Prüfung | Zu dokumentierendes Ergebnis |
| --- | --- |
| Versorgung und Start | Serielle Logs von Kalt- und Warmstarts, alle sechs CPU-Kerne, eMMC- und Ethernet-Erkennung, Watchdog-Auslösung und Wiederanlauf. |
| Ethernet und Verwaltung | Gigabit-Link, Durchsatz in beide Richtungen, Paketverlust, Firewall zwischen LAN/WAN, IPv4/IPv6, SSH-Schlüsselzugriff und HTTPS. Vom WAN dürfen Verwaltungsdienste nicht erreichbar sein. |
| WLAN und Mobilfunk | 88W8997 an PCIe-B samt erfolgreichem Firmwareload, Client-Anmeldung und Datenverkehr. EM9191 mit realer SIM und APN, Verbindungsaufbau, Durchsatz, Mobilfunkverlust und erneute Einwahl. Bei zwei SIM-Pfaden den Wechsel im Carrier testen. |
| GNSS | Empfänger und Anschluss, Zeit bis zum gültigen Fix, NMEA-Daten, Verhalten nach Signalverlust. Bei genutztem PPS die Zuordnung und Signalqualität messen. |
| Temperatur und Dauerbetrieb | Temperatur, Versorgung und CPU-/Modemlast bei gleichzeitigem WLAN-, Mobilfunk- und Ethernet-Verkehr über den vorgesehenen Betriebsbereich erfassen. |
| Wiederherstellung | Am Testgerät den Rückweg zum bekannten Image und Wiederherstellung der Konfiguration durchführen. Unterbrechungen während eines Updates auf einem wiederherstellbaren Gerät untersuchen. |
| Security-Freigabe | SBOM gegen relevante Advisories prüfen, Lieferantennachweise zu Bootkette und Funkfirmware ergänzen, signierten Releaseprozess und Zuständigkeit für Folgereleases bestätigen. |

Geräteprotokolle mit Boardrevision, Artefakt-SHA-256 und `port.commit` verknüpfen. Für Kernelmodule ist die ABI des MCCB-Builds maßgeblich.

## Lokal bauen

Ubuntu 24.04 oder WSL2 im Linux-Dateisystem verwenden. Die Hostpakete sind im ersten Schritt des Workflows aufgeführt. Im Repository mit einem neuen Arbeitsverzeichnis starten.

```bash
build="$HOME/mccb-build-$(date +%Y%m%d-%H%M%S)"
bash scripts/fetch-release.sh "$build"
bash scripts/prepare-build.sh "$build/openwrt"
make -C "$build/openwrt" -j"$(nproc)" download
make -C "$build/openwrt" -j"$(nproc)"
bash scripts/collect-build.sh "$build"
```

Die Commit-IDs der PCIe-Backports und die Prüfkriterien für das eingebaute DTB stehen im [PCIe-Laborablauf](port/pcie/README.md).
