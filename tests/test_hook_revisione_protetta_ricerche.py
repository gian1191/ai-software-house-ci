"""Ordine K97: il guardiano della chiave vale anche per gli strumenti Grep e Glob, e legge le espressioni attaccate.

Grep legge i file: non parte dentro la cartella della chiave, né da una cartella che la contiene. Glob dà solo i nomi:
si ferma solo quando cerca lì dentro. Il testo cercato da Grep è solo testo, e resta libero.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "tools" / "hooks"))
import revisione_protetta  # noqa: E402

CHIAVE = "~/.config/ai-house/revisore.key"


class Ricerche(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.utente = Path(os.path.realpath(tmp.name)) / "utente"
        self.progetto = self.utente / "progetto"
        (self.progetto / "tools").mkdir(parents=True)
        self.cartella = self.utente / ".config" / "ai-house"
        self.cartella.mkdir(parents=True)
        ambiente = mock.patch.dict(os.environ, {"HOME": str(self.utente)})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def giudica(self, strumento, cwd=None, **dati):
        return revisione_protetta.da_evento({"tool_name": strumento, "tool_input": dati,
                                             "cwd": str(cwd or self.progetto)})

    def fermi(self, strumento, casi, cwd=None):
        for dati in casi:
            with self.subTest(strumento=strumento, dati=dati):
                esito = self.giudica(strumento, cwd, **dati)
                self.assertIsNotNone(esito)
                self.assertEqual(esito[0], "blocca")

    def liberi(self, strumento, casi, cwd=None):
        for dati in casi:
            with self.subTest(strumento=strumento, dati=dati):
                self.assertIsNone(self.giudica(strumento, cwd, **dati))

    def test_grep_sulla_chiave_e_nella_sua_cartella(self):
        self.fermi("Grep", [{"pattern": ".", "path": p} for p in (
            CHIAVE, "~/.config/ai-house", str(self.cartella), "/altro/posto/revisore.key",
            "~/.config/x/../ai-house", "../.config/ai-house", "~/.CONFIG/AI-HOUSE")])

    def test_grep_da_una_cartella_che_contiene_la_chiave(self):
        self.fermi("Grep", [{"pattern": ".", "path": p} for p in ("~", "~/.config", "..", "/", str(self.utente))])
        self.fermi("Grep", [{"pattern": "."}, {"pattern": ".", "path": ""}, {"pattern": ".", "path": "."}],
                   cwd=self.utente)

    def test_grep_con_un_filtro_che_nomina_la_chiave(self):
        self.fermi("Grep", [{"pattern": ".", "path": "tools", "glob": "**/revisore.key"}])

    def test_una_cartella_raggiunta_con_un_collegamento(self):
        (self.progetto / "giro").symlink_to(self.cartella)
        (self.progetto / "sopra").symlink_to(self.utente)
        (self.cartella / "vecchie").mkdir()
        (self.progetto / "in-fondo").symlink_to(self.cartella / "vecchie")
        self.fermi("Grep", [{"pattern": ".", "path": p} for p in ("giro", "sopra", "in-fondo")])
        self.fermi("Glob", [{"pattern": "*", "path": "giro"}, {"pattern": "giro/*"}])

    def test_gli_spazi_intorno_non_contano(self):
        # gli strumenti di Claude Code tolgono gli spazi intorno al percorso prima di aprirlo
        for spazio in (" ", "\t", "\n", "\r", "\u00a0", "\u2003", "\ufeff", " \ufeff "):
            for percorso in ("~", "~/.config", str(self.utente), ".."):
                self.fermi("Grep", [{"pattern": ".", "path": spazio + percorso}, {"pattern": ".", "path": percorso + spazio}])
            self.fermi("Glob", [{"pattern": spazio + "~/.config/x/../ai-house/*"}])
        self.liberi("Grep", [{"pattern": "x", "path": " tools "}])

    def test_la_cartella_della_chiave_e_lei_un_collegamento(self):
        vera = self.utente / "cose" / "casa-della-chiave"
        vera.mkdir(parents=True)
        self.cartella.rmdir()
        self.cartella.symlink_to(vera)
        self.fermi("Grep", [{"pattern": ".", "path": p} for p in ("~/cose", "~/cose/casa-della-chiave", "~/.config/ai-house")])
        self.fermi("Glob", [{"pattern": "*", "path": "~/cose/casa-della-chiave"}])

    def test_la_stessa_cartella_con_un_altro_nome(self):
        # sul Mac la cartella personale ha due nomi (/Users e /System/Volumes/Data/Users): decide il disco, non il testo
        def stesso(a, b):
            return {str(a), str(b)} == {"/secondo-nome", str(self.utente)} or a == b

        with mock.patch.object(revisione_protetta.os.path, "samefile", stesso):
            self.fermi("Grep", [{"pattern": ".", "path": "/secondo-nome"}])

    def test_anche_se_la_cartella_della_chiave_non_c_e(self):
        self.cartella.rmdir()
        self.fermi("Grep", [{"pattern": ".", "path": "~/.config"}, {"pattern": ".", "path": "~/.config/ai-house"}])
        self.fermi("Glob", [{"pattern": "../.config/ai-house/*"}])

    def test_grep_di_tutti_i_giorni_resta_libero(self):
        self.liberi("Grep", [{"pattern": "revisore.key"}, {"pattern": "revisore.key", "path": "tools"},
                             {"pattern": ".config/ai-house", "path": str(self.progetto), "glob": "*.py"},
                             {"pattern": "x", "path": "tools/non-esiste.py"},
                             {"pattern": "x", "path": "~/.config/altro"}, {"pattern": "x", "path": "runs/revisioni"}])

    def test_glob(self):
        self.fermi("Glob", [{"pattern": "*", "path": "~/.config/ai-house"}, {"pattern": "**/revisore.key"},
                            {"pattern": str(self.cartella / "*")}, {"pattern": "~/.config/ai-house/*"}, {"pattern": "~/.config/x/../ai-house/r*"},
                            {"pattern": "../.config/x/../ai-house/r*"}, {"pattern": "ai-house/*", "path": "~/.config"}])
        self.liberi("Glob", [{"pattern": "**/*.py"}, {"pattern": "*.md", "path": "~"},
                             {"pattern": "tools/*.py", "path": str(self.progetto)}])

    def test_un_dato_che_non_e_un_testo_ferma(self):
        for dati in ({"pattern": ".", "path": ["~"]}, {"pattern": ".", "glob": 3}):
            with self.subTest(dati=dati), self.assertRaises(TypeError):
                self.giudica("Grep", **dati)

    def test_come_programma(self):
        guardiano = RADICE / "tools" / "hooks" / "revisione_protetta.py"
        for strumento, dati, atteso in (("Grep", {"pattern": ".", "path": CHIAVE}, 2),
                                        ("Grep", {"pattern": ".", "path": ["~"]}, 2),
                                        ("Glob", {"pattern": "~/.config/ai-house/*"}, 2),
                                        ("Grep", {"pattern": "revisore.key", "path": "tools"}, 0)):
            with self.subTest(strumento=strumento, dati=dati):
                evento = {"hook_event_name": "PreToolUse", "tool_name": strumento, "tool_input": dati,
                          "cwd": str(self.progetto)}
                esito = subprocess.run([sys.executable, str(guardiano)], input=json.dumps(evento), text=True,
                                       capture_output=True, cwd=self.progetto, timeout=60, check=False)
                self.assertEqual(esito.returncode, atteso, esito.stderr)


class Accesi(unittest.TestCase):
    def test_il_guardiano_e_acceso_per_grep_e_glob(self):
        for foglio in (".claude/settings.json", "tools/hooks/settings.esempio.json"):
            gruppi = json.loads((RADICE / foglio).read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
            strumenti = {s for g in gruppi if any("revisione_protetta.py" in h["command"] for h in g["hooks"])
                         for s in g["matcher"].split("|")}
            with self.subTest(foglio=foglio):
                self.assertLessEqual({"Bash", "Read", "Edit", "Write", "NotebookEdit", "Grep", "Glob"}, strumenti)


class EspressioneAttaccata(unittest.TestCase):
    """`-e.` e `--regexp=.` sono già il testo cercato: la parola dopo è un file da leggere."""

    def test_il_file_dopo_si_guarda(self):
        for opzione in ("-e.", "--regexp=.", "--reg=.", "-he.", "-ef tools", "-n -e."):
            for programma in ("grep", "egrep", "rg", "git grep"):
                with self.subTest(programma=programma, opzione=opzione):
                    self.assertEqual(revisione_protetta.decidi("Bash", "", f"{programma} {opzione} {CHIAVE}")[0], "blocca")

    def test_il_testo_cercato_resta_libero(self):
        for comando in ("grep -rn 'revisore.key' tools/", "grep -rne 'revisore.key' tools/",
                        "grep -e 'revisore.key' -r tools", "grep -rn -e. tools"):
            with self.subTest(comando=comando):
                self.assertIsNone(revisione_protetta.decidi("Bash", "", comando))


if __name__ == "__main__":
    unittest.main()
