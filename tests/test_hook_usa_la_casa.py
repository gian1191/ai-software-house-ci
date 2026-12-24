#!/usr/bin/env python3
"""Test per tools/hooks/usa_la_casa.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import usa_la_casa
import comune
from tests.nel_recinto import serve_fuori_dal_recinto


class TestUsaLaCasa(unittest.TestCase):
    def _evento(self, tool_name, file_path="", cwd=None):
        return {
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": {"file_path": file_path} if file_path else {},
            "cwd": cwd or tempfile.gettempdir(),
        }

    def test_codice_bloccato(self):
        """Scrittura su .py fuori da cartelle escluse e non dichiarato -> blocca"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Write", "src/nuovo_file.py", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertEqual(res, ("blocca", "Il codice lo scrive la software house: dai un ordine piccolo (start_house.py --sviluppo). A mano solo il collegamento minimo, e va dichiarato in .claude/collegamento-minimo.txt (un pezzo di percorso per riga)."))

    def test_test_permesso(self):
        """File test_*.py -> permesso (None)"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Write", "tests/test_mio.py", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_hook_permesso(self):
        """File in /tools/hooks/ -> permesso"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Edit", "tools/hooks/qualcosa.py", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_runs_permesso(self):
        """File in /runs/ -> permesso"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Write", "runs/qualcosa.py", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_file_dichiarato_permesso(self):
        """File dichiarato in .claude/collegamento-minimo.txt -> permesso"""
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, ".claude"), exist_ok=True)
            with open(os.path.join(td, ".claude", "collegamento-minimo.txt"), "w", encoding="utf-8") as f:
                f.write("src/collegamenti/\n")
            evt = self._evento("Write", "src/collegamenti/mio_file.py", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_agent_chiede(self):
        """Strumento Agent -> chiede conferma"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Agent", "", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertEqual(res[0], "chiedi")
            self.assertIn("software house", res[1])

    def test_markdown_permesso(self):
        """File .md non è codice -> permesso"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Write", "docs/guida.md", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_percorso_vuoto_permesso(self):
        """Percorso vuoto -> permesso"""
        with tempfile.TemporaryDirectory() as td:
            evt = self._evento("Write", "", cwd=td)
            res = usa_la_casa.da_evento(evt)
            self.assertIsNone(res)

    def test_rispondi_blocca_codice_2(self):
        """comune.rispondi per PreToolUse con 'blocca' ritorna codice 2"""
        codice, out, err = comune.rispondi("PreToolUse", ("blocca", "motivo"))
        self.assertEqual(codice, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "motivo")



class TestPercorsiPerComponenti(unittest.TestCase):
    def test_nome_simile_a_una_cartella_non_basta(self):
        for percorso in ("/r/src/mytests/x.py", "/r/src/runs2/x.py", "/r/app/mydocs/x.py", "/r/a/tools/hooksx/y.py"):
            self.assertEqual(usa_la_casa.decidi("Write", percorso, [])[0], "blocca", percorso)

    def test_cartelle_vere_permesse_anche_con_percorso_assoluto(self):
        for percorso in ("/r/tests/a.py", "/r/tools/hooks/a.py", "/r/runs/x/a.py", "/r/docs/a.js", "/r/.claude/a.sh"):
            self.assertIsNone(usa_la_casa.decidi("Edit", percorso, []), percorso)

    def test_dichiarato_deve_essere_un_percorso_intero(self):
        self.assertIsNone(usa_la_casa.decidi("Edit", "/r/tools/colla.py", ["tools/colla.py"]))
        self.assertIsNone(usa_la_casa.decidi("Edit", "/r/orchestrator.py", ["orchestrator.py"]))
        self.assertEqual(usa_la_casa.decidi("Edit", "/r/orchestrator.py", ["a"])[0], "blocca")

    def test_vecchio_nome_task_chiede(self):
        self.assertEqual(usa_la_casa.decidi("Task", "", [])[0], "chiedi")

    def test_script_vero_esce_con_2(self):
        import json
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(usa_la_casa.__file__)), "usa_la_casa.py")], capture_output=True, text=True,
                           input=json.dumps({"hook_event_name": "PreToolUse", "cwd": "/tmp", "tool_name": "Write",
                                             "tool_input": {"file_path": "/tmp/xyz/orchestrator.py"}}))
        self.assertEqual(r.returncode, 2)


    @serve_fuori_dal_recinto("cartella")
    def test_file_fuori_dal_progetto_non_conta(self):
        with tempfile.TemporaryDirectory() as t:
            evento = {"tool_name": "Write", "cwd": t, "tool_input": {"file_path": "/private/tmp/appunti/patch.py"}}
            self.assertIsNone(usa_la_casa.da_evento(evento))
            evento["tool_input"]["file_path"] = os.path.join(t, "orchestrator.py")
            self.assertEqual(usa_la_casa.da_evento(evento)[0], "blocca")


class TestEstensioniECasaDaFuori(unittest.TestCase):
    """B57 (R2-5.10): tutte le estensioni di codice, in maiuscolo o minuscolo, e i file della casa scritti da fuori."""

    def test_estensioni_contate_come_codice(self):
        for nome in ("a.tsx", "a.jsx", "a.mjs", "a.cjs", "a.TS", "a.PY", "a.Js", "a.bash", "a.htm"):
            self.assertEqual(usa_la_casa.decidi("Write", f"/r/src/{nome}", [])[0], "blocca", nome)
        self.assertIsNone(usa_la_casa.decidi("Write", "/r/src/a.MD", []))

    def test_prova_python_fuori_da_tests_permessa(self):
        self.assertIsNone(usa_la_casa.decidi("Write", "/r/src/test_conti.py", []))
        self.assertEqual(usa_la_casa.decidi("Write", "/r/src/conti_test.py", [])[0], "blocca")

    @serve_fuori_dal_recinto("cartella")
    def test_file_della_casa_con_percorso_intero_da_un_altra_cartella(self):
        import subprocess
        with tempfile.TemporaryDirectory() as casa, tempfile.TemporaryDirectory() as altrove:
            subprocess.run(["git", "init", "-q", casa], check=True)
            percorso = os.path.join(casa, "tools", "nuova", "pezzo.py")  # la cartella non c'è ancora
            evento = {"tool_name": "Write", "cwd": altrove, "tool_input": {"file_path": percorso}}
            self.assertEqual(usa_la_casa.da_evento(evento)[0], "blocca")
            os.makedirs(os.path.join(casa, ".claude"))
            with open(os.path.join(casa, ".claude", "collegamento-minimo.txt"), "w", encoding="utf-8") as f:
                f.write("tools/nuova/pezzo.py\n")
            self.assertIsNone(usa_la_casa.da_evento(evento))


if __name__ == "__main__":
    unittest.main()
