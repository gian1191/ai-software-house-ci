# prova-di-regola
"""Il giro «Misura delle prove» (.github/workflows/mutazioni.yml): nessuna chiave, sola lettura, azioni fissate."""
import re
import unittest
from pathlib import Path

from tools import controlli_pubblici, promuovi

RADICE = Path(__file__).resolve().parent.parent
GIRO = RADICE / ".github" / "workflows" / "mutazioni.yml"
IMPRONTA = re.compile(r"^\s*-?\s*uses:\s*[\w.-]+/[\w./-]+@[0-9a-f]{40}(\s+#.*)?$")


class WorkflowMutazioniTest(unittest.TestCase):
    def setUp(self):
        self.testo = GIRO.read_text(encoding="utf-8")

    def test_nessuna_chiave(self):
        self.assertNotIn("secrets.", self.testo)
        self.assertNotIn("secrets[", self.testo)

    def test_permessi_di_sola_lettura(self):
        blocchi = re.findall(r"^([ \t]*)permissions:(.*)\n((?:\1[ \t]+.*\n)*)", self.testo, re.M)
        self.assertEqual(len(blocchi), 1, "un solo blocco permissions, in cima")
        _, stesso_rigo, righe = blocchi[0]
        self.assertEqual(stesso_rigo.strip(), "")
        self.assertEqual([r.strip() for r in righe.splitlines() if r.strip()], ["contents: read"])
        self.assertNotIn("write", self.testo.split("permissions:")[1].split("\n\n")[0])

    def test_ogni_azione_fissata_con_l_impronta(self):
        usi = [r for r in self.testo.splitlines() if re.match(r"^\s*-?\s*uses:", r)]
        self.assertTrue(usi)
        for riga in usi:
            self.assertRegex(riga, IMPRONTA)

    def test_solo_nella_copia_pubblica(self):
        self.assertIn(f"github.repository == '{controlli_pubblici.REPO_COPIA}'", self.testo)

    def test_uno_alla_volta_e_con_il_tempo_massimo(self):
        self.assertIn("concurrency:", self.testo)
        self.assertIn("timeout-minutes: 350", self.testo)
        self.assertIn("--massimo-minuti 320", self.testo)
        self.assertIn("workflow_dispatch:", self.testo)
        self.assertIn("schedule:", self.testo)

    def test_il_campo_non_entra_nei_comandi(self):
        # il nome del file arriva ai comandi solo come variabile d'ambiente, mai scritto dentro uno script
        for riga in self.testo.splitlines():
            if "${{" in riga and "inputs." in riga:
                self.assertRegex(riga.strip(), r"^(run-name|[A-Z_]+):")

    def test_yaml_valido(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML non installato")
        dati = yaml.safe_load(self.testo)
        self.assertEqual(dati["permissions"], {"contents": "read"})
        self.assertEqual(dati["jobs"]["misura"]["timeout-minutes"], 350)

    def test_arriva_nella_copia_pubblica(self):
        manifesto = (RADICE / promuovi.MANIFESTO).read_text(encoding="utf-8")
        voci = [".github/workflows/mutazioni.yml", "tools/mutazioni_tutte.py", "tools/mutazioni_importanti.txt",
                "tools/mutazioni_pubbliche.py", "tools/mutazioni_base.json", "tests/test_mutazioni_tutte.py"]
        self.assertEqual(promuovi.filtra(voci, manifesto), voci)


if __name__ == "__main__":
    unittest.main()
