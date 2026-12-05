# prova-di-regola
"""Regola bloccante: in tools/ ogni notifica del Mac parte da tools/notifica_mac, che durante le prove tace."""
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"


def colpevoli(file: dict[str, str]) -> list[str]:
    return sorted(nome for nome, testo in file.items()
                  if "display notification" in testo and ".manda(" not in testo and nome != "notifica_mac.py")


class RegolaNotificaTest(unittest.TestCase):
    def test_nessuno_notifica_da_solo(self):
        file = {p.relative_to(TOOLS).as_posix(): p.read_text(encoding="utf-8") for p in TOOLS.rglob("*.py")}
        self.assertEqual(colpevoli(file), [], "manda la notifica con tools.notifica_mac.manda")

    def test_il_blocco_scatta(self):
        finti = {"nuovo.py": 'run(["osascript", "-e", "display notification"])',
                 "buono.py": 'notifica_mac.manda(["display notification"])', "altro.py": "niente"}
        self.assertEqual(colpevoli(finti), ["nuovo.py"])

    def test_nessuno_chiama_il_programma_vero_col_percorso_intero(self):
        vietato = "/usr/bin/" + "osascript"  # col percorso intero si salterebbe quello finto delle prove
        radice = TOOLS.parent
        file = [p for cartella in ("tools", "tests", "scripts") for p in (radice / cartella).rglob("*")
                if p.suffix in (".py", ".sh")]
        self.assertEqual([p.name for p in file if vietato in p.read_text(encoding="utf-8")], [])
