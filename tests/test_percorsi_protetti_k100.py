"""K100: un file protetto si riconosce comunque sia scritto il suo nome, e chi non c'entra resta libero."""
# prova-di-regola
import contextlib
import fnmatch
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import semaforo_richiesta, uscita_protetta, workspace

PROTETTI = workspace.DEFAULT_PROTECTED
# Ogni nome è, per il disco del Mac, lo stesso file del nome scritto accanto.
STESSO_FILE = {
    "tool\u017f/workspace.py": "tools/workspace.py",
    ".gitattribute\u017f": ".gitattributes",
    "hou\u017fe-config.json": "house-config.json",
    "te\ufb06s/prove_di_regola_tolte.txt": "tests/prove_di_regola_tolte.txt",
    "te\ufb05s/prove_di_regola_tolte.txt": "tests/prove_di_regola_tolte.txt",
    "tools/wor\u212aspace.py": "tools/workspace.py",
    "TOOL\u017f/Wor\u212aspace.PY": "tools/workspace.py",
}
INNOCUI = (
    "docs/perché.md", "docs/perche\u0301.md", "docs/città/straße.md", "src/Ελλάς.py", "src/кириллица.py", "docs/文件.md",
    "docs/ملف.md", "docs/हिन्दी.md", "docs/İstanbul/ışık.md", "src/🎉.py", "src/👩‍👩‍👧.md", "docs/ﬁne.md", "tools/eſempio.py",
    "tools/esempio.py", "src/groß.ts", "docs/한국어.md",
)


def _regola_di_prima(percorso: str) -> bool:
    """La risposta di `check_path` prima di K100: serve per il confronto."""
    basso = percorso.lower()
    return ".git" in basso.split("/") or any(
        fnmatch.fnmatchcase(basso, m.lower()) or fnmatch.fnmatchcase(basso + "/", m.lower()) for m in PROTETTI)


class NomiTest(unittest.TestCase):
    def test_lo_stesso_file_scritto_in_un_altro_modo_e_protetto(self):
        for percorso, vero in STESSO_FILE.items():
            with self.subTest(percorso=ascii(percorso)):
                self.assertIsNotNone(workspace.check_path(vero, PROTETTI))
                self.assertIsNotNone(workspace.check_path(percorso, PROTETTI))
                self.assertEqual(uscita_protetta.protetti_toccati([percorso], PROTETTI), [percorso])
                self.assertEqual(semaforo_richiesta.colore_file(percorso)[0], semaforo_richiesta.ROSSO)

    def test_le_modifiche_della_casa_si_fermano(self):
        for percorso in STESSO_FILE:
            with self.subTest(percorso=ascii(percorso)), tempfile.TemporaryDirectory() as cartella:
                with self.assertRaisesRegex(ValueError, "percorso protetto"):
                    workspace.apply_edits(Path(cartella), [workspace.Edit(percorso, "", "x = 1\n")], PROTETTI)
                self.assertEqual(os.listdir(cartella), [])

    def test_gli_accenti_di_un_progetto_scritti_nei_due_modi(self):
        for percorso, modello in (("perche\u0301.md", "perch\u00e9.md"), ("PERCH\u00c9.md", "perche\u0301.md")):
            with self.subTest(percorso=ascii(percorso)):
                self.assertIsNotNone(workspace.check_path(percorso, [modello]))
        self.assertIsNone(workspace.check_path("perche.md", ["perch\u00e9.md"]))

    def test_le_lingue_vere_e_gli_emoji_restano_liberi(self):
        for percorso in INNOCUI:
            with self.subTest(percorso=ascii(percorso)):
                self.assertIsNone(workspace.check_path(percorso, PROTETTI))

    def test_quello_che_era_fermo_resta_fermo(self):
        esempi = [m.replace("*", "x") for m in PROTETTI]
        esempi += [e.upper() for e in esempi[::20]] + ["a/.GIT/config", *INNOCUI, *STESSO_FILE]
        liberati = [e for e in esempi if _regola_di_prima(e) and not workspace.check_path(e, PROTETTI)]
        self.assertEqual(liberati, [])
        # Un punto interrogativo vale una lettera sola: la lettura del Mac ne fa due, quella di prima lo ferma ancora.
        self.assertIsNotNone(workspace.check_path("gro\u00df.md", ["gro?.md"]))


class SalvataggioTest(unittest.TestCase):
    STRANO = "hou\u017fe-config.json"
    VERO = "house-config.json"

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        self._git("init", "-q")
        self._git("config", "user.email", "prova@localhost")
        self._git("config", "user.name", "Prova")
        (self.radice / self.VERO).write_text("{}\n", encoding="utf-8")
        (self.radice / "a.py").write_text("x = 1\n", encoding="utf-8")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "inizio")
        (self.radice / "a.py").write_text("x = 2\n", encoding="utf-8")

    def _git(self, *argomenti: str) -> str:
        return subprocess.run(["git", *argomenti], cwd=self.radice, check=True, capture_output=True, text=True).stdout

    def _salva_e_guarda(self):
        with contextlib.redirect_stdout(io.StringIO()), self.assertLogs("tools.workspace", level="WARNING"):
            self.assertIsNotNone(workspace.commit_all(self.radice, "lavoro"))
        salvati = self._git("ls-tree", "-r", "--name-only", "-z", "HEAD").split("\0")
        self.assertEqual(sorted(filter(None, salvati)), ["a.py", self.VERO])
        self.assertEqual(self._git("show", f"HEAD:{self.VERO}"), "{}\n")
        self.assertEqual(self._git("show", "HEAD:a.py"), "x = 2\n")
        self.assertEqual((self.radice / self.VERO).read_text(encoding="utf-8"), "{}\n")

    def test_un_file_protetto_rinominato_torna_com_era(self):
        os.rename(self.radice / self.VERO, self.radice / self.STRANO)
        (self.radice / self.STRANO).write_text('{"aperto": true}\n', encoding="utf-8")
        self._salva_e_guarda()

    def test_se_il_disco_toglie_anche_il_file_vero_torna(self):
        """Sul Mac i due nomi sono un file solo: togliere quello strano toglie anche quello vero. Qui si imita quel disco."""
        rimetti = uscita_protetta.rimetti

        def come_il_mac(cartella, percorsi):
            frasi = rimetti(cartella, percorsi)
            if self.STRANO in percorsi:
                (cartella / self.VERO).unlink(missing_ok=True)
            return frasi

        (self.radice / self.STRANO).write_text("{}\n", encoding="utf-8")
        with mock.patch.object(uscita_protetta, "rimetti", come_il_mac):
            self._salva_e_guarda()


if __name__ == "__main__":
    unittest.main()
