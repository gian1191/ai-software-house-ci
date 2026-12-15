"""Il controllo di copertura al 100% su piccoli progetti finti: Python, JavaScript, shell e un linguaggio inventato."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_totale as ct  # noqa: E402

PY = "def doppio(x):\n    if x:\n        return x * 2\n    return 0\n\n\nif __name__ == '__main__':\n    doppio(1)\n"
PY_PROVA = ("import sys, unittest\nsys.path.insert(0, 'src')\nimport calcolo\n\n\nclass T(unittest.TestCase):\n"
            "    def test_a(self):\n        self.assertEqual(calcolo.doppio(2), 4)\n")
PY_ZERO = "    def test_b(self):\n        self.assertEqual(calcolo.doppio(0), 0)\n"
JS = "exports.segno = (x) => {\n  if (x < 0) {\n    return -1;\n  }\n  return 1;\n};\n"
JS_PROVA = ("const test = require('node:test');\nconst assert = require('node:assert');\n"
            "const { segno } = require('../src/segno.js');\ntest('segno', () => { assert.equal(segno(2), 1);{altro} });\n")
SH = """#!/usr/bin/env bash
set -euo pipefail
saluta() {
  echo "ciao $1"
}
case "${1:-}" in
  tutti)
    saluta "a" ;;
  *) saluta \\
       "b" ;;
esac
cat <<FINE
testo
FINE
x=$(
  echo y
)
"""
# un «linguaggio nuovo»: lo strumento di copertura è un finto che scrive il rapporto lcov
MISURA = ("import sys\nfrom pathlib import Path\nvolte = sys.argv[1]\n"
          "Path('rapporto.info').write_text(f'SF:app.zig\\nDA:1,{volte}\\nend_of_record\\n')\n")


class Progetti(unittest.TestCase):
    def progetto(self, file):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        for nome, testo in file.items():
            percorso = radice / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=radice, check=True)
        return radice

    def controlla(self, file):
        radice = self.progetto(file)
        pulito = {k: v for k, v in os.environ.items() if not k.startswith(("COVERAGE", "NODE_TEST", "BASH_ENV"))}
        with mock.patch.dict(os.environ, pulito, clear=True), redirect_stdout(io.StringIO()):
            return ct.controlla(radice)

    def test_progetto_vuoto(self):
        self.assertEqual(self.controlla({"README.md": "x", "LICENSE": "y"}), (0, []))

    def test_python(self):
        mezzo = {"src/calcolo.py": PY, "tests/test_a.py": PY_PROVA}
        codice, mancanti = self.controlla(mezzo)
        self.assertEqual(codice, ct.SOTTO)
        self.assertTrue(any("calcolo.py" in m for m in mancanti), mancanti)
        self.assertEqual(self.controlla({**mezzo, "tests/test_a.py": PY_PROVA + PY_ZERO}), (0, []))

    def test_python_file_mai_importato_e_pragma(self):
        codice, mancanti = self.controlla({"src/calcolo.py": PY, "pacco/solo.py": "y = 1  # pragma: no cover\n",
                                           "tests/test_a.py": PY_PROVA + PY_ZERO})
        self.assertEqual(codice, ct.SOTTO)
        self.assertTrue(any("solo.py" in m for m in mancanti), mancanti)

    def test_python_senza_prove_o_rosse(self):
        self.assertEqual(self.controlla({"a.py": "x = 1\n"})[0], ct.SOTTO)
        self.assertEqual(self.controlla({"tests/test_a.py": "raise ValueError\n", "a.py": "x = 1\n"})[0], ct.ROSSO)

    @unittest.skipUnless(shutil.which("node"), "serve node")
    def test_javascript(self):
        file = {"src/segno.js": JS, "tests/segno.test.js": JS_PROVA.replace("{altro}", "")}
        codice, mancanti = self.controlla(file)
        self.assertEqual(codice, ct.SOTTO)
        self.assertIn("src/segno.js: righe non eseguite", mancanti[0])
        file["tests/segno.test.js"] = JS_PROVA.replace("{altro}", " assert.equal(segno(-2), -1);")
        self.assertEqual(self.controlla({**file, "vite.config.js": "x"}), (0, []))
        self.assertIn("nessuna prova lo misura", self.controlla({**file, "src/altro.js": "let a = 1;\n"})[1][0])
        self.assertEqual(self.controlla({**file, "tests/rotta.test.js": "throw new Error('no');\n"})[0], ct.ROSSO)

    def test_shell(self):
        file = {"bin/ciao.sh": SH, "tests/ciao.test.sh": "bash bin/ciao.sh\n"}
        codice, mancanti = self.controlla(file)
        self.assertEqual(codice, ct.SOTTO)
        self.assertEqual([m.split(":")[1] for m in mancanti], ["8"])
        file["tests/ciao.test.sh"] += "cd bin && bash ../bin/ciao.sh tutti\n"
        self.assertEqual(self.controlla(file), (0, []))
        self.assertEqual(self.controlla({**file, "tests/no.test.sh": "exit 1\n"})[0], ct.ROSSO)

    def test_prova_mai_lanciata(self):
        """B57 (R2-5.6): un file che sembra una prova ma che nessun comando lancia non sfugge alla regola."""
        for nome, giusto in (("src/test/aiuto.js", "*.test.js"), ("src/ScontoTest.js", "*.test.js"),
                             ("spec/passi.sh", "*.test.sh"), ("__tests__/conti.mjs", "*.test.mjs")):
            codice, mancanti = self.controlla({nome: "let a = 1;\n"})
            self.assertEqual(codice, ct.SOTTO, nome)
            self.assertEqual(mancanti, [f"{nome}: prova mai lanciata: rinominala {giusto} oppure spostala"])
        # le prove che si lanciano davvero, e gli aiuti Python in tests/, restano come prima
        prova = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(1)\n"
        self.assertEqual(self.controlla({"tests/aiuto.py": "x = 1\n", "tests/test_a.py": prova}), (0, []))

    @unittest.skipUnless(shutil.which("node"), "serve node")
    def test_aiuto_caricato_dalle_prove(self):
        """B57, controllore: un file di aiuto che una prova lanciata carica davvero non è una «prova mai lanciata»,
        anche in una cartella test/ (che node toglie dal suo rapporto). Uno che nessuno carica resta segnalato."""
        prova = ("const test = require('node:test');\nconst assert = require('node:assert');\n"
                 "const { due } = require('./aiuto.js');\nconst { tre } = require('../test/aiuto.js');\n"
                 "test('conti', () => { assert.equal(due() + tre(), 5); });\n")
        file = {"tests/conti.test.js": prova, "tests/aiuto.js": "exports.due = () => 2;\n",
                "test/aiuto.js": "exports.tre = () => 3;\n", "tests/aiuto.sh": "saluto=ciao\n",
                "tests/ciao.test.sh": 'source tests/aiuto.sh\ntest "$saluto" = ciao\n'}
        self.assertEqual(self.controlla(file), (0, []))
        codice, mancanti = self.controlla({**file, "tests/mai.js": "let a = 1;\n", "spec/mai.sh": "a=1\n"})
        self.assertEqual(codice, ct.SOTTO)
        self.assertEqual(sorted(mancanti), ["spec/mai.sh: prova mai lanciata: rinominala *.test.sh oppure spostala",
                                            "tests/mai.js: prova mai lanciata: rinominala *.test.js oppure spostala"])

    def test_caricati_da_node(self):
        """Il registro grezzo di V8: contano solo i file del progetto; un file rotto non ferma niente."""
        with tempfile.TemporaryDirectory() as cartella:
            registro, radice = Path(cartella) / "v8", Path(cartella) / "progetto"
            self.assertEqual(ct.caricati_da_node(registro, radice), set())
            registro.mkdir()
            (registro / "rotto.json").write_text("{", encoding="utf-8")
            voci = [{"url": (radice / "test" / "a%20b.js").as_uri()}, {"url": "node:internal/main"},
                    {"url": (Path(cartella) / "fuori.js").as_uri()}]
            (registro / "buono.json").write_text(json.dumps({"result": voci}), encoding="utf-8")
            self.assertEqual(ct.caricati_da_node(registro, radice), {"test/a%20b.js"})

    def test_linguaggio_nuovo(self):
        base = {"app.zig": "x\n", "misura.py": "", "tests/t.zig": "y\n"}
        codice, mancanti = self.controlla(base)
        self.assertTrue(any("linguaggio .zig senza misura" in m for m in mancanti), mancanti)

        def dichiara(volte, **altro):
            voce = {"estensioni": [".zig"], "comando": f"{sys.executable} tests/misura.py {volte}",
                    "lcov": "rapporto.info", **altro}
            return {"app.zig": "x\n", "tests/misura.py": MISURA, "copertura.json": json.dumps({"misure": [voce]})}

        self.assertEqual(self.controlla(dichiara(1, prepara=f"{sys.executable} -V")), (0, []))
        self.assertEqual(self.controlla(dichiara(0))[1], ["app.zig: righe non eseguite 1"])
        self.assertEqual(self.controlla(dichiara(1, comando="comando-che-non-esiste"))[0], ct.ROSSO)
        self.assertIn("non ha scritto", self.controlla(dichiara(1, comando=f"{sys.executable} -V"))[1][0])
        self.assertIn("dentro il progetto", self.controlla(dichiara(1, lcov="../fuori.info"))[1][0])
        self.assertIn("non valido", self.controlla({"copertura.json": "{}"})[1][0])
        self.assertIn("non valido", self.controlla({"copertura.json": json.dumps(
            {"misure": [{"estensioni": [".z"], "comando": " ", "lcov": "a"}]})})[1][0])

    def test_vie_di_fuga_e_tipi(self):
        radice = self.progetto({"p.html": "<script>alert(1)</script>", "c.js": "/* node:coverage disable */\n",
                                "q.html": "<script src='x.js'></script><script type='application/json'>{}</script>",
                                "avvia": "#!/usr/bin/env bash\n", "altro": "#!/usr/bin/env python3\n"})
        tipi = {n: ct.tipo(radice, n) for n in ct.file_del_progetto(radice)}
        self.assertEqual((tipi["avvia"], tipi["altro"]), (".sh", "(script senza estensione)"))
        self.assertEqual([p.split(":")[0] for p in ct.vie_di_fuga(radice, tipi)], ["c.js", "p.html"])

    def test_senza_git_e_senza_node(self):
        radice = self.progetto({"a.py": ""})
        shutil.rmtree(radice / ".git")
        self.assertEqual(ct.file_del_progetto(radice), ["a.py"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ct.prova_js(radice, ["t.test.js"], [], radice, {"PATH": ""}), (False, []))

    def test_node_parte_senza_la_memoria_dei_programmi_gia_letti(self):
        # G14: i due lanci di Node (prove con copertura e mutazioni) non usano la memoria della cartella provvisoria.
        radice = self.progetto({"src/a.js": "module.exports = 1;\n", "tests/a.test.js": "require('../src/a.js');\n"})
        ambienti = []

        def finto(argv, **opzioni):
            ambienti.append((Path(argv[0]).name, opzioni.get("env")))
            return subprocess.CompletedProcess(argv, 0, "", "")

        def mutazioni_finte(radice, linguaggi, comandi, prepara, ambiente):
            ambienti.extend((Path(c[0]).name, ambiente) for c in comandi if Path(c[0]).name == "node")
            return []

        # G44: l'interruttore a «0», così la prova non conta su quello che il computer ha già acceso (il Mac sì).
        voci = {"NODE_COMPILE_CACHE": "/tmp/memoria-avvelenata", "NODE_DISABLE_COMPILE_CACHE": "0",
                "PATH": os.environ.get("PATH", "")}
        with mock.patch.dict(os.environ, voci), mock.patch.object(ct.subprocess, "run", side_effect=finto), \
                mock.patch.object(ct.shutil, "which", return_value="/bin/node"), \
                mock.patch.object(ct, "file_del_progetto", return_value=["src/a.js", "tests/a.test.js"]), \
                mock.patch.object(ct, "scoperte_lcov", return_value=[]), \
                mock.patch.object(ct.copertura_shell, "eseguite", return_value=set()), \
                mock.patch.object(ct.copertura_mutazioni, "verifica", side_effect=mutazioni_finte), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(ct.controlla(radice, con_mutazioni=True), (0, []))
        self.assertEqual([nome for nome, _ in ambienti], ["node", "node"])
        for _, env in ambienti:
            self.assertEqual(env.get("NODE_DISABLE_COMPILE_CACHE"), "1")
            self.assertFalse("NODE_COMPILE_CACHE" in env, "Node riceve ancora la memoria della cartella provvisoria")

    def test_copia_dentro_un_progetto_si_carica_da_sola(self):
        # G14: la copia in un progetto (tools/copertura_totale.py) non ha accanto tools/ambiente_pulito.py della casa:
        # parte lo stesso, e la cartella sopra (quella del progetto) non viene mai letta come codice.
        # G44: e protegge da sola, senza contare su chi la lancia (toglie la memoria, mette l'interruttore, su una copia).
        casa = Path(__file__).resolve().parents[1] / "tools" / "hooks"
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / "tools"
            cartella.mkdir()
            for nome in ("copertura_totale.py", "copertura_shell.py", "copertura_mutazioni.py"):
                shutil.copyfile(casa / nome, cartella / nome)
            (Path(d) / "ambiente_pulito.py").write_text("raise SystemExit('letto il codice del progetto')\n")
            sonda = (f"import runpy; m = runpy.run_path({str(cartella / 'copertura_totale.py')!r}); "
                     "e = {'NODE_COMPILE_CACHE': 'a', 'NODE_DISABLE_COMPILE_CACHE': '0', 'B': 'b'}; "
                     "print(sorted(m['per_node'](e).items())); print(sorted(e.items()))")
            uscita = subprocess.run([sys.executable, "-c", sonda], cwd=d, capture_output=True, text=True, check=False)
        self.assertNotIn("letto il codice del progetto", uscita.stdout + uscita.stderr)
        self.assertEqual(uscita.stdout.splitlines(), [
            "[('B', 'b'), ('NODE_DISABLE_COMPILE_CACHE', '1')]",
            "[('B', 'b'), ('NODE_COMPILE_CACHE', 'a'), ('NODE_DISABLE_COMPILE_CACHE', '0')]"], uscita.stderr)
        with tempfile.TemporaryDirectory() as d:
            for posto in ("tools/copertura_totale.py", "tools/hooks/copertura_totale.py"):  # copia; casa senza il file
                with mock.patch.object(ct, "__file__", str(Path(d) / posto)):
                    self.assertIs(ct._funzione_per_node(), ct._per_node_della_copia, posto)
        e = {"NODE_COMPILE_CACHE": "a", "NODE_DISABLE_COMPILE_CACHE": "0", "B": "b"}
        self.assertEqual(ct._per_node_della_copia(e), {"B": "b", "NODE_DISABLE_COMPILE_CACHE": "1"})
        self.assertEqual(e, {"NODE_COMPILE_CACHE": "a", "NODE_DISABLE_COMPILE_CACHE": "0", "B": "b"})
        self.assertIsNot(ct.per_node, ct._per_node_della_copia)  # nella casa la funzione vera
        self.assertEqual(ct.per_node.__module__, "ambiente_pulito_della_casa")

    def test_messaggi(self):
        for esito, atteso in (((0, []), "ok"), ((ct.ROSSO, []), "FAIL: almeno"), ((ct.SOTTO, ["x"] * 31), "e altre 1")):
            with mock.patch.object(ct, "controlla", return_value=esito), redirect_stdout(io.StringIO()) as uscita:
                self.assertEqual(ct.main([]), esito[0])
            self.assertIn(atteso, uscita.getvalue())

    def test_hook_del_progetto_ferma_il_push(self):
        push = json.dumps({"tool_input": {"command": "git -C . push origin main"}})
        with mock.patch.object(ct, "controlla", return_value=(ct.SOTTO, ["a.py"])) as controllo:
            self.assertEqual(ct.hook(json.dumps({"tool_input": {"command": "git status"}}), Path(".")), (0, ""))
            self.assertEqual(ct.hook("non è json", Path(".")), (0, ""))
            controllo.assert_not_called()
            with mock.patch("sys.stdin", io.StringIO(push)), redirect_stderr(io.StringIO()) as errore:
                self.assertEqual(ct.main(["--hook"]), 2)
            self.assertIn("a.py", errore.getvalue())
        with mock.patch.object(ct, "controlla", return_value=(0, [])):
            with mock.patch("sys.stdin", io.StringIO(push)):
                self.assertEqual(ct.main(["--hook"]), 0)
