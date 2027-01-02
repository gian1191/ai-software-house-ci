"""S39: nei depositi delle prove git non fa le sue pulizie in sottofondo.

Dopo un salvataggio, un «fetch» o un «push» ricevuto, git fa le pulizie di nascosto e continua anche quando il comando è
già finito. La prova intanto fotografa o butta la cartella, e a volte diventa rossa. I depositi veri non cambiano."""
from __future__ import annotations

import atexit
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import workspace

# I depositi nuovi nascono copiando questa cartella. Il foglio sta dentro il deposito, così vale anche per chi riceve un
# «push»: lì un «-c» non arriva. `tests/__init__.py` la mette per tutti; chi si prepara un ambiente da zero aggiunge **FOGLIO.
# È una cartella provvisoria, buttata alla fine: solo così il modello è scritto tutto in un file .py.
MODELLO = Path(tempfile.mkdtemp(prefix="deposito-di-prova-")).resolve()
atexit.register(shutil.rmtree, MODELLO)
for _nome in ("hooks", "info"):  # alcune prove ci scrivono dentro senza crearle
    (MODELLO / _nome).mkdir()
(MODELLO / "config").write_text("[maintenance]\n\tauto = false\n", encoding="utf-8")
FOGLIO = {"GIT_TEMPLATE_DIR": str(MODELLO)}


def nei_depositi_del_programma(prova: unittest.TestCase) -> None:
    """Per i depositi che il programma vero crea senza nessun foglio («--template=»): lì lo si dice a ogni comando."""
    opzioni = mock.patch.object(workspace, "OPZIONI_GIT_SICURE", (*workspace.OPZIONI_GIT_SICURE, *workspace.SENZA_PULIZIE))
    opzioni.start()
    prova.addCleanup(opzioni.stop)
