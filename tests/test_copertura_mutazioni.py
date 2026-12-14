"""Le mutazioni a campione: dove cambiano il codice, cosa scoprono, cosa non toccano."""
import io
import os
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_mutazioni as cm  # noqa: E402
import copertura_shell  # noqa: E402
import copertura_totale  # noqa: E402

# un linguaggio inventato: la «prova» finta non guarda il codice, quella vera sì
CODICE = "se a == 1 && vero\nnota = \"x == y\"  # a != b\n// c == d\n"
VERA = "import sys; sys.exit(0 if open('app.zig').read().startswith('se a == 1 &&') else 1)"


class MutazioniTest(unittest.TestCase):
    def progetto(self, file):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        for nome, testo in file.items():
            percorso = radice / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        return radice

    def verifica(self, radice, comando, **altro):
        linguaggio = cm.Linguaggio(".zig", ["app.zig"], altro.pop("compila", None))
        with redirect_stdout(io.StringIO()):
            return cm.verifica(radice, [linguaggio], [[sys.executable, "-c", comando]], [], dict(os.environ))

    def test_punti_saltano_testi_e_commenti(self):
        radice = self.progetto({"app.zig": CODICE, "a.py": "x = 'a == b'  # ==\nif x == 1 and True:\n    pass\n"
                                "if __name__ == '__main__':\n    pass\n",
                                "a.sh": "[ \"$a\" -eq 1 ] && echo hi > out\n", "rotto.py": "x = (\n"})
        self.assertEqual([(m.riga, m.prima) for m in cm.punti(radice, "app.zig")], [(1, "=="), (1, "&&")])
        self.assertEqual([m.prima for m in cm.punti(radice, "a.py")], ["==", "and", "True"])
        self.assertEqual([m.prima for m in cm.punti(radice, "a.sh")], ["-eq", "&&"])
        self.assertEqual(cm.punti(radice, "rotto.py"), [])
        self.assertEqual(cm.muta(CODICE, cm.punti(radice, "app.zig")[0]).split("\n")[0], "se a != 1 && vero")

    def test_prova_vera_passa_e_prova_finta_no(self):
        radice = self.progetto({"app.zig": CODICE, "node_modules/x": ""})
        self.assertEqual(self.verifica(radice, VERA), [])
        mancanti = self.verifica(radice, "pass")
        self.assertIn("0 su 2", mancanti[0])
        self.assertTrue(any(m.startswith("app.zig:1:") for m in mancanti), mancanti)
        self.assertEqual((radice / "app.zig").read_text(encoding="utf-8"), CODICE)

    def test_senza_punti_e_copia_rossa(self):
        self.assertEqual(self.verifica(self.progetto({"app.zig": "x\n"}), "raise SystemExit(1)"), [])
        self.assertIn("copia pulita", self.verifica(self.progetto({"app.zig": CODICE}), "raise SystemExit(1)")[0])

    def test_mutazione_che_non_compila_non_conta(self):
        radice = self.progetto({"app.zig": CODICE})
        self.assertEqual(self.verifica(radice, "pass", compila=f"{sys.executable} -c 'raise SystemExit(1)'"), [])

    def test_prova_che_non_finisce_o_non_parte(self):
        radice = self.progetto({})
        lenta = [sys.executable, "-c", "import time; time.sleep(30)"]
        self.assertFalse(cm.passa([lenta], radice, dict(os.environ), 0.3))
        self.assertFalse(cm.passa([["comando-che-non-esiste"]], radice, dict(os.environ), 1))

    def test_tempo_finito_prova_comunque_un_caso_per_linguaggio(self):
        radice = self.progetto({"app.zig": CODICE})
        with mock.patch.object(cm, "TEMPO_TOTALE", -1):
            self.assertIn("0 su 1", self.verifica(radice, "pass")[0])

    def test_python_mutato_si_compila_prima_delle_prove(self):
        radice = self.progetto({"a.py": "x = 1 == 1\n"})
        m = cm.punti(radice, "a.py")[0]
        lingua = cm.Linguaggio("Python", ["a.py"])
        self.assertTrue(cm._compila(m, "x = 1 != 1\n", lingua, radice, {}))
        self.assertFalse(cm._compila(m, "x = (\n", lingua, radice, {}))

    def test_shell_comando_lasciato_aperto_e_registro_sporco(self):
        self.assertEqual(copertura_shell.comandi('echo "aperta\n'), [[1]])
        radice = self.progetto({"shell.log": "riga storta\n"})
        self.assertEqual(copertura_shell.eseguite(radice / "shell.log", radice), {})
        (radice / "shell.log").write_text(f"{radice}\t../fuori.sh\t1\n{radice}\tdentro.sh\t2\n", encoding="utf-8")
        self.assertEqual(copertura_shell.eseguite(radice / "shell.log", radice), {"dentro.sh": {2}})

    def test_python_con_sole_prove(self):
        radice = self.progetto({"tests/test_a.py": "import unittest\n"})
        with mock.patch.object(copertura_totale, "_lancia", return_value=(True, "")) as lancio:
            esito = copertura_totale.prova_python(radice, ["tests/test_a.py"], [], radice, {})
        self.assertEqual((esito, lancio.call_count), ((True, []), 1))

    def test_soglia_esatta_basta(self):
        """Confine: il 60% esatto di mutazioni scoperte basta, una in meno no."""
        prove = [(cm.Mutazione("a.py", n, 0, "=="), n <= 3) for n in range(1, 6)]
        self.assertEqual(cm.giudica({"Python": prove}), [])
        prove[0] = (prove[0][0], False)
        mancanti = cm.giudica({"Python": prove})
        self.assertIn("solo di 2 su 5", mancanti[0])
        self.assertEqual(mancanti[1:], [f"a.py:{n}: cambiando «==» in «!=» le prove passano lo stesso" for n in (1, 4, 5)])

    def test_avvio_da_riga_di_comando(self):
        cartella = Path(cm.__file__).parent
        ingresso = io.StringIO('{"hook_event_name": "PreToolUse", "tool_input": {"command": "ls"}}')
        for nome, argomenti in (("copertura_nuovi.py", []), ("copertura_totale.py", ["--hook"])):
            with mock.patch("sys.stdin", io.StringIO(ingresso.getvalue())), mock.patch("sys.argv", [nome, *argomenti]):
                with self.assertRaises(SystemExit) as uscita:
                    runpy.run_path(str(cartella / nome), run_name="__main__")
            self.assertEqual(uscita.exception.code, 0, nome)


if __name__ == "__main__":
    unittest.main()
