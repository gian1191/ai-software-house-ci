"""S39: nei depositi delle prove git non fa le sue pulizie in sottofondo.

Dopo un salvataggio, un «fetch» o un «push» ricevuto, git fa le pulizie di nascosto e continua anche quando il comando è
già finito. La prova intanto fotografa o butta la cartella, e a volte diventa rossa. I depositi veri non cambiano."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from tools import workspace

# I depositi nuovi nascono con questo foglio. Sta dentro il deposito, così vale anche per chi riceve un «push»: lì un «-c»
# non arriva. `tests/__init__.py` lo mette per tutti; chi si prepara un ambiente da zero lo aggiunge con **FOGLIO.
FOGLIO = {"GIT_TEMPLATE_DIR": str(Path(__file__).resolve().parent / "fixtures" / "deposito_di_prova")}


def nei_depositi_del_programma(prova: unittest.TestCase) -> None:
    """Per i depositi che il programma vero crea senza nessun foglio («--template=»): lì lo si dice a ogni comando."""
    opzioni = mock.patch.object(workspace, "OPZIONI_GIT_SICURE", (*workspace.OPZIONI_GIT_SICURE, *workspace.SENZA_PULIZIE))
    opzioni.start()
    prova.addCleanup(opzioni.stop)
