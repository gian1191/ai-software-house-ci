"""Ordine B97: l'importazione non manda su GitHub una chiave rimasta nei salvataggi vecchi.

Git è vero (cartelle temporanee, un remoto «bare» al posto di GitHub), gh è finto.
"""
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from tests.test_shell_prove import Ambiente

FRASE = "la chiave è nella storia: cambiala e ripulisci la storia"
OPZIONE = "--ho-cambiato-le-chiavi"
FIRMA = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t",
         "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}


class TestImportConChiaveNellaStoria(unittest.TestCase):
    def setUp(self):
        self.a = Ambiente(self)
        self.script = self.a.copia("scripts/import_project.sh")
        casa = self.script.parent.parent
        (casa / "tools").mkdir()
        (casa / "tools" / "project_config.py").write_text('print("config ok")\n', encoding="utf-8")
        (self.a.home / "Desktop").mkdir()
        self.a.finto("gh", 'case "$1 $2" in "api user") echo io;; esac')
        self.progetto = self.a.dir / "miolavoro"
        self.progetto.mkdir()
        self.git("init", "-q", "-b", "main")
        self.salva("file.txt")

    def git(self, *args, cartella: Path | None = None) -> str:
        env = {**os.environ, "HOME": str(self.a.home), **FIRMA}
        return subprocess.run(["git", *args], cwd=cartella or self.progetto, env=env, capture_output=True, text=True, check=True).stdout

    def salva(self, *nomi: str) -> None:
        """Un salvataggio vero che aggiunge questi file (anche se ignorati)."""
        for nome in nomi:
            file = self.progetto / nome
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(f"contenuto di {nome}\n", encoding="utf-8")
            self.git("add", "-f", "--", nome)
        self.git("commit", "-q", "-m", "salvo")

    def togli(self, nome: str) -> None:
        self.git("rm", "-q", "--", nome)
        self.git("commit", "-q", "-m", "tolgo")

    def remoto(self) -> Path:
        cartella = self.a.dir / "remoto.git"
        self.git("init", "-q", "--bare", str(cartella))
        self.git("remote", "add", "origin", str(cartella))
        return cartella

    def importa(self, *opzioni: str) -> subprocess.CompletedProcess:
        return self.a.lancia(self.script, *opzioni, str(self.progetto), extra=FIRMA)

    def fermato(self, esito: subprocess.CompletedProcess, *nomi: str) -> None:
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertIn(FRASE, esito.stderr)
        for nome in nomi:
            self.assertIn(nome, esito.stderr)
        self.assertNotIn("repo create", self.a.registro())

    def spinto(self, cartella: Path) -> bool:
        return bool(self.git("for-each-ref", cartella=cartella).strip())

    def test_env_nei_salvataggi_vecchi_niente_spinta(self):
        self.salva(".env")
        self.togli(".env")
        remoto = self.remoto()
        self.fermato(self.importa(), ".env")
        self.assertFalse(self.spinto(remoto))

    def test_env_ancora_salvato_niente_repository_nuovo(self):
        self.salva(".env")
        self.fermato(self.importa(), ".env")

    def test_ogni_tipo_di_file_delle_chiavi(self):
        nomi = [".env.locale", "conf/prod.env", "certificati/server.pem", "id.key", "credentials-google.json",
                "cartella con spazi/chiavè.KEY"]
        self.salva(*nomi)
        for nome in nomi:
            self.togli(nome)
        self.fermato(self.importa(), *nomi)

    def test_chiave_su_un_altro_ramo(self):
        self.git("checkout", "-q", "-b", "vecchio")
        self.salva("segreto.pem")
        self.git("checkout", "-q", "main")
        self.fermato(self.importa(), "segreto.pem")

    def test_chiave_entrata_con_un_cambio_di_nome(self):
        self.salva("appunti.txt")
        self.git("mv", "appunti.txt", "server.key")
        self.git("commit", "-q", "-m", "rinomino")
        self.togli("server.key")
        self.fermato(self.importa(), "server.key")

    def test_chiave_entrata_mentre_si_uniscono_due_rami(self):
        self.git("checkout", "-q", "-b", "altro")
        self.salva("altro.txt")
        self.git("checkout", "-q", "main")
        self.salva("main.txt")
        self.git("merge", "-q", "--no-commit", "--no-ff", "altro")
        self.salva("unione.pem")
        self.togli("unione.pem")
        self.fermato(self.importa(), "unione.pem")

    def test_salvataggio_sostituito_sul_computer_conta_quello_vero(self):
        self.salva(".env")
        vecchio = self.git("rev-parse", "HEAD").strip()
        pulito = self.git("commit-tree", "HEAD~1^{tree}", "-p", "HEAD~1", "-m", "finto").strip()
        self.git("replace", vecchio, pulito)
        self.fermato(self.importa(), ".env")

    def test_salvataggio_nascosto_da_un_graft_conta_quello_vero(self):
        self.salva(".env")
        self.togli(".env")
        primo = self.git("rev-parse", "HEAD~2").strip()
        ultimo = self.git("rev-parse", "HEAD").strip()
        grafts = self.progetto / ".git" / "info" / "grafts"
        grafts.parent.mkdir(exist_ok=True)
        grafts.write_text(f"{ultimo} {primo}\n", encoding="utf-8")  # il salvataggio con .env sparisce dalla storia
        self.fermato(self.importa(), ".env")

    def test_chiave_nel_primo_salvataggio_anche_con_showroot_spento(self):
        shutil.rmtree(self.progetto / ".git")
        self.git("init", "-q", "-b", "main")
        self.git("config", "log.showRoot", "false")
        self.salva(".env")
        self.togli(".env")
        self.fermato(self.importa(), ".env")

    def test_si_ferma_a_metà_e_non_lascia_file_temporanei(self):
        (self.progetto / ".git" / "refs" / "heads" / "rotto").write_text("deadbeef" * 5 + "\n", encoding="utf-8")
        temporanea = self.a.dir / "temporanea"
        temporanea.mkdir()
        esito = self.a.lancia(self.script, str(self.progetto), extra={**FIRMA, "TMPDIR": str(temporanea)})
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertNotIn("repo create", self.a.registro())
        self.assertEqual(list(temporanea.iterdir()), [])

    def test_storia_pulita_spinge_come_oggi(self):
        self.salva(".env.example", "chiavi.md", "credentials.txt")
        remoto = self.remoto()
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertTrue(self.spinto(remoto))
        self.assertNotIn("chiave", esito.stdout + esito.stderr)

    def test_storia_pulita_crea_il_repository(self):
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("repo create miolavoro --private", self.a.registro())

    def test_con_l_opzione_spinge_e_avvisa(self):
        self.salva(".env")
        self.togli(".env")
        remoto = self.remoto()
        esito = self.importa(OPZIONE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertTrue(self.spinto(remoto))
        self.assertIn("ATTENZIONE", esito.stdout)
        self.assertIn(".env", esito.stdout)

    def test_opzione_scritta_in_fondo(self):
        self.salva(".env")
        esito = self.a.lancia(self.script, str(self.progetto), OPZIONE, extra=FIRMA)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("ATTENZIONE", esito.stdout)
        self.assertIn("repo create miolavoro --private", self.a.registro())

    def test_il_messaggio_dice_come_proseguire(self):
        self.salva(".env")
        self.assertIn(OPZIONE, self.importa().stderr)

    def test_senza_github_non_spinge_e_non_si_ferma(self):
        self.salva(".env")
        esito = self.importa("--no-github")
        self.assertEqual(esito.returncode, 0, esito.stderr)


if __name__ == "__main__":
    unittest.main()
