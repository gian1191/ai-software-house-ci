#!/bin/bash
# Rimuove la regola e ripristina il sonno a coperchio chiuso. sudo ./uninstall.sh
[[ "$(id -u)" == 0 ]] || { echo "Lancia con sudo: sudo $0"; exit 1; }
launchctl bootout system/com.softwarehouse.ac-nosleep 2>/dev/null
rm -f /Library/LaunchDaemons/com.softwarehouse.ac-nosleep.plist /usr/local/libexec/ac-nosleep.sh
pmset -a disablesleep 0
pmset -c standby 1 disksleep 10
echo "Ripristinato."
