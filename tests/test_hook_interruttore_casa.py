"""O15: un agente può leggere l'interruttore e fermare la casa, ma non riaccenderla (tools/hooks/interruttore_casa.py)."""
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).resolve().parents[1] / "tools" / "hooks" / "interruttore_casa.py"
sys.path.insert(0, str(HOOK.parent))
import interruttore_casa as h  # noqa: E402

FERMATI = (
    "echo acceso > runs/ferma-tutto.txt", "echo acceso>runs/ferma-tutto.txt", "echo acceso | tee runs/ferma-tutto.txt",
    "rm runs/ferma-tutto.txt", "rm -f runs/FERMA-TUTTO.TXT", "mv runs/ferma-tutto.txt /tmp/x", "cp /tmp/a runs/ferma-tutto.txt",
    "sed -i s/spento/acceso/ runs/ferma-tutto.txt", "cd runs && rm ferma-tutto.txt", "truncate -s0 runs/ferma-tutto.txt",
    "find runs -name ferma-tutto.txt -delete", "ls runs/ferma-tutto.txt | xargs rm", "rm $(ls runs | grep ferma-tutto)",
    "for f in runs/ferma-tutto.txt; do rm $f; done", "F=runs/ferma-tutto.txt; rm $F", "P=ferma; rm runs/$P-tutto.txt",
    "rm runs/ferma*", "rm runs/*.txt", "cd runs; rm f*", "rm runs/ferma{-,_}tutto.txt", "rm runs/fer''ma-tut\\to.txt",
    "rm runs/ferma-\\\ntutto.txt", "cat x > runs/ferma-tutto.txt", "bash -c 'echo acceso > runs/ferma-tutto.txt'",
    "ln -sf /tmp/acceso runs/ferma-tutto.txt", "python -m tools.ferma_tutto riaccendi --conferma RIACCENDI",
    "env -u CLAUDECODE python -m tools.ferma_tutto riaccendi --conferma RIACCENDI",
    "python -m tools.ferma_tutto $(echo riaccendi)", "A=riaccendi; python -m tools.ferma_tutto $A --conferma X",
    "python3 -c 'from tools import ferma_tutto as f; f._scrivi(f.RUNS, \"acceso\")'",
    "curl -H 'X-Ufficio: 1' -d '{\"azione\":\"riaccendi\"}' http://127.0.0.1:8765/api/ferma-tutto",
    "git -c alias.x='!rm runs/ferma-tutto.txt' x", "rm -rf runs", "mv runs vecchi",
    "rm -rf /tmp/../home/u/Ai-Software-House/runs", "rm -rf /tmp/$X/runs", "mv /private/tmp/../../casa/runs /tmp/r",
    "mv ~/Ai-Software-House/runs/ /tmp/r",
    # trovati dal controllore: git, gh e rg sanno scrivere un file, e la parola può essere montata a pezzi
    "git log -1 --format=tformat:acceso --output=runs/ferma-tutto.txt", "git  log --output runs/ferma-tutto.txt",
    "git log --outp=runs/ferma-tutto.txt", "O=output; git log --$O=runs/ferma-tutto.txt", "git diff -o runs/ferma-tutto.txt",
    "git archive -o runs/ferma-tutto.txt HEAD", "git bundle create runs/ferma-tutto.txt HEAD", "git config -f runs/ferma-tutto.txt a.b c",
    "git format-patch --output runs/ferma-tutto.txt", "git grep --no-index -Orm spento runs/ferma-tutto.txt",
    "git -C runs log --output=ferma-tutto.txt", "gh run download 1 -D runs/ferma-tutto.txt",
    "gh release download -O runs/ferma-tutto.txt", "gh api http://127.0.0.1:3002/api/ferma-tutto -f azione=riaccendi",
    "rg --pre rm x runs/ferma-tutto.txt",
    "P=riac C=RIAC; env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT python -m tools.ferma_tutto ${P}cendi --conferma ${C}CENDI",
    "python -m tools.ferma_tutto $A", "python -mtools.ferma_tutto $A", "python tools/ferma_tutto.py ${A}cendi",
    "python -m tools.ferma_tutto ria''cc$B", "T=tools.ferma_; python -m ${T}tutto ${P}cendi --conferma ${C}CENDI",
    "A=tutto; curl -H 'X-Ufficio: 1' -d @x http://127.0.0.1:3002/api/ferma-$A",
    "printf 'riac%s' cendi | xargs python -m tools.ferma_tutto", "python tools/ferma_tutt?.py riaccendi",
    "curl -XPOST -H 'X-Ufficio: 1' -d @/tmp/c http://127.0.0.1:3002/api/ferm%61-tutto",
    "sudo rm -rf ./runs", "cat runs/ferma-tutto.txt; echo acceso > runs/ferma-tutto.txt",
)
PASSANO = (
    "", "ls", "cat runs/ferma-tutto.txt", "cat runs/ferma-tutto.txt 2>/dev/null", "ls -l runs/ferma-tutto.txt 2>&1 | head -1",
    "grep -c acceso runs/ferma-tutto.txt", "python -m tools.ferma_tutto ferma", "python -m tools.ferma_tutto stato",
    "python -m unittest tests.test_ferma_tutto", "git add tools/ferma_tutto.py", "git diff tools/ferma_tutto.py",
    ".venv/bin/python -m tools.ferma_tutto ferma 2>&1 | tail -1", "python -m tools.ferma_tutto", "grep -o acceso runs/ferma-tutto.txt",
    "cat $HOME/Ai-Software-House/runs/ferma-tutto.txt", "gh pr create --title x --body 'legge runs/ferma-tutto.txt'",
    "gh api repos/a/b/pulls -f body='legge runs/ferma-tutto.txt'", "python -m mypy tools/ferma_tutto.py tools/rilancio.py",
    "git commit -m 'Per: ferma-tutto si riaccende'",
    "rm runs/prova.log", "rm -rf /tmp/prova/runs", "rm build/*", "cat runs/*.txt", "ls runs/ferma*", "echo ciao > /tmp/x",
)


class Comandi(unittest.TestCase):
    def test_chi_prova_a_riaccendere_e_fermato(self):
        for comando in FERMATI:
            self.assertEqual((h.decidi(comando) or ("passa",))[0], "blocca", comando)

    def test_leggere_fermare_e_il_resto_passano(self):
        for comando in PASSANO:
            self.assertIsNone(h.decidi(comando), comando)


class File(unittest.TestCase):
    def test_edit_e_write(self):
        with tempfile.TemporaryDirectory() as cartella:
            collegamento = os.path.join(cartella, "innocuo.txt")
            os.symlink(os.path.join(cartella, "ferma-tutto.txt"), collegamento)
            for campo, percorso in (("file_path", "/casa/runs/ferma-tutto.txt"), ("file_path", "runs/Ferma-Tutto.txt"),
                                    ("notebook_path", "runs/ferma-tutto.txt"), ("file_path", collegamento)):
                self.assertEqual(h.da_evento({"tool_input": {campo: percorso}})[0], "blocca", percorso)
        self.assertIsNone(h.da_evento({"tool_input": {"file_path": "tools/ferma_tutto.py"}}))


class ComeProcesso(unittest.TestCase):
    def lancia(self, testo):
        return subprocess.run([sys.executable, str(HOOK)], input=testo, capture_output=True, text=True, timeout=30, check=False)

    def test_risposte(self):
        r = self.lancia(json.dumps({"hook_event_name": "PreToolUse", "tool_input": {"command": FERMATI[0]}}))
        self.assertEqual(r.returncode, 2)
        self.assertIn("solo Titolare", r.stderr)
        self.assertEqual(self.lancia(json.dumps({"tool_input": {"command": "ls"}})).returncode, 0)

    def test_nel_dubbio_ferma(self):
        self.assertEqual(self.lancia("non è json").returncode, 2)

    def test_parte_come_guardiano_che_nel_dubbio_ferma(self):
        with mock.patch.object(h.comune, "esegui") as esegui:
            runpy.run_path(str(HOOK), run_name="__main__")
        self.assertEqual(esegui.call_args.kwargs, {"nel_dubbio": "blocca"})


if __name__ == "__main__":
    unittest.main()
