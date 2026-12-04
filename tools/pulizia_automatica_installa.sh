#!/usr/bin/env bash
# Vecchio nome dell'installatore: la pulizia è una sola (pulizia_tutta) e il job ha un nome solo.
# Questo comando fa quello di tools/pulizia_tutta_installa.sh (anche «togli»), così non si rimette la pulizia vecchia.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$HERE/pulizia_tutta_installa.sh" "$@"
