#!/bin/bash
# Tiene sveglio il Mac a coperchio chiuso SOLO quando è collegato all'alimentatore.
# A batteria ripristina il comportamento normale (dorme), per non scaldarsi in borsa.
# Eseguito come root da launchd ogni 30 secondi.

B="${AC_NOSLEEP_BIN:-/usr/bin}"  # solo le prove cambiano la cartella dei comandi
if "$B/pmset" -g batt | "$B/grep" -q "AC Power"; then
  want=1
else
  want=0
fi

current=$("$B/pmset" -g | "$B/awk" '/SleepDisabled/ {print $2}')
[[ -z "$current" ]] && current=0

if [[ "$current" != "$want" ]]; then
  "$B/pmset" -a disablesleep "$want"
  "$B/logger" -t ac-nosleep "disablesleep -> $want"
fi
