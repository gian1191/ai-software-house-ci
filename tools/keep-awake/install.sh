#!/bin/bash
# Installa la regola "sveglio solo in carica". Da lanciare con: sudo ./install.sh
set -e
[[ "$(id -u)" == 0 ]] || { echo "Lancia con sudo: sudo $0"; exit 1; }
cd "$(dirname "$0")"

# Con alimentatore: mai sleep di sistema/disco, niente standby profondo, risveglio via rete.
pmset -c sleep 0 disksleep 0 standby 0 womp 1 tcpkeepalive 1 powernap 1
# A batteria: normale, ma tieni viva la rete per Find My / push.
pmset -b tcpkeepalive 1

install -d /usr/local/libexec
install -m 755 -o root -g wheel ac-nosleep.sh /usr/local/libexec/ac-nosleep.sh
install -m 644 -o root -g wheel com.softwarehouse.ac-nosleep.plist /Library/LaunchDaemons/
launchctl bootout system/com.softwarehouse.ac-nosleep 2>/dev/null || true
launchctl bootstrap system /Library/LaunchDaemons/com.softwarehouse.ac-nosleep.plist
echo "Fatto. Stato attuale:"; pmset -g | grep -E "SleepDisabled|^ sleep"
