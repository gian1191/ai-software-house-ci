#!/usr/bin/env python3
"""Hook PreToolUse (shell del Mac dal cloud): blocca git e gh verso GitHub, lì non funzionano; si usa Remote Control.

La shell `device_bash` gira in una macchina virtuale di Claude Desktop che esce solo da un proxy con un elenco di
siti ammessi: `github.com` dà «403 from proxy after CONNECT» anche se il Mac è online. Una sessione Remote
Control (`start_remote_control`) usa la rete normale del Mac. BLOCCA quei comandi (falliscono comunque); leggere file e provare i test lì va bene.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

INIZIO = r"(?:^|&&|\|\||;|\n|\|)\s*(?:\S*/)?"
RETE = re.compile(INIZIO + r"(?:git\s+(?:-C\s+\S+\s+)?(?:fetch|push|pull|ls-remote|clone)\b|gh\s+|curl\s+[^;&|\n]*github|tools/session_sync\.sh\s+(?:start|land)\b)"
                  r"|controlli_pubblici|promuovi\s+--pubblica")
STRUMENTO = re.compile(r"device_bash$")

AVVISO = ("Questa shell del Mac gira in una macchina virtuale con un proxy: GitHub risponde 403 anche se il Mac è online. "
          "Per fetch, push, gh, `session_sync.sh start/land` e `tools.controlli_pubblici` usa una sessione Remote Control "
          "(`start_remote_control`, con la cartella del repo) e passale il comando completo. Lì puoi solo leggere file e "
          "lanciare test mirati. Un ramo `ai-house/*` nuovo si spinge solo con il sì esplicito di Titolare nel thread.")


def da_evento(evento):
    if not STRUMENTO.search(str(evento.get("tool_name", ""))):
        return None
    if RETE.search(comune.campo(evento, "command")):
        return ("blocca", AVVISO)
    return None


if __name__ == "__main__":
    comune.esegui(da_evento)
