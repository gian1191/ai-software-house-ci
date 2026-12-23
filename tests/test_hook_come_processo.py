"""Ogni guardiano di .claude/settings.json parte come lo lancia Claude Code: un programma a sé, non un pacchetto.

Le altre prove importano i guardiani come `tools.hooks.<nome>` e non vedono un import che fallisce quando il
file è lanciato da solo (`exec python3 tools/hooks/<nome>.py`). Per Claude Code l'uscita 1 non è un blocco:
un guardiano che cade lascia passare tutto. L'elenco si legge da settings.json, così un guardiano nuovo è
provato da solo. Si prova con il Python delle prove e, se diverso, con il `python3` che trova la shell
(quello che usa Claude Code: sul Mac è il 3.9 di sistema).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
GUARDIANO = re.compile(r"tools/hooks/(\w+\.py)")
PATH_CORTO = "/usr/bin:/bin:/usr/local/bin"


def guardiani_da_settings():
    """Coppie (evento, file) di ogni comando di settings.json che lancia un file di tools/hooks/."""
    impostazioni = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    coppie = []
    for evento, gruppi in impostazioni.get("hooks", {}).items():
        for gruppo in gruppi:
            for comando in gruppo.get("hooks", []):
                trovato = GUARDIANO.search(comando.get("command", ""))
                if trovato and (evento, trovato.group(1)) not in coppie:
                    coppie.append((evento, trovato.group(1)))
    return coppie


def interpreti():
    """Il Python delle prove e il python3 della shell, se è un altro programma."""
    elenco = [sys.executable]
    di_sistema = shutil.which("python3", path=PATH_CORTO)
    if di_sistema and os.path.realpath(di_sistema) != os.path.realpath(sys.executable):
        elenco.append(di_sistema)
    return elenco


def lancia(interprete, file, evento, cartella, ambiente_in_piu=None):
    # TMPDIR c'è anche quando lancia Claude Code. Senza, nel recinto il python3 di Apple non può scrivere il suo foglio
    # di lavoro (xcrun_db) in /tmp e lo dice sull'uscita degli errori, che qui si guarda.
    ambiente = {"PATH": PATH_CORTO, "HOME": cartella, "TMPDIR": tempfile.gettempdir(), **(ambiente_in_piu or {})}
    return subprocess.run([interprete, str(RADICE / "tools" / "hooks" / file)], input=json.dumps(evento),
                          cwd=cartella, env=ambiente, capture_output=True, text=True, timeout=60, check=False)


class GuardianiComeProcesso(unittest.TestCase):
    def test_settings_lancia_dei_guardiani(self):
        self.assertIn(("PreToolUse", "revisione_land.py"), guardiani_da_settings())

    def test_ogni_guardiano_parte_senza_cadere(self):
        for interprete in interpreti():
            for evento, file in guardiani_da_settings():
                with self.subTest(interprete=interprete, evento=evento, file=file), \
                        tempfile.TemporaryDirectory() as cartella:
                    finto = {"hook_event_name": evento, "session_id": "prova", "cwd": cartella,
                             "tool_name": "Bash", "tool_input": {"command": "echo ciao"}, "prompt": "ciao"}
                    uscita = lancia(interprete, file, finto, cartella)
                    self.assertNotEqual(uscita.returncode, 1,
                                        f"tools/hooks/{file} cade con {interprete}: {uscita.stderr[-500:]}")
                    self.assertNotIn("Traceback", uscita.stderr, f"tools/hooks/{file} cade con {interprete}")


class RevisioneLandComeProcesso(unittest.TestCase):
    """Il guardiano della revisione, lanciato come lo lancia Claude Code, blocca davvero il land senza revisione."""

    def setUp(self):
        sys.path.insert(0, str(RADICE))
        from tools import revisione_firma
        self.firma = revisione_firma
        self._cartella = tempfile.TemporaryDirectory()
        self.cartella = os.path.realpath(self._cartella.name)
        self.addCleanup(self._cartella.cleanup)
        git = ["git", "-C", self.cartella, "-c", "user.name=prova", "-c", "user.email=prova@esempio.it"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "primo"], check=True)
        subprocess.run([*git, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        # B32: commit e diff si leggono nella cartella del lavoro work/<tema>, non da dove parte il comando
        subprocess.run([*git, "worktree", "add", "-q", "-b", "ai/tema-prova",
                        os.path.join(self.cartella, "work", "tema-prova")], check=True)
        self.commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                                     check=True).stdout.strip()
        self.chiave_file = os.path.join(self.cartella, "chiave-finta")
        Path(self.chiave_file).write_bytes(b"k" * 32)
        self.evento = {"hook_event_name": "PreToolUse", "session_id": "prova", "cwd": self.cartella,
                       "tool_name": "Bash", "tool_input": {"command": "tools/session_sync.sh land tema-prova"}}

    def _lancia(self, interprete):
        return lancia(interprete, "revisione_land.py", self.evento, self.cartella,
                      {"REVISORE_CHIAVE": self.chiave_file, "RAMO_BASE": "main"})

    def test_senza_revisione_blocca(self):
        for interprete in interpreti():
            with self.subTest(interprete=interprete):
                uscita = self._lancia(interprete)
                self.assertEqual(uscita.returncode, 2, uscita.stderr)
                self.assertIn("Revisione firmata non valida per 'tema-prova'", uscita.stderr)
                self.assertIn("manca la revisione del Revisore", uscita.stderr)

    def test_con_revisione_firmata_e_approvata_passa(self):
        self.firma.scrivi(self.cartella, "tema-prova", self.commit, self.firma.impronta(""),
                          {"approvato": True}, b"k" * 32)
        for interprete in interpreti():
            with self.subTest(interprete=interprete):
                uscita = self._lancia(interprete)
                self.assertEqual(uscita.returncode, 0, uscita.stderr)
                self.assertEqual(uscita.stderr, "")

    def test_revisione_fatta_per_far_cadere_la_verifica_blocca(self):
        cartella = Path(self.cartella) / "runs" / "revisioni"
        cartella.mkdir(parents=True)
        for esito in ('{"approvato":true,"f":"\\ud800"}', "[" * 100000 + "]" * 100000):
            with self.subTest(esito=esito[:30]):
                (cartella / "tema-prova.json").write_text(
                    '{"versione":2,"tema":"tema-prova","commit":"%s","impronta":"%s","firma":"00","esito":%s}'
                    % (self.commit, self.firma.impronta(""), esito), encoding="utf-8")
                uscita = self._lancia(sys.executable)
                self.assertEqual(uscita.returncode, 2, uscita.stderr)
                self.assertIn("il file della revisione è rotto", uscita.stderr)

    def test_nome_tra_virgolette_o_in_una_variabile_blocca(self):
        for comando, frase in (('tools/session_sync.sh land "tema-prova"', "manca la revisione del Revisore"),
                               ("tools/session_sync.sh land 'tema-prova'", "manca la revisione del Revisore"),
                               ("T=tema-prova; tools/session_sync.sh land $T", "senza variabili")):
            with self.subTest(comando=comando):
                self.evento["tool_input"]["command"] = comando
                uscita = self._lancia(sys.executable)
                self.assertEqual(uscita.returncode, 2, uscita.stderr)
                self.assertIn(frase, uscita.stderr)

    def test_con_revisione_bocciata_blocca(self):
        self.firma.scrivi(self.cartella, "tema-prova", self.commit, self.firma.impronta(""),
                          {"approvato": False}, b"k" * 32)
        uscita = self._lancia(sys.executable)
        self.assertEqual(uscita.returncode, 2, uscita.stderr)
        self.assertIn("il Revisore ha bocciato", uscita.stderr)


if __name__ == "__main__":
    unittest.main()
