# prova-di-regola
"""Regola: ogni lavoro programmato che il progetto installa trova i programmi di Homebrew.

launchd parte con un PATH corto: o il lavoro mette un PATH con /opt/homebrew/bin, oppure il programma che avvia
lo aggiunge da sé (8/12: l'avviso notturno è uscito dal canale vecchio perché non trovava terminal-notifier)."""
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
HOMEBREW = "/opt/homebrew/bin"
# chi scrive il lavoro → dove deve comparire il PATH (il file stesso, o il programma che il lavoro avvia)
SCRITTORI = {
    "mutazioni_critici.py": ("mutazioni_critici.py", '"PATH"'),
    "hooks/copertura_notte.py": ("hooks/copertura_notte.py", '"PATH"'),
    "unioni-automatiche-installa.sh": ("unioni_automatiche.sh", "export PATH="),
    "office_service.sh": ("percorso_gh.py", "EXTRA = "),
}


def testo(nome: str) -> str:
    return (TOOLS / nome).read_text(encoding="utf-8")


class RegolaPercorsoTest(unittest.TestCase):
    def test_gli_esempi_hanno_il_percorso(self):
        esempi = sorted(TOOLS.glob("*.plist.esempio"))
        self.assertTrue(esempi)
        senza = [p.name for p in esempi if f"<string>{HOMEBREW}" not in p.read_text(encoding="utf-8")]
        self.assertEqual(senza, [], "aggiungi EnvironmentVariables con PATH che comincia da " + HOMEBREW)

    def test_i_programmi_che_installano_hanno_il_percorso(self):
        for scrittore, (dove, segno) in SCRITTORI.items():
            with self.subTest(scrittore):
                sorgente = testo(dove)
                self.assertIn(HOMEBREW, sorgente)
                self.assertIn(segno, sorgente)

    def test_l_ufficio_aggiunge_il_percorso_da_se(self):
        self.assertIn("tools.visual_office", testo("office_service.sh"))
        self.assertIn("percorso_gh.completa(", testo("visual_office.py"))


if __name__ == "__main__":
    unittest.main()
