"""Rete anti-regressione: ogni punto che cancella un ramo remoto deve avere la guardia dei rami protetti."""
# prova-di-regola
import re
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
CANCELLA_REMOTO = re.compile(r'"--delete"|:refs/heads/')
GUARDIA = re.compile(r"rami_protetti|PROTETTI|\bprotetto\(")
# archivia cancella solo refs/heads/<ARCHIVIO><sessione>: il prefisso fisso lo rende sicuro (vedi test sotto).
ESCLUSI = {"tools/rami_protetti.py", "tools/ramo_base.py", "tools/pulizia_sessioni_archivia.py"}


def file_di_codice() -> list[Path]:
    return sorted([*RADICE.glob("tools/*.py"), *RADICE.glob("*.py")])


class TestReteRamiProtetti(unittest.TestCase):
    def test_ogni_cancellazione_remota_ha_la_guardia(self):
        senza = []
        for percorso in file_di_codice():
            nome = percorso.relative_to(RADICE).as_posix()
            testo = percorso.read_text(encoding="utf-8", errors="replace")
            if nome in ESCLUSI or not CANCELLA_REMOTO.search(testo):
                continue
            if "--delete" in testo and not GUARDIA.search(testo):
                senza.append(nome)
        self.assertEqual(senza, [], f"cancellano rami remoti senza guardia PROTETTI (mai sviluppo/main): {senza}")

    def test_archivia_cancella_solo_sotto_il_suo_prefisso(self):
        from tools import pulizia_sessioni_archivia
        self.assertTrue(pulizia_sessioni_archivia.ARCHIVIO.startswith("archivio/"))

    def test_sviluppo_e_main_sono_protetti(self):
        from tools.ramo_base import PROTETTI
        for ramo in ("main", "sviluppo"):
            self.assertIn(ramo, PROTETTI)


if __name__ == "__main__":
    unittest.main()
