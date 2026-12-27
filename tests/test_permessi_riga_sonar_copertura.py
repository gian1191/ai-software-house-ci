"""G15 punto 7: nel foglio dei permessi la riga sopra `tools/sonar_copertura.py` dice il sì vero.

Il permesso per quel file è entrato con la richiesta 884 (ordine G21): il sì è la scheda di Titolare del 9/12/2026
alle 16:31. La riga di prima nominava anche G22, che in quella richiesta non c'era.
K99b: a lavoro finito il permesso è spento con «# » davanti. Resta scritto, e qui conta lo stesso: è la storia del sì.
"""
import unittest
from pathlib import Path

FOGLIO = Path(__file__).resolve().parent.parent / ".claude" / "collegamento-minimo.txt"


def commenti_sopra(testo: str, percorso: str) -> list[str]:
    """Per ogni permesso per `percorso`, acceso o spento, il primo commento che lo precede (se prima non c'è un'altra cosa)."""
    righe = testo.splitlines()
    trovati = []
    for i, riga in enumerate(righe):
        if riga.strip().removeprefix("# ").split(" · permesso chiuso")[0] != percorso:
            continue
        sopra = righe[i - 1].strip() if i else ""
        if sopra.startswith("#"):
            trovati.append(sopra)
    return trovati


class RigaSonarCopertura(unittest.TestCase):
    def test_nomina_la_scheda_del_9_12_e_g21_e_non_g22(self):
        tutti = commenti_sopra(FOGLIO.read_text(encoding="utf-8"), "tools/sonar_copertura.py")
        # le sessioni dopo (per esempio L156, ordine B42) aggiungono le loro righe: qui conta quella della PR 884
        commenti = [c for c in tutti if "PR 884" in c]
        self.assertEqual(len(commenti), 1, tutti)
        self.assertFalse(any("G22" in c for c in tutti), tutti)
        riga = commenti[0]
        for atteso in ("9/12/2026 alle 16:31", "PR 884", "G21"):
            self.assertIn(atteso, riga)
        self.assertNotIn("G22", riga)

    def test_commenti_sopra(self):
        testo = "a\n# motivo\ntools/x.py\nb\ntools/x.py\n# secondo\n# tools/x.py · permesso chiuso il 27/12/2026\n"
        self.assertEqual(commenti_sopra(testo, "tools/x.py"), ["# motivo", "# secondo"])


if __name__ == "__main__":
    unittest.main()
