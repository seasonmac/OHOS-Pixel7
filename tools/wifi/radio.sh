#!/system/bin/sh
# Keep only monotonic timestamps and an allowlist of radio events.
dmesg |sed -nE 's/^\[ *([0-9.]+)\].*(dhd_open: ENTER|dhd_stop: ENTER|dhd_set_mac_address|WLC_SCB_AUTHORIZE|DHCP ACK|DHCP REQUEST|DHCP DISCOVER|DHCP OFFER|DHCP NAK|ESCAN ABORTED|WLC_E_DEAUTH|WLC_E_DISASSOC).*/\1 \2/p'
