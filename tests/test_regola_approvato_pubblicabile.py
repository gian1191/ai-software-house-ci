# prova-di-regola
"""Regola bloccante: la casa non approva ciò che la pubblicazione rifiuterebbe, e Sonar si legge nel posto giusto."""
import re
import unittest
from pathlib import Path

from tools import controlli_diff

RADICE = Path(__file__).resolve().parent.parent
PRIVATO = '"gian1191_ai-software-house"'
SCELTA = re.compile(r"copia_accesa|verde_ufficiale|promozione_pubblica")


def moduli_del_land(script: str) -> set[str]:
    riga = next(r for r in script.splitlines() if r.startswith("CHECK_CMD="))
    return set(re.findall(r"-m tools\.(\w+)", riga)) - {"load_guard"}


def mancanti(script: str) -> set[str]:
    return moduli_del_land(script) - set(controlli_diff.GIA_DELLA_CASA) - {nome for nome, _ in controlli_diff.PASSI}


def solo_privato(file: dict[str, str]) -> list[str]:
    return sorted(nome for nome, testo in file.items() if PRIVATO in testo and not SCELTA.search(testo))


class RegolaApprovatoPubblicabileTest(unittest.TestCase):
    def test_la_casa_fa_tutti_i_controlli_del_land(self):
        script = (RADICE / "tools" / "session_sync.sh").read_text(encoding="utf-8")
        self.assertEqual(mancanti(script), set(), "aggiungi il controllo anche in tools/controlli_diff.PASSI")

    def test_il_blocco_scatta_su_un_controllo_nuovo(self):
        self.assertEqual(mancanti('CHECK_CMD="x -m tools.load_guard run && x -m tools.nuovo_controllo"'),
                         {"nuovo_controllo"})

    def test_la_casa_lancia_davvero_i_controlli(self):
        casa = (RADICE / "orchestrator.py").read_text(encoding="utf-8")
        self.assertIn("controlli_diff.motivo(", casa)
        self.assertIn("tools.land_checks", casa)

    def test_nessuno_legge_solo_il_sonar_privato(self):
        veri = {p.name: p.read_text(encoding="utf-8") for p in (RADICE / "tools").glob("*.py")}
        self.assertEqual(solo_privato(veri), [], "scegli il progetto con copia_accesa.progetto_sonar")

    def test_il_blocco_scatta_sul_sonar_privato(self):
        self.assertEqual(solo_privato({"a.py": f"P = {PRIVATO}", "b.py": f"copia_accesa P = {PRIVATO}"}), ["a.py"])


if __name__ == "__main__":
    unittest.main()
