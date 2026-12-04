import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import fila_precedenza, fila_prossimo
from tools.percorsi_ordini import cartella_ordini

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))

import rifacimenti_in_testa  # noqa: E402

PRIMA = "# testa\nrilavora-pr-1.txt\na/1.txt\n# nota\nrilavora-pr-9.txt\n"
DOPO = "# testa\nrilavora-pr-1.txt\nrilavora-pr-9.txt\na/1.txt\n# nota\n"


class RifacimentiInTestaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name).resolve()
        subprocess.run(["git", "init", "-q", str(self.casa)], check=True)
        cartella = cartella_ordini(self.casa / "runs")
        cartella.mkdir(parents=True)
        self.fila = cartella / "fila.txt"
        self.fila.write_text(PRIMA, encoding="utf-8")

    def evento(self, **campi):
        return {"cwd": str(self.casa), "tool_input": campi}

    def test_sposta_solo_quelli_rimasti_indietro(self):
        self.assertEqual(fila_precedenza.sposta(PRIMA), DOPO)
        self.assertEqual(fila_precedenza.sposta(DOPO), DOPO)

    def test_claude_tocca_la_fila(self):
        azione, _ = rifacimenti_in_testa.da_evento(self.evento(command="echo x >> fila.txt"))
        self.assertEqual(azione, "avvisa")
        self.assertEqual(self.fila.read_text(encoding="utf-8"), DOPO)
        self.assertIsNone(rifacimenti_in_testa.da_evento(self.evento(file_path=str(self.fila))))

    def test_altri_comandi_non_toccano_niente(self):
        self.assertIsNone(rifacimenti_in_testa.da_evento(self.evento(command="ls")))
        self.assertEqual(self.fila.read_text(encoding="utf-8"), PRIMA)

    def test_la_casa_riordina_prima_di_scegliere(self):
        stato = self.fila.with_name("stato.txt")
        stato.write_text("", encoding="utf-8")
        import contextlib
        import io
        uscita = io.StringIO()
        with contextlib.chdir(self.casa), contextlib.redirect_stdout(uscita):
            self.assertEqual(fila_prossimo.main(["x", str(self.fila), str(stato)]), 0)
        self.assertEqual(uscita.getvalue().strip(), "rilavora-pr-1.txt")
        self.assertEqual(self.fila.read_text(encoding="utf-8"), DOPO)

    def test_fila_mancante(self):
        self.assertEqual(fila_precedenza.riordina(self.casa / "manca.txt"), 0)


if __name__ == "__main__":
    unittest.main()
