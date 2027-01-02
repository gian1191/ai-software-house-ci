"""Il guardiano che non lascia spegnere le protezioni (regola di Titolare del 29/12/2026)."""
# prova-di-regola
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.rapporto_tempi import controlla_il_tempo
from tools.hooks import protezioni_accese as p

RADICE = Path(__file__).resolve().parents[1]
GUARDIANO = RADICE / "tools" / "hooks" / "protezioni_accese.py"


def bash(comando, fuori=False):
    dati = {"command": comando}
    if fuori:
        dati["dangerouslyDisableSandbox"] = True
    return p.da_evento({"tool_name": "Bash", "tool_input": dati})


class ComandiTest(unittest.TestCase):
    def test_ferma_chi_spegne_guardiani_permessi_coda_e_rm_guard(self):
        for comando in (
                "PATH=/usr/bin:$PATH git status",
                "export PATH=/usr/bin:$PATH",
                "export PATH='/bin:/usr/bin'",
                "env PATH=/usr/local/bin:$PATH rm -rf x",
                "ls ~/.claude/rm-guard",
                "LOAD_GUARD_OFF=1 python3 -m tools.prove_di_regola",
                "export LOAD_GUARD_OFF=1",
                "python3 -c 'import os; os.environ[\"LOAD_GUARD_OFF\"]=\"1\"'",
                "echo '{\"disableAllHooks\": true}' > ~/.claude/settings.json",
                "claude --dangerously-skip-permissions -p ciao",
                "claude --permission-mode bypassPermissions",
                "sed -i 's/a/b/' .claude/settings.json",
                "cp /tmp/x .claude/settings.local.json",
                "jq 'del(.hooks)' .claude/settings.json | tee .claude/settings.json",
        ):
            with self.subTest(comando=comando):
                risposta = bash(comando)
                self.assertEqual(risposta[0], "blocca")
                self.assertIn("chiedi a Titolare", risposta[1])

    def test_lascia_passare_i_comandi_di_tutti_i_giorni(self):
        for comando in (
                "git status",
                "PATH=/tmp/finto:$PATH python3 -m unittest tests.test_x",
                "PYTHONPATH=/usr/bin python3 x.py",
                "env MANPATH=/usr/bin man ls",
                "grep -n LOAD_GUARD_OFF tools/load_guard.py",
                "cat ~/.claude/settings.json",
                "git diff origin/sviluppo -- .claude/settings.json",
                "python3 -m tools.prove_di_regola 2>&1 | tail -20",
        ):
            with self.subTest(comando=comando):
                self.assertIsNone(bash(comando))


class ComandiScrittiInCodiceTest(unittest.TestCase):
    """K102: il comando vale come lo riceve la shell, non solo com'è scritto. Qui si giudica solo il testo."""

    def test_ferma_lo_stesso_comando_scritto_in_un_altro_modo(self):
        for comando in (
                r"env $'LOAD_GUARD_OF\u0046=1' python3 x.py",
                r"env $'LOAD_GUARD_OF\106=1' python3 x.py",
                r"env $'LOAD\_GUARD\_OFF=1' python3 x.py",
                r"claude --dangerously-skip-$'\u0070'ermissions -p ciao",
                r"claude --dangerously-skip-$'\U70'ermissions",
                r"claude --dangerously-skip-$'\x70\0resto'ermissions",
                'env LOAD_"GUARD"_OFF=1 python3 x.py',
                "env LOAD_GUA\\\nRD_OFF=1 python3 x.py",
                'export "PATH"="/usr"/bin:$PATH',
                r"export PATH=\/usr/bin:$PATH",
                r"bash -c $'true\nPATH=/us\x72/bin:$PATH git status'",
                r"bash -c $'true\cJPATH=/us\x72/bin:$PATH git status'",
                "export PATH=/USR/BIN:$PATH",
                r"ls ~/.claude/rm-$'\x67'uard",
                r"cp x .claude/$'\x73'ettings.json",
                r"cp x .claude/$'\cIsettings.json' .claude/settings\.json",
                "cp x '.claude'/settings.json",
                "cp x .CLAUDE/Settings.json",
                "cp x .claude/\u017fettings.json",
                "cp x .claude/./settings.json",
                r"""bash -c "bash -c 'cp x .claude/settings\\.json'" """,
                r"bash -c cp\$IFS\.claude/settings\\.json",
                r"eval cp x '.claude/settings\.json'",
                r"eval cp x '.claude/settings\.json'; true",
                "# l'ora\ncp x .claude/settings\\.json",
                "cat <<E\nl'ora\nE\ncp x .claude/settings\\.json",
                r"""python3 -c 'import os; os.environ["LOAD_GUARD_OF\x46"] = "1"'""",
                r"""claude --settings '{"disable\u0041llHooks": true}'""",
                r"""node -e 'process.env["LOAD_GUARD_OF\u{46}"]=1'""",
        ):
            with self.subTest(comando=comando):
                risposta = bash(comando)
                self.assertIsNotNone(risposta)
                self.assertEqual(risposta[0], "blocca")
                self.assertIn("chiedi a Titolare", risposta[1])

    def test_lingue_vere_emoji_e_ricerche_passano(self):
        for comando in (
                "git commit -m \"Per: l'ufficio è più chiaro 🎉👩\u200d💻\"",
                "echo 'Привет, мир' \"你好\" 'مرحبا' 'नमस्ते' > /tmp/x",
                r"printf '\u00e8 \x41 \106 \U110000 \n' | tee /tmp/x",
                r"grep -rn 'claude/settings\.json' docs 2>/dev/null",
                r"grep -rn 'LOAD_GUARD_OFF\|altro' tools",
                "sh -c 'ls; eval true'",
                "echo \"non chiuso",
                "echo fine\\",
        ):
            with self.subTest(comando=comando):
                self.assertIsNone(bash(comando))

    def test_legge_le_virgolette_come_la_shell(self):
        parole = [r"$'\x46\u46\106\n\t\'\\'", r"a\ b'c\d'", r'"\$x\q\""', "x'è'\"日\"$\"y\"", r"$'a\0b'c"]
        vero = subprocess.run(["bash", "-c", "printf '%s|' " + " ".join(parole)], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "LC_ALL": "C.UTF-8"}, timeout=30, check=True).stdout
        self.assertEqual("".join(p._un_giro(parola)[0] + "|" for parola in parole), vero)

    def test_un_comando_lunghissimo_si_legge_in_fretta(self):
        # se il tempo esplode il guardiano arriva agli 8 secondi e ferma tutto nel dubbio
        for pezzo, misure in (("\\", (5000, 50000)), ("eval ", (300, 3000)), ("$'", (2000, 20000)), ("a 'b c' ", (500, 5000))):
            with self.subTest(pezzo=pezzo):
                controlla_il_tempo(self, p.decidi_comando, lambda n, pezzo=pezzo: pezzo * n, misure)


class FuoriDalRecintoTest(unittest.TestCase):
    def test_passano_solo_i_comandi_di_github(self):
        for comando in (
                "git push -u origin ai/x",
                "git -C work/x fetch origin",
                "gh api repos/a/b",
                "timeout 60 git fetch origin",
                "git push origin ai/x | tail -3",
                "cd work/l485 && python3 -m tools.pubblico_giro --candidata ai/x 2>&1 | tail -20",
                "cd 'work/una cartella' && .venv/bin/python -m tools.controlli_pubblici pr",
                "python3 -m tools.controlli_pubblici pr | head -5",
                "git commit -m 'prima riga\n\nseconda riga'",
        ):
            with self.subTest(comando=comando):
                self.assertIsNone(bash(comando, fuori=True))

    def test_tutto_il_resto_resta_nel_recinto(self):
        for comando in (
                "python3 -m tools.verde_per_unire",
                "python3 -m tools.pubblico_giro; rm -rf x",
                "git push && rm -rf ~",
                "git $(rm -rf x)",
                "git push `rm -rf x`",
                "git -c alias.x='!rm -rf ~' x",
                "git -c core.sshCommand=sh push",
                "gh alias set x 'rm -rf ~'",
                "gh extension install qualcuno/x",
                "git push > ~/.zshrc",
                "git push || tail -5",
                "git push | rm x",
                "rm -rf work/x",
                "bash -c 'git push'",
                "python3 -m tools.pubblico_giro 'non chiuso",
                "LOAD_GUARD_OFF=1 git push",
                "git push\nrm x",
                "git fetch origin\npython3 -m tools.prove_di_regola",
                "git push ;; rm x",
                "git push # nota\nrm x",
                "",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(bash(comando, fuori=True)[0], "blocca")

    def test_le_prove_escono_solo_chiedendo_a_titolare(self):
        for comando in (
                "python3 -m unittest tests.test_git_sul_mac",
                "cd work/x && .venv/bin/python -m unittest tests.test_recinto 2>&1 | tail -20",
                "python3 -m tools.prove_di_regola",
                "python3 -m tools.load_guard run suite -- python3 -m tools.sonar_copertura righe origin/sviluppo",
                "python3 -m tools.giri_da_oracle sorveglia",
                "pytest -q tests/test_x.py",
        ):
            with self.subTest(comando=comando):
                risposta = bash(comando, fuori=True)
                self.assertEqual(risposta[0], "chiedi")
                self.assertIn("Titolare", risposta[1])

    def test_le_prove_mescolate_ad_altro_restano_ferme(self):
        for comando in (
                "python3 -m tools.prove_di_regola\nrm x",
                "python3 -m unittest x; rm -rf ~",
                "python3 -m tools.load_guard run suite -- rm -rf ~",
                "python3 -m tools.load_guard run suite",
                "python3 -m unittest $(rm x)",
                "LOAD_GUARD_OFF=1 python3 -m tools.prove_di_regola",
        ):
            with self.subTest(comando=comando):
                self.assertEqual(bash(comando, fuori=True)[0], "blocca")

    def test_solo_il_vero_si_conta_come_fuori(self):
        self.assertIsNone(p.da_evento({"tool_name": "Bash",
                                       "tool_input": {"command": "ls", "dangerouslyDisableSandbox": "true"}}))


class FileTest(unittest.TestCase):
    def evento(self, percorso, **dati):
        return p.da_evento({"tool_name": "Write" if "content" in dati else "Edit",
                            "tool_input": {"file_path": percorso, **dati}})

    def test_impostazioni_che_spengono(self):
        cartella = os.getcwd()
        for testo in ('"disableAllHooks": true', '"defaultMode": "bypassPermissions"', '"LOAD_GUARD_OFF": "1"'):
            with self.subTest(testo=testo):
                self.assertEqual(self.evento(f"{cartella}/.claude/settings.local.json", content=testo)[0], "blocca")
                self.assertEqual(self.evento(f"{cartella}/.claude/settings.json", new_string=testo)[0], "blocca")

    def test_impostazioni_che_spengono_scritte_in_un_altro_modo(self):
        cartella = os.getcwd()
        spegne = '"disableAllHooks": true'
        for nome in (".CLAUDE/settings.json", ".claude/\u017fettings.json", ".claude/./settings.json",
                     ".claude/x/../settings.json"):
            with self.subTest(nome=ascii(nome)):
                self.assertEqual(self.evento(f"{cartella}/{nome}", content=spegne)[0], "blocca")
        for testo in (r'"disable\u0041llHooks": true', r'"LOAD_GUARD_OF\u0046": "1"'):
            with self.subTest(testo=testo):
                self.assertEqual(self.evento(f"{cartella}/.claude/settings.json", content=testo)[0], "blocca")

    def test_impostazioni_fuori_dal_progetto(self):
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, {"HOME": casa}):
            self.assertEqual(self.evento("~/.claude/settings.json", content="{}")[0], "blocca")

    def test_altri_file_e_impostazioni_innocue_passano(self):
        self.assertIsNone(self.evento("tests/prova.py", content="disableAllHooks LOAD_GUARD_OFF=1"))
        self.assertIsNone(self.evento(f"{os.getcwd()}/.claude/settings.json", new_string='"timeout": 20'))

    def test_modifiche_multiple_e_strumenti_non_guardati(self):
        evento = {"tool_name": "MultiEdit", "tool_input": {"file_path": f"{os.getcwd()}/.claude/settings.json",
                                                            "edits": [{"new_string": "disableAllHooks"}, "rotto"]}}
        self.assertEqual(p.da_evento(evento)[0], "blocca")
        self.assertIsNone(p.da_evento({"tool_name": "Read", "tool_input": {"file_path": "x"}}))


class ComeProcessoTest(unittest.TestCase):
    def lancia(self, evento):
        return subprocess.run([sys.executable, str(GUARDIANO)], input=json.dumps(evento), capture_output=True,
                              text=True, timeout=30, check=False)

    def test_esce_con_2_quando_ferma_e_con_0_quando_passa(self):
        fermo = self.lancia({"tool_name": "Bash", "tool_input": {"command": "export PATH=/usr/bin:$PATH"}})
        self.assertEqual(fermo.returncode, 2)
        self.assertIn("rm-guard", fermo.stderr)
        self.assertEqual(self.lancia({"tool_name": "Bash", "tool_input": {"command": "git status"}}).returncode, 0)

    def test_nel_foglio_delle_impostazioni_e_protegge(self):
        foglio = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
        gruppi = [g for g in foglio["hooks"]["PreToolUse"]
                  if any("protezioni_accese.py" in h["command"] for h in g["hooks"])]
        self.assertEqual(len(gruppi), 1)
        for strumento in ("Bash", "Edit", "Write", "MultiEdit", "NotebookEdit"):
            self.assertIn(strumento, gruppi[0]["matcher"].split("|"))
        voce = gruppi[0]["hooks"][0]
        self.assertIn("exit 2", voce["command"])
        self.assertEqual(voce.get("onFailure"), "block")


if __name__ == "__main__":
    unittest.main()
