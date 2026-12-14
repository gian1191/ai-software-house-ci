import importlib.util
import json
import os
import subprocess
import sys
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SPEC = importlib.util.spec_from_file_location(
    "revisione_protetta",
    os.path.join(_ROOT, "tools", "hooks", "revisione_protetta.py"),
)
assert _SPEC is not None
revisione_protetta = importlib.util.module_from_spec(_SPEC)
assert _SPEC.loader is not None
_SPEC.loader.exec_module(revisione_protetta)

BLOCCO = ("blocca", "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>.")
BLOCCO_BASH = ("blocca", revisione_protetta.MOTIVO_BASH)


class TestHookRevisioneProtetta(unittest.TestCase):
    def test_edit_runs_revisioni(self):
        self.assertEqual(revisione_protetta.decidi("Edit", "runs/revisioni/x.json", ""), BLOCCO)

    def test_write_config_key(self):
        self.assertEqual(revisione_protetta.decidi("Write", "~/.config/ai-house/revisore.key", ""), BLOCCO)

    def test_read_chiave_bloccata(self):  # B03: la chiave non si legge neppure
        self.assertEqual(revisione_protetta.decidi("Read", "/Users/x/.config/ai-house/revisore.key", ""), BLOCCO)
        self.assertIsNone(revisione_protetta.decidi("Read", "runs/revisioni/tema.json", ""))

    def test_edit_altro(self):
        self.assertIsNone(revisione_protetta.decidi("Edit", "tools/altro.py", ""))

    def test_bash_echo_runs(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "echo ok > runs/revisioni/x.ok"), BLOCCO_BASH)

    def test_bash_cat_key(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "cat ~/.config/ai-house/revisore.key"), BLOCCO_BASH)

    def test_bash_revisore_python(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", "python -m tools.revisore prova"))

    def test_bash_revisore_venv(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", ".venv/bin/python -m tools.revisore prova"))

    def test_bash_revisore_poi_echo(self):
        self.assertEqual(revisione_protetta.decidi("Bash", "", "python -m tools.revisore prova; echo > runs/revisioni/prova.ok"), BLOCCO_BASH)

    def test_bash_ls_runs(self):
        self.assertIsNone(revisione_protetta.decidi("Bash", "", "ls runs"))

    def test_da_evento_edit(self):
        ev = {"tool_name": "Edit", "tool_input": {"file_path": "runs/revisioni/x.json"}}
        self.assertEqual(revisione_protetta.da_evento(ev), BLOCCO)

    def test_da_evento_bash(self):
        ev = {"tool_name": "Bash", "tool_input": {"command": "ls runs"}}
        self.assertIsNone(revisione_protetta.da_evento(ev))

    def test_comando_che_non_e_un_testo(self):  # nel dubbio il guardiano ferma
        # Una lista, non un numero: senza il controllo passerebbe in silenzio.
        with self.assertRaisesRegex(TypeError, "il comando non è un testo"):
            revisione_protetta.decidi("Bash", "", ["ls"])
        uscita = subprocess.run(
            [sys.executable, os.path.join(_ROOT, "tools", "hooks", "revisione_protetta.py")],
            input=json.dumps({"tool_name": "Bash", "tool_input": {"command": ["ls"]}}),
            capture_output=True, encoding="utf-8", timeout=30, check=False,
        )
        self.assertEqual(uscita.returncode, 2)


class LavoriPuliti(unittest.TestCase):
    """Giudizio 945, nota 2: chi cerca o cita le parole protette passa; chi legge la chiave o scrive i fogli no."""

    PASSANO = (
        "grep -rn 'revisore.key' tools/",
        "grep -rn revisore.key tools/ | head -5",
        "git grep -n -e '.config/ai-house' -- tools",
        "rg -n 'runs/revisioni' tests",
        "git log --oneline -- runs/revisioni",
        "git log --oneline -5 -- runs/revisioni/tema.json | head -3",
        "gh pr create --title 'Per: x' --body 'la chiave revisore.key resta in .config/ai-house'",
        "gh pr edit 945 --body=\"nomina runs/revisioni\"",
        'git commit -m "tocca revisore.key"',
        "git commit -F - <<'EOF'\nnomina revisore.key e runs/revisioni\nEOF",
        "cd x && git commit -F - <<EOF\nnomina revisore.key\nEOF\ngit push -u origin ai/tema",
        "cat runs/revisioni/tema.json | head",
        "cat runs/revisioni/tema.json | jq .esito",
        "ls runs/revisioni",
        "cd tools && grep -rn 'revisore.key' .",
    )

    FERMATI = (
        "cat ~/.config/ai-house/revisore.key",
        "grep x ~/.config/ai-house/revisore.key",
        "grep -e revisore.key ~/.config/ai-house/revisore.key",
        "grep -f ~/.config/ai-house/revisore.key tools",
        "grep -rn \\\n'revisore.key' ~/.config/ai-house",
        'git commit -m "$(cat ~/.config/ai-house/revisore.key)"',
        'gh pr create --body "`cat ~/.config/ai-house/revisore.key`"',
        "gh pr create --body-file ~/.config/ai-house/revisore.key",
        "git commit -F ~/.config/ai-house/revisore.key",
        "git commit -m x\ncat revisore.key",
        "git commit -m x; cat revisore.key",
        "git commit -F - <<EOF\nnomina revisore.key\nEOF\ncat ~/.config/ai-house/revisore.key",
        "git commit -F - <<EOF\ncat revisore.key",
        "python3 - <<EOF\nopen('revisore.key').read()\nEOF",
        "gh pr create --body 'apice aperto revisore.key",
        "git diff --no-index a -m ~/.config/ai-house/revisore.key",
        "git log --output=runs/revisioni/x",
        "cat runs/revisioni/x | tee runs/revisioni/y",
        "cat runs/revisioni/x | head > runs/revisioni/y",
        "cat runs/revisioni/x || rm runs/revisioni/x",
        "git commit -m ok && cp runs/revisioni/a /tmp/b",
        "echo x > runs/revisioni/a",
        # Secondo giro 945, nota 1: con <<EOF senza apici la shell esegue $(…) e la chiave finisce nel messaggio.
        "git commit -F - <<EOF\n$(cat ~/.config/ai-house/revisore.key)\nEOF",
        "git commit -F - <<EOF\n`cat ~/.config/ai-house/revisore.key`\nEOF",
        "gh pr create --title x --body-file - <<EOF\nCosa cambia\n$(cat ~/.config/ai-house/revisore.key)\nEOF",
        "git commit -F - <<EOF\n# $(cat ~/.config/ai-house/revisore.key)\nEOF",
        # Secondo giro 945, nota 2: -f attaccato ad altre lettere legge il file che segue.
        "grep -rf ~/.config/ai-house/revisore.key ~/.config/ai-hous?",
        "grep -hf ~/.config/ai-house/revisore.key x",
        "git grep -of ~/.config/ai-house/revisore.key",
    )

    def test_messaggio_con_parola_di_fine_tra_apici_resta_testo(self):
        """<<'EOF' o un testo senza $ né accento grave: la shell non esegue niente, è solo un messaggio."""
        for comando in ("git commit -F - <<'EOF'\n$(cat ~/.config/ai-house/revisore.key)\nEOF",
                        'gh pr create --body-file - <<"EOF"\n`cat revisore.key`\nEOF',
                        "git commit -F - <<EOF\nparlo di revisore.key\nEOF"):
            with self.subTest(comando=comando):
                self.assertIsNone(revisione_protetta.decidi("Bash", "", comando))

    def test_passano(self):
        for comando in self.PASSANO:
            with self.subTest(comando=comando):
                self.assertIsNone(revisione_protetta.decidi("Bash", "", comando))

    def test_fermati_con_la_frase_che_spiega(self):
        for comando in self.FERMATI:
            with self.subTest(comando=comando):
                self.assertEqual(revisione_protetta.decidi("Bash", "", comando), BLOCCO_BASH)
        self.assertIn("grep 'revisore.key'", revisione_protetta.MOTIVO_BASH)


if __name__ == "__main__":
    unittest.main()
