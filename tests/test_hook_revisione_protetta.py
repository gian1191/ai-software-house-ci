import importlib.util
import json
import os
import subprocess
import sys
import time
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


FOGLIO = "runs/revisioni/tema.json"
CHIAVE = "~/.config/ai-house/revisore.key"
LEGGE = f"cat {CHIAVE}"


class TestiIncollati(unittest.TestCase):
    """K95b: dove comincia e dove finisce un testo incollato lo decide la shell, e il guardiano legge come lei."""

    def fermi(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertEqual(revisione_protetta.decidi("Bash", "", comando), BLOCCO_BASH)

    def liberi(self, *comandi):
        for comando in comandi:
            with self.subTest(comando=comando):
                self.assertIsNone(revisione_protetta.decidi("Bash", "", comando))

    def test_inizio_finto_in_un_commento(self):
        self.fermi(f"# ; git commit -F - <<'EOF'\n{LEGGE}\nEOF", f"echo ok # git tag -F - <<EOF\n{LEGGE}\nEOF",
                   f"# ; git commit -F - <<'X'\ngit commit -F - <<EOF\n$({LEGGE})\nEOF\nX")

    def test_inizio_finto_fra_apici(self):
        self.fermi(f"echo 'uno\ngit commit -F - <<EOF\ndue'\n{LEGGE}\nEOF", f'echo "uno; git tag <<EOF"\n{LEGGE}\nEOF',
                   f"git commit -m \"; git tag <<'X'\"\n{LEGGE}\nX")

    def test_inizio_finto_in_un_conto_o_dietro_una_barra(self):
        self.fermi(f"git commit -m $((1<<EOF))\n{LEGGE}\nEOF", f"git commit -m x$[1<<EOF]\n{LEGGE}\nEOF",
                   f"git commit -F - \\<<EOF\n{LEGGE}\nEOF", f"git commit -F - <<<EOF\n{LEGGE}\nEOF")

    def test_la_riga_di_fine_e_quella_della_shell(self):
        self.fermi(f"git commit -F - <<EOF-1\nx\nEOF-1\n{LEGGE}\nEOF", f"git commit -F - <<E'OF'\nx\nEOF\n{LEGGE}\nE",
                   f"git commit -F - <<'EOF'\nx\n EOF\ngit commit -F - <<'Y'\nEOF\n{LEGGE}\nY",
                   f"python3 - <<EOF\nEO\\\nF\ngrep 'a\nEOF\nless -m {CHIAVE}\n# '",  # dash e ksh
                   f"git commit -F - <<'EOF'\n  EOF\ngit tag <<'Y'\nEOF\necho x > {FOGLIO}\nY")

    def test_quello_che_la_shell_esegue_nel_testo(self):
        # il primo apostrofo gira gli apici: letto così com'è, il comando sembra il testo cercato da grep
        self.fermi(f"git commit -F - <<EOF\n'\n$(echo ' ;grep ' ; {LEGGE})\n'\nEOF",
                   f"git commit -F - <<EOF\n'\n`echo ' ;grep ' ; {LEGGE}`\n'\nEOF",
                   f"git commit -F - <<EOF\n${{X:-$({LEGGE})}}\nEOF",
                   f"# ; git commit -F - <<'X'\ngit commit -F - <<EOF\n`{LEGGE}`\nEOF\nX")
        self.liberi(f"git commit -F - <<'EOF'\n$({LEGGE})\nEOF", f"git commit -F - <<\"EOF\"\n`{LEGGE}`\nEOF",
                    "git commit -F - <<EOF\nl'uno nomina revisore.key\nEOF\ngit push origin ai/x")

    def test_il_testo_vale_solo_come_messaggio(self):
        """Il testo non è testo se lo legge un altro programma o se diventa il nome di un file."""
        self.fermi("python3 - \"; git commit \" <<'EOF'\nopen('revisore.key')\nEOF",
                   "git commit -m \"$(python3 - <<'EOF'\nopen('revisore.key')\nEOF\n)\"",
                   f"git commit -F \"$(cat <<'EOF'\n{FOGLIO}\nEOF\n)\"",
                   f"gh release create v1 \"$(cat <<'EOF'\n{FOGLIO}\nEOF\n)\"",
                   f"git commit -m $(cat <<'EOF'\nx -F {FOGLIO}\nEOF\n)",
                   f"git commit -m x > \"$(cat <<'EOF'\n{FOGLIO}\nEOF\n)\"",
                   f"echo x > \"a; git commit $(cat <<'EOF'\n/../{FOGLIO}\nEOF\n)\"",
                   f"python3 x.py --title \"; git commit $(cat <<'EOF'\n{FOGLIO}\nEOF\n)\"",
                   f"gh pr create --body-file - <<'EOF' \\\n| sh\n{LEGGE}\nEOF",
                   f"git() {{ sh; }}; git commit -F - <<'EOF'\n{LEGGE}\nEOF",
                   f"alias git=sh\ngit commit -F - <<'EOF'\n{LEGGE}\nEOF")

    def test_una_nota_di_tutti_i_giorni_resta_libera(self):
        nota = "Per: l'ordine (K95b)\n\nNomina `runs/revisioni` e revisore.key, 100% «testo»; costa 5$."
        self.liberi(*(forma.replace("@", nota) for forma in (
            "git commit -F - <<'EOF'\n@\nEOF\ngit push -u origin ai/x",
            "git add -A && git commit -q -m \"$(cat <<'EOF'\n@\nEOF\n)\" && git push origin ai/x",
            "git commit -am \"$(cat <<'EOF'\n@\nEOF\n)\" # ultimo",
            "gh pr create --draft --title 'Per: x' --body \"$(cat <<'EOF'\n@\nEOF\n)\"",
            "gh pr edit 5 -t x -b \"$(cat - <<-'EOF'\n@\n\tEOF\n)\"",
            "gh pr edit 5 --body=\"$(cat <<'EOF'\n@\nEOF\n)\"",
            "gh issue comment 5 --body-file - <<'FINE'\n@\nFINE")))
        self.liberi("git commit -m 'nomina revisore.key' > /tmp/log 2>&1", "grep -n $'a\\tb' x; grep 'revisore.key' tools",
                    "git commit -m 'nomina revisore.key' &> /tmp/log",
                    "gh pr edit $N --base \"$B\" --body 'nomina revisore.key'", "git commit -m $X; git commit -m 'revisore.key'",
                    "git commit -m 'nomina revisore.key' --author $CHI .",
                    "echo $'a' \"$(ls)\" ; git commit -m 'nomina revisore.key'")

    def test_dentro_un_comando_le_shell_finiscono_il_testo_in_punti_diversi(self):
        def nota(testo):
            return f"git commit -m \"$(cat <<'EOF'\n{testo}\nEOF\n)\""
        self.fermi(nota(f"EOF$({LEGGE})"), nota(f"EO\\\nF\n{LEGGE}"),  # bash nuovo; bash 3.2, quello del Mac
                   nota(f":) $({LEGGE})"), nota(f"1) uno\n`{LEGGE}`"), nota(f"# (\n:) `{LEGGE}`"), nota(f"# ' (\n' ) `{LEGGE}`"),
                   nota(":) `") + f" -m 'a`\"' -m '; {LEGGE} #'", nota(f":)\"\n{LEGGE}"),
                   f"git tag $(cat <<'EOF'\n:) '\nEOF\n) ; git commit -m '\n{LEGGE}\n'")
        self.liberi(nota("1) nomina revisore.key\n2) l'altro"), nota("nomina revisore.key\n1) usa `ls`"))

    def test_un_commento_o_un_segno_non_nasconde_il_comando_dopo(self):
        self.fermi(f"git commit # -m '\n{LEGGE}\n#'", f"echo $'\\'' '; git commit -m '; {LEGGE}; echo \\'",
                   f"echo $'\\''\ngit commit -F - <<'X'\nrevisore.key\n'`{LEGGE}`'\nX\n#'",
                   "cat ';' grep revisore.key", f"git commit -m x\n\nless -m {CHIAVE}",
                   f"gh release create v1 --notes 2>&1 --title {CHIAVE}", f"git commit -m x &> f less -m {CHIAVE}",
                   f"gh release create v1 --notes {{f}}>x {CHIAVE}",
                   f"git commit -m 'revisore.key'\n# ; git tag <<'X'\ngh release create v1 --notes {{f}}>x {CHIAVE}\nX",
                   f"gh release create v1 --notes $X --title {CHIAVE}",
                   f"git commit -m x\\\\\n<f less -m {CHIAVE}",
                   "git commit -m 'revisore.key'\n# ; git tag <<'X'\necho $(cat ~/.config/ai-hou''se/revisore.k''ey)\nX",
                   "git commit -m 'revisore.key'\n# ; git tag <<'X'\ncat ~/.config/ai-hou\\\nse/revisore.k\\\ney\nX")

    def test_nel_dubbio_si_ferma(self):
        self.fermi("git commit -m 'nomina revisore.key'; cat <<EOF",  # il testo non arriva
                   "git commit -m 'nomina revisore.key' $(ls", "git commit -m 'nomina revisore.key' <<.tolto.",
                   "git commit -m 'nomina revisore.key' x[1<<2]=3", "git commit {# -m 'nomina revisore.key'",
                   "git commit -m 'nomina revisore.key " + "x" * revisione_protetta.TETTO + "'")

        self.assertIsNone(revisione_protetta._comandi_della_shell("echo 'a"))
        self.assertFalse(revisione_protetta._solo_testo("git commit -m 'revisore.key", set(), sys.modules["tools.hooks.main_protetto"]))

    def test_un_testo_lunghissimo_si_giudica_in_fretta(self):
        for riempi in ("riga (con `segni`) e l'uno\n", ")", "`", "\\\n", "$(", "'"):
            comando = "git commit -F - <<'EOF'\nrevisore.key\n" + riempi * (90_000 // len(riempi)) + "\nEOF"
            with self.subTest(riempi=riempi):
                inizio = time.process_time()
                revisione_protetta.decidi("Bash", "", comando)
                self.assertLess(time.process_time() - inizio, 5)  # l'orologio del guardiano è di 8 secondi


if __name__ == "__main__":
    unittest.main()
