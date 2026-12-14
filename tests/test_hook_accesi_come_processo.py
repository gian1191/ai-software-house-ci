"""I guardiani accesi con B03 e K77, lanciati come li lancia Claude Code: un programma a sé che legge l'evento.

B03: revisione_protetta.py (chiave e fogli del Revisore) e ordine_valido.py (ordini scritti bene prima di
finire in runs/cotti-ordini). K77: sonar_falsi_positivi.py (niente segnalazioni di Sonar chiuse come «falso
allarme»). Ognuno deve essere scritto in .claude/settings.json con l'evento e gli strumenti giusti.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_hook_come_processo import RADICE, guardiani_da_settings, lancia  # noqa: E402

ORDINE_BUONO = ("### X01 · Prova\nSCOPO: una prova.\nSPIEGAZIONE SEMPLICE: una frase.\n"
                "PARTE TECNICA: niente.\nCriterio di accettazione: tests/test_x.py verde.\n"
                "Non modificare altri file.\n")
ORDINE_INGLESE = "### X02 · Test\nSCOPE: just a test.\nTECHNICAL: nothing.\n"


def matcher_di(evento, file):
    """I matcher dei gruppi di settings.json che lanciano `file` per `evento`."""
    impostazioni = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    trovati = []
    for gruppo in impostazioni.get("hooks", {}).get(evento, []):
        if any(f"tools/hooks/{file}" in h.get("command", "") for h in gruppo.get("hooks", [])):
            trovati.append(gruppo.get("matcher", ""))
    return trovati


def strumenti(evento, file):
    return {s for m in matcher_di(evento, file) for s in m.split("|")}


class Accesi(unittest.TestCase):
    def test_revisione_protetta_accesa_per_bash_read_edit_write(self):
        self.assertIn(("PreToolUse", "revisione_protetta.py"), guardiani_da_settings())
        self.assertTrue({"Bash", "Read", "Edit", "Write"} <= strumenti("PreToolUse", "revisione_protetta.py"))

    def test_ordine_valido_acceso_prima_della_scrittura(self):
        self.assertIn("Write", strumenti("PreToolUse", "ordine_valido.py"))

    def test_sonar_falsi_positivi_acceso_per_bash(self):
        self.assertIn("Bash", strumenti("PreToolUse", "sonar_falsi_positivi.py"))


class ComeProcesso(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self.cartella = os.path.realpath(self._cartella.name)
        self.addCleanup(self._cartella.cleanup)

    def _lancia(self, file, strumento, tool_input):
        evento = {"hook_event_name": "PreToolUse", "session_id": "prova", "cwd": self.cartella,
                  "tool_name": strumento, "tool_input": tool_input}
        return lancia(sys.executable, file, evento, self.cartella)

    def test_revisione_protetta(self):
        casi = (("Bash", {"command": "cat ~/.config/ai-house/revisore.key"}, 2),
                ("Bash", {"command": "cat /qualche/posto/revisore.key"}, 2),
                ("Read", {"file_path": "/Users/x/.config/ai-house/revisore.key"}, 2),
                ("Write", {"file_path": "runs/revisioni/x.json", "content": "{}"}, 2),
                ("Bash", {"command": "echo '{}' > runs/revisioni/x.json"}, 2),
                ("Read", {"file_path": "tools/altro.py"}, 0),
                ("Bash", {"command": "cat tools/altro.py"}, 0),
                ("Read", {"file_path": "runs/revisioni/tema.json"}, 0),
                # Giudizio 945, nota 2: lavori puliti che nominano le parole protette.
                ("Bash", {"command": "grep -rn 'revisore.key' tools/"}, 0),
                ("Bash", {"command": "git log --oneline -- runs/revisioni"}, 0),
                ("Bash", {"command": "gh pr create --title x --body 'nomina revisore.key'"}, 0),
                ("Bash", {"command": "git commit -m 'nomina revisore.key'"}, 0),
                ("Bash", {"command": "cat runs/revisioni/tema.json | head"}, 0),
                ("Bash", {"command": "grep x ~/.config/ai-house/revisore.key"}, 2))
        for strumento, tool_input, atteso in casi:
            with self.subTest(strumento=strumento, tool_input=tool_input):
                uscita = self._lancia("revisione_protetta.py", strumento, tool_input)
                self.assertEqual(uscita.returncode, atteso, uscita.stderr)
                if atteso == 2:
                    self.assertIn("chiave del Revisore", uscita.stderr)

    def test_ordine_valido_ferma_prima_di_scrivere(self):
        percorso = os.path.join(self.cartella, "runs", "cotti-ordini", "x02.txt")
        uscita = self._lancia("ordine_valido.py", "Write", {"file_path": percorso, "content": ORDINE_INGLESE})
        self.assertEqual(uscita.returncode, 2, uscita.stderr)
        self.assertIn("PARTE TECNICA", uscita.stderr)
        self.assertFalse(os.path.exists(percorso))
        buono = self._lancia("ordine_valido.py", "Write",
                             {"file_path": os.path.join(self.cartella, "runs", "cotti-ordini", "x01.txt"),
                              "content": ORDINE_BUONO})
        self.assertEqual(buono.returncode, 0, buono.stderr)
        self.assertEqual(buono.stderr, "")

    def test_sonar_falsi_positivi(self):
        chiude = self._lancia("sonar_falsi_positivi.py", "Bash", {
            "command": "curl -u t: -X POST 'https://sonarcloud.io/api/issues/do_transition?issue=A&transition=falsepositive'"})
        self.assertEqual(chiude.returncode, 2, chiude.stderr)
        self.assertIn("non si segnano come falso positivo", chiude.stderr)
        self.assertEqual(self._lancia("sonar_falsi_positivi.py", "Bash", {"command": "ls"}).returncode, 0)


if __name__ == "__main__":
    unittest.main()
