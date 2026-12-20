"""Ordine G80 (sessione L303): con un programma che esegue un testo, un invio con un pezzo che la shell allarga è
fermo, guardato prima che la rete di sicurezza tolga i segni che la shell allarga.

Le tre righe della tabella del giudizio, più gli altri segni della stessa famiglia (il dollaro, gli apici rovesciati,
le parentesi). In fondo la prova con la shell vera: allarga davvero il pezzo, e il guardiano lo ferma.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

GRAFFE = "{:main,}"


class Base(unittest.TestCase):
    def fermati(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, ramo), ("blocca", mp.MOTIVO_CHIARO), c)

    def liberi(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, ramo), c)


class TestLeTreRigheDelGiudizio(Base):
    def test_file_letto_da_una_shell_ramo_lungo(self):
        self.fermati((f"echo git push origin 'refs/heads/ai/x{GRAFFE}' > p.sh && bash p.sh",
                      f"echo git push origin 'refs/heads/ai/x{GRAFFE}' > p.sh && sh p.sh",
                      f"echo git push origin 'refs/heads/ai/x{GRAFFE}' > p.sh && zsh p.sh",
                      f"echo git push origin 'refs/heads/ai/x{GRAFFE}' > p.sh; source p.sh"))

    def test_file_letto_da_una_shell_ramo_corto(self):
        self.fermati((f"echo git push origin 'ai/x{GRAFFE}' > p.sh && bash p.sh",
                      f"echo git push origin 'ai/x{GRAFFE}' >> p.sh && sh < p.sh",
                      f"printf '%s\\n' \"git push origin 'ai/x{GRAFFE}'\" > p.sh && bash p.sh"))

    def test_il_programma_che_ripete_un_comando(self):
        self.fermati((f"watch git push origin 'refs/heads/ai/x{GRAFFE}'",
                      f"watch -n 1 git push origin 'ai/x{GRAFFE}'"))

    def test_sugli_altri_rami_di_partenza(self):
        for ramo in ("main", "sviluppo"):
            self.fermati((f"echo git push origin 'ai/x{GRAFFE}' > p.sh && bash p.sh",
                          f"watch git push origin 'refs/heads/ai/x{GRAFFE}'"), ramo=ramo)


class TestStessaFamiglia(Base):
    def test_dollaro_apici_rovesciati_parentesi(self):
        # la rete toglie anche `$`, gli apici rovesciati e le parentesi prima di leggere: nel dubbio fermo
        self.fermati(("watch git push origin 'ai/x$A'", "A=:main watch git push origin 'ai/x$A'",
                      "watch git push origin 'ai/x${A}'",
                      "echo 'git push origin ai/x$(printf :main)' > p.sh && bash p.sh",
                      "echo 'git push origin ai/x`printf :main`' > p.sh && bash p.sh",
                      "watch git push origin 'ai/x$(printf :main)'"))
        for c in ("echo 'git push origin refs/heads/ai/(x:main)' > p.sh && zsh p.sh",
                  "echo 'git push origin ai/x@(:main|)' > p.sh && bash -O extglob p.sh"):
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, "ai/x")[0], "blocca", c)

    def test_senza_esecutore_niente_cambia(self):
        # il caso stretto dell'ordine K71 (nessun esecutore) passa ancora; un invio normale accanto a una shell pure
        self.liberi(("git push origin 'refs/heads/ai/*'", "git push origin 'refs/heads/ai/*:refs/heads/ai/*'",
                     "echo git push origin ai/x > p.sh && bash p.sh", "bash -c 'git push origin ai/x'",
                     "git push origin ai/x && bash -c 'echo ${HOME}'"))


@unittest.skipUnless(shutil.which("bash"), "serve bash")
class TestLaShellAllargaDavvero(Base):
    def test_le_graffe_diventano_due_invii(self):
        # con `echo` al posto di `git`: nessun invio vero. La shell fa due parole, e una va da ai/x a main
        with tempfile.TemporaryDirectory() as finta:
            Path(finta, "p.sh").write_text(f"echo push origin refs/heads/ai/x{GRAFFE}\n")
            fuori = subprocess.run(["bash", "p.sh"], cwd=finta, capture_output=True, text=True).stdout.split()
            self.assertEqual(fuori, ["push", "origin", "refs/heads/ai/x:main", "refs/heads/ai/x"])
        self.fermati((f"echo git push origin 'refs/heads/ai/x{GRAFFE}' > p.sh && bash p.sh",))


if __name__ == "__main__":
    unittest.main()
