"""B90: «già unita» solo se unire il ramo non cambia niente. Git vero, su un deposito di prova."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import sessioni_superate as sup


class GiaInMain(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name)
        self.git("init", "-q", "-b", "main")
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            self.git("config", chiave, valore)
        self.salva({"vecchio.txt": "1\n"})
        self.git("branch", "ai-house/s")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.casa, check=True, capture_output=True, text=True).stdout

    def salva(self, file):
        for nome, testo in file.items():
            (self.casa / nome).write_text(testo, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "lavoro " + " ".join(file))

    def gia_in_main(self, ramo, main):
        """Il ramo porta certi file; main ne riceve altri con un'altra richiesta."""
        self.git("checkout", "-q", "ai-house/s")
        self.salva(ramo)
        self.git("checkout", "-q", "main")
        self.salva({**main, "altro.txt": "di un altro\n"})
        self.git("update-ref", "refs/remotes/origin/main", "main")

        def esegui(comando, **kw):
            if comando[0] == "gh":
                return SimpleNamespace(returncode=0, stdout="[]")
            return subprocess.run(comando, **{**kw, "cwd": self.casa})
        return sup.in_main_git("s", esegui)

    def test_stesso_file_nuovo_con_lo_stesso_testo(self):
        self.assertTrue(self.gia_in_main({"nuovo.txt": "n\n"}, {"nuovo.txt": "n\n"}))

    def test_file_gia_presente_ma_cambia_anche_un_altro_file(self):
        self.assertFalse(self.gia_in_main({"nuovo.txt": "n\n", "vecchio.txt": "2\n"}, {"nuovo.txt": "n\n"}))

    def test_stesso_nome_ma_testo_diverso(self):
        self.assertFalse(self.gia_in_main({"nuovo.txt": "mio\n"}, {"nuovo.txt": "suo\n"}))

    def test_un_file_che_main_non_ha(self):
        self.assertFalse(self.gia_in_main({"nuovo.txt": "n\n"}, {}))


if __name__ == "__main__":
    unittest.main()
