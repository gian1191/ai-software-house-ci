"""Ordine G74e: importare un progetto scrive solo dentro la cartella di quel progetto.

Script, generatore del foglio e git sono veri, in cartelle temporanee. Ogni caso guarda due volte: il collegamento
porta a una cosa che c'è, e a una che non c'è. Fuori dal progetto non deve nascere né cambiare niente.
"""
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tests.test_import_progetto_storia import FIRMA
from tests.test_shell_prove import RADICE, Ambiente
from tools import project_config as pc

AVVISO = "c'è una cosa che non mi torna"
VUOTA = "vuota"  # una cartella che c'è


class Cartelle(unittest.TestCase):
    """Un progetto finto accanto a una cartella «fuori» che non si deve toccare."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.dir = Path(cartella.name).resolve()
        self.casa, self.fuori = self.dir / "casa", self.dir / "fuori"
        self.casa.mkdir()
        (self.fuori / VUOTA).mkdir(parents=True)
        (self.fuori / "esiste.json").write_text("{}\n", encoding="utf-8")
        self.progetto = self.nuovo()
        finta = mock.patch.object(pc, "HOUSE_DIR", self.casa)  # il ricordo dei fogli non va in quello vero
        finta.start()
        self.addCleanup(finta.stop)

    def nuovo(self, nome: str = "progetto") -> Path:
        cartella = self.dir / nome
        shutil.rmtree(cartella, ignore_errors=True)
        cartella.mkdir()
        (cartella / "README.md").write_text("Un progetto di prova.\n", encoding="utf-8")
        return cartella

    def git(self, *args: str, cartella: Path | None = None) -> str:
        env = {**os.environ, "HOME": str(self.dir), **FIRMA}
        return subprocess.run(["git", "-c", "protocol.file.allow=always", *args], cwd=cartella or self.progetto,
                              env=env, capture_output=True, text=True, check=True).stdout

    def deposito(self, nome: str) -> Path:
        cartella = self.nuovo(nome)
        self.git("init", "-q", "-b", "main", cartella=cartella)
        self.git("add", "-A", cartella=cartella)
        self.git("commit", "-q", "-m", "x", cartella=cartella)
        return cartella

    def collega(self, nome: str, arrivo: Path | str) -> None:
        self.collega_in(self.progetto / nome, arrivo)

    @staticmethod
    def collega_in(file: Path, arrivo: Path | str) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        if file.is_dir() and not file.is_symlink():
            shutil.rmtree(file)
        file.unlink(missing_ok=True)
        file.symlink_to(arrivo)

    @staticmethod
    def foto(*cartelle: Path) -> dict[str, bytes | None]:
        return {str(p): p.read_bytes() if p.is_file() else None for c in cartelle for p in sorted(c.rglob("*"))}


class ImportazioneVeraTest(Cartelle):
    """Lo script intero, con il generatore del foglio vero."""

    def setUp(self):
        super().setUp()
        self.a = Ambiente(self)
        self.script = self.a.copia("scripts/import_project.sh")
        casa = self.script.parent.parent
        shutil.copytree(RADICE / "tools", casa / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(RADICE / "templates", casa / "templates")
        shutil.copy(RADICE / "house-config.example.json", casa)
        (self.a.home / "Desktop").mkdir()

    def importa(self) -> subprocess.CompletedProcess:
        return self.a.lancia(self.script, "--no-github", str(self.progetto), extra=FIRMA)

    def si_ferma(self, nome: str, *guardate: Path, oppure: str = "") -> None:
        prima = self.foto(self.fuori, self.progetto, *guardate)
        esito = self.importa()
        self.assertEqual(esito.returncode, 1, esito.stdout + esito.stderr)
        self.assertIn(AVVISO, esito.stderr)
        self.assertTrue(f"'{nome}'" in esito.stderr or (oppure and f"'{oppure}'" in esito.stderr), esito.stderr)
        self.assertEqual(self.foto(self.fuori, self.progetto, *guardate), prima)
        self.assertEqual(list((self.a.home / "Desktop").iterdir()), [])  # subito: nemmeno la copia di scorta

    def prova_i_due_arrivi(self, nome: str, c_e: str = "esiste.json", detto: str = "") -> None:
        for arrivo in (c_e, "manca"):
            with self.subTest(nome=nome, arrivo=arrivo):
                self.progetto = self.nuovo()
                if nome.startswith(".git/"):
                    self.git("init", "-q", "-b", "main")
                self.collega(nome, self.fuori / arrivo)
                self.si_ferma(detto or nome)

    def test_elenco_delle_cose_da_non_salvare(self):
        self.prova_i_due_arrivi(".gitignore")

    def test_foglio_del_progetto(self):
        self.prova_i_due_arrivi("house-config.json")

    def test_file_di_partenza(self):
        self.prova_i_due_arrivi(".claude/settings.json")

    def test_cartelle_dei_file_di_partenza(self):
        self.prova_i_due_arrivi(".claude", VUOTA, ".claude/settings.json")
        self.prova_i_due_arrivi(".github", VUOTA, ".github/workflows/copertura.yml")
        self.prova_i_due_arrivi("tools", VUOTA, "tools/copertura_totale.py")

    def test_deposito_di_git(self):
        self.prova_i_due_arrivi(".git", VUOTA)
        self.prova_i_due_arrivi(".git/objects", VUOTA)
        self.prova_i_due_arrivi(".git/COMMIT_EDITMSG")

    def test_deposito_di_un_altro(self):
        altro = self.deposito("altro")
        (self.progetto / ".git").write_text(f"gitdir: {altro / '.git'}\n", encoding="utf-8")
        self.si_ferma(".git", altro)
        self.progetto = self.nuovo()
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "commondir").write_text(f"{altro / '.git'}\n", encoding="utf-8")
        self.si_ferma(".git/commondir", altro)

    def test_giri_che_passano_dagli_agganci(self):
        """I registri di git (nome del ramo compreso) che arrivano in «hooks», e da lì fuori."""
        for ramo, registri, arrivo in (("main", ".git/logs", "hooks"), ("hooks/x", ".git/logs/refs/heads", "../..")):
            for fuori in ("esiste.json", "manca"):
                with self.subTest(ramo=ramo, fuori=fuori):
                    self.progetto = self.nuovo()
                    self.git("init", "-q", "-b", ramo)
                    aggancio = ".git/hooks/HEAD" if ramo == "main" else ".git/hooks/x"
                    self.collega(aggancio, self.fuori / fuori)
                    self.collega(registri, arrivo)
                    self.si_ferma(registri, oppure=aggancio)  # quale trova prima dipende dal disco

    def test_deposito_di_un_altro_in_una_sottocartella(self):
        altro = self.deposito("altro")
        self.git("init", "-q", "-b", "main")
        (self.progetto / "sotto").mkdir()
        (self.progetto / "sotto" / ".git").write_text(f"gitdir: {altro / '.git'}\n", encoding="utf-8")
        self.si_ferma("sotto/.git", altro)

    def non_usa_il_deposito_trovato(self, deposito: Path) -> None:
        """L'importazione riesce, con un deposito nuovo in «.git»: quello trovato, che porta fuori, resta com'è."""
        for nome, arrivo in (("logs/HEAD", "manca"), ("COMMIT_EDITMSG", "esiste.json")):
            self.collega_in(deposito / nome, self.fuori / arrivo)
        prima = self.foto(self.fuori)
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(self.foto(self.fuori), prima)
        self.assertEqual(self.git("rev-parse", "--absolute-git-dir").strip(), str(self.progetto / ".git"))

    def test_git_rovinato_non_ne_fa_usare_un_altro(self):
        """«git init» non aggiusta un HEAD rovinato: git userebbe il deposito in cima, o quello nella cartella madre."""
        for madre in (False, True):
            for testa in ("boh\n", "", "ref: boh\n", None):
                with self.subTest(madre=madre, testa=testa):
                    trovato = self.deposito("madre") / ".git" if madre else self.nuovo()
                    self.progetto = self.nuovo("madre/dentro") if madre else trovato
                    if madre:
                        self.git("config", "core.worktree", "../dentro", cartella=trovato.parent)
                    else:
                        self.porta_in_cima()
                    for nome, arrivo in (("logs/HEAD", "manca"), ("COMMIT_EDITMSG", "esiste.json")):
                        self.collega_in(trovato / nome, self.fuori / arrivo)
                    (self.progetto / ".git").mkdir()
                    if testa is None:
                        (self.progetto / ".git" / "HEAD").mkdir()
                    else:
                        (self.progetto / ".git" / "HEAD").write_text(testa, encoding="utf-8")
                    prima = self.foto(self.fuori)
                    esito = self.importa()
                    self.assertEqual(esito.returncode, 1, esito.stdout)
                    self.assertIn("git non usa la cartella '.git' di questo progetto", esito.stderr)
                    self.assertEqual(self.foto(self.fuori), prima)

    def test_una_cartella_di_lavoro_che_non_e_il_progetto(self):
        self.git("init", "-q", "-b", "main")
        for altrove in ("../..", str(self.fuori)):
            with self.subTest(altrove=altrove):
                self.git("config", "-f", ".git/config", "core.worktree", altrove)
                esito = self.importa()
                self.assertEqual(esito.returncode, 1, esito.stdout)
                self.assertIn("lavora su un'altra cartella", esito.stderr)
                self.assertFalse((self.progetto / ".gitignore").exists())

    def test_il_modello_dei_depositi_nuovi_non_lo_sceglie_il_progetto(self):
        """«git init» copia dentro «.git» il modello scritto nella configurazione, collegamenti compresi."""
        for arrivo in ("esiste.json", "manca"):
            with self.subTest(arrivo=arrivo):
                self.progetto = self.nuovo()
                for nome in ("logs/HEAD", "COMMIT_EDITMSG"):
                    self.collega(f"modello/{nome}", self.fuori / arrivo)
                (self.progetto / ".git").mkdir()
                (self.progetto / ".git" / "config").write_text("[init]\n\ttemplateDir = modello\n", encoding="utf-8")
                self.si_ferma(".git/config")

    def test_salvando_git_non_cambia_un_file_gia_controllato(self):
        """Un file che git scrive è anche «commondir»: a metà strada «.git» non varrebbe più e git ne userebbe un altro."""
        for scritto in ("index", "COMMIT_EDITMSG"):
            for due_nomi in (False, True):
                with self.subTest(scritto=scritto, due_nomi=due_nomi):
                    self.progetto = self.nuovo()
                    self.porta_in_cima()
                    self.collega("logs/HEAD", self.fuori / "manca")
                    self.git("init", "-q", "-b", "main", ".git/x")
                    (self.progetto / ".git" / "x" / ".git").rename(self.progetto / "dati")
                    shutil.rmtree(self.progetto / ".git")
                    (self.progetto / "dati").rename(self.progetto / ".git")
                    for cartella in ("DIRC", "Import in Ai-Software-House"):  # come comincia quello che git scrive
                        (self.progetto / ".git" / cartella).mkdir()
                    if due_nomi:
                        (self.progetto / ".git" / "commondir").write_text(".\n", encoding="utf-8")
                        os.link(self.progetto / ".git" / "commondir", self.progetto / ".git" / scritto)
                    else:
                        self.collega(f".git/{scritto}", "commondir")
                    self.si_ferma(".git/commondir" if due_nomi else f".git/{scritto}")

    def test_se_il_deposito_si_rovina_a_meta_git_non_ne_cerca_un_altro(self):
        self.porta_in_cima()
        self.collega("logs/HEAD", self.fuori / "manca")
        self.collega("COMMIT_EDITMSG", self.fuori / "esiste.json")
        prima, vero = self.foto(self.fuori), shutil.which("git")
        self.a.finto("git", f'case " $* " in *" add -A "*) rm "{self.progetto}/.git/HEAD";; esac\nexec "{vero}" "$@"')
        esito = self.importa()
        self.assertNotEqual(esito.returncode, 0, esito.stdout)
        self.assertEqual(self.foto(self.fuori), prima)

    def test_se_a_meta_cambia_la_cartella_di_lavoro_git_resta_nel_progetto(self):
        self.git("init", "-q", "-b", "main")
        prima, vero = self.foto(self.fuori), shutil.which("git")
        cambia = f'"{vero}" config -f "{self.progetto}/.git/config" core.worktree "{self.fuori}"'
        self.a.finto("git", f'case " $* " in *" add -A "*) {cambia};; esac\nexec "{vero}" "$@"')
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(self.foto(self.fuori), prima)
        self.git("config", "-f", ".git/config", "--unset", "core.worktree")
        self.assertIn("README.md", self.git("ls-tree", "-r", "--name-only", "HEAD").split())

    def test_se_git_usa_un_altro_deposito_ci_si_ferma(self):
        """La regola vale qualunque sia il motivo: qui git risponde «un altro» senza che si sappia perché."""
        altro, vero = self.deposito("altro") / ".git", shutil.which("git")
        self.a.finto("git", f'if [ "$*" = "rev-parse --absolute-git-dir" ]; then echo "{altro}"; exit; fi\nexec "{vero}" "$@"')
        esito = self.importa()
        self.assertEqual(esito.returncode, 1, esito.stdout)
        self.assertIn("git non usa la cartella '.git' di questo progetto", esito.stderr)
        self.assertFalse((self.progetto / ".gitignore").exists())

    def porta_in_cima(self) -> None:
        """I pezzi del deposito stanno nella cartella del progetto, e «.git» non c'è."""
        self.git("init", "-q", "-b", "main")
        for pezzo in list((self.progetto / ".git").iterdir()):
            pezzo.rename(self.progetto / pezzo.name)
        (self.progetto / ".git").rmdir()
        self.git("config", "-f", "config", "core.bare", "false")
        self.git("config", "-f", "config", "core.worktree", ".")

    def test_deposito_in_cima_al_progetto(self):
        for vuota in (False, True):
            with self.subTest(cartella_git_vuota=vuota):
                self.progetto = self.nuovo()
                self.porta_in_cima()
                if vuota:
                    (self.progetto / ".git").mkdir()
                self.non_usa_il_deposito_trovato(self.progetto)

    def test_deposito_in_una_cartella_piu_in_alto(self):
        madre = self.deposito("madre")
        self.git("config", "core.worktree", "../dentro", cartella=madre)
        self.progetto = self.nuovo("madre/dentro")
        self.non_usa_il_deposito_trovato(madre / ".git")

    def test_un_progetto_normale_si_importa_come_prima(self):
        self.collega("dati.json", "README.md")  # un collegamento qualsiasi non dà fastidio
        prima = self.foto(self.fuori)
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Fatto. Backup:", esito.stdout)
        salvati = self.git("ls-tree", "-r", "--name-only", "HEAD").split()
        for nome in (".gitignore", "house-config.json", ".claude/settings.json", "tools/copertura_totale.py"):
            self.assertIn(nome, salvati)
        self.assertEqual(self.foto(self.fuori), prima)
        self.assertEqual(self.importa().returncode, 0)  # e una seconda volta


class ControlloTest(Cartelle):
    """I pezzi del controllo, uno per uno."""

    def fermo(self, funzione, *args) -> str:
        prima = self.foto(self.fuori, self.progetto)
        with self.assertRaises(SystemExit) as uscita:
            funzione(*args)
        self.assertIn(AVVISO, str(uscita.exception.code))
        self.assertEqual(self.foto(self.fuori, self.progetto), prima)
        return str(uscita.exception.code)

    def test_il_foglio_si_ferma_anche_senza_lo_script(self):
        for arrivo in ("esiste.json", "manca"):
            for force in (False, True):
                with self.subTest(arrivo=arrivo, force=force):
                    self.collega("house-config.json", self.fuori / arrivo)
                    self.assertIn("'house-config.json'", self.fermo(pc.ensure_config, self.progetto, None, force))
                    self.assertIn("'house-config.json'", self.fermo(pc.controlla, self.progetto))

    def test_le_copie_si_fermano_anche_senza_lo_script(self):
        for nome, arrivo in ((".claude", VUOTA), (".claude", "manca"), ("tools/copertura_shell.py", "manca")):
            with self.subTest(nome=nome, arrivo=arrivo):
                self.progetto = self.nuovo()
                self.collega(nome, self.fuori / arrivo)
                config: dict = {}
                self.fermo(pc.copertura_nuovi.applica, self.progetto, config)
                self.assertEqual(config, {})
                self.fermo(pc.ensure_config, self.progetto)

    def test_una_cartella_collegata_dentro_il_progetto_va_bene(self):
        (self.progetto / "attrezzi").mkdir()
        self.collega("tools", "attrezzi")
        pc.controlla(self.progetto)
        self.assertIsNotNone(pc.ensure_config(self.progetto))
        self.assertTrue((self.progetto / "attrezzi" / "copertura_totale.py").is_file())

    def test_un_progetto_con_codice_non_riceve_copie_e_non_si_ferma(self):
        (self.progetto / "app.py").write_text("x = 1\n", encoding="utf-8")
        self.collega(".claude", self.fuori / VUOTA)
        pc.controlla(self.progetto)
        self.assertIsNotNone(pc.ensure_config(self.progetto))
        self.assertEqual(list((self.fuori / VUOTA).iterdir()), [])

    def test_i_nomi_strani_non_scrivono_sul_terminale(self):
        self.git("init", "-q", "-b", "main")
        self.collega(".git/\x1b[31mrosso", self.fuori / "manca")
        self.assertNotIn("\x1b", self.fermo(pc.controlla, self.progetto))

    def test_dentro_git_un_giro_lungo_porta_fuori_lo_stesso(self):
        self.git("init", "-q", "-b", "main")
        (self.progetto / "registri").mkdir()
        self.collega("registri/HEAD", self.fuori / "manca")
        self.collega(".git/logs", "../registri")
        self.assertEqual(pc.git_fuori(self.progetto), ".git/logs")
        (self.progetto / ".git" / "logs").unlink()
        self.assertIsNone(pc.git_fuori(self.progetto))
        self.collega(".git/refs/heads/hooks/ramo", self.fuori / "manca")  # non è la cartella «hooks» di git
        self.assertEqual(pc.git_fuori(self.progetto), ".git/refs/heads/hooks/ramo")

    def test_i_depositi_normali_vanno_bene(self):
        self.assertIsNone(pc.git_fuori(self.progetto))  # non c'è ancora
        (self.progetto / ".git").write_text("", encoding="utf-8")
        self.assertIsNone(pc.git_fuori(self.progetto))  # vuoto: git si ferma da solo
        (self.progetto / ".git").unlink()
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "hooks").mkdir(exist_ok=True)
        self.collega(".git/hooks/pre-commit", "../../README.md")  # un aggancio tenuto nel progetto
        (self.progetto / "pgdata").mkdir()
        self.collega(".git/HEAD", "refs/heads/main")  # come si faceva una volta
        self.assertIsNone(pc.git_fuori(self.progetto))

    def test_gli_agganci_restano_nel_progetto(self):
        self.git("init", "-q", "-b", "main")
        (self.progetto / "attrezzi").mkdir()
        for arrivo in (self.fuori / "esiste.json", self.fuori / "manca", "../../attrezzi"):  # una cartella è una strada
            with self.subTest(arrivo=arrivo):
                self.collega(".git/hooks/pre-commit", arrivo)
                self.assertEqual(pc.git_fuori(self.progetto), ".git/hooks/pre-commit")
        self.collega(".git/hooks/pre-commit", "../../README.md")
        self.collega(".git/refs/heads/hooks/ramo", "../../../../README.md")  # non sono gli agganci: qui git scrive
        self.assertEqual(pc.git_fuori(self.progetto), ".git/refs/heads/hooks/ramo")

    def test_i_foglietti_di_git_si_leggono_come_li_legge_git(self):
        """Un'esca buona, con un nome che cambia di poco, non copre il deposito che git userebbe davvero."""
        altro = self.deposito("altro") / ".git"
        for scritto, esca, vero in ((b"gitdir: a\rb\n", "a\nb", "a\rb"), (b"gitdir: v\0z\n", None, "v")):
            with self.subTest(scritto=scritto):
                self.progetto = self.nuovo()
                if esca:
                    self.git("init", "-q", "-b", "main")
                    self.git("config", "core.worktree", "..")
                    (self.progetto / ".git").rename(self.progetto / esca)
                (self.progetto / vero).symlink_to(altro)
                (self.progetto / ".git").write_bytes(scritto)
                self.assertEqual(pc.git_fuori(self.progetto), ".git")
        self.progetto = self.nuovo()
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "commondir").write_bytes(b"gitdir: .\n")  # qui «gitdir: » fa parte del nome
        self.assertEqual(pc.git_fuori(self.progetto), ".git/commondir")

    def test_una_cartella_di_git_che_non_si_lascia_leggere(self):
        self.git("init", "-q", "-b", "main")
        chiusa, vero = str(self.progetto / ".git" / "refs"), os.scandir

        def elenco(cartella):
            if str(cartella) == chiusa:
                raise PermissionError(13, "chiusa", chiusa)
            return vero(cartella)

        with mock.patch.object(os, "scandir", elenco):
            self.assertEqual(pc.git_fuori(self.progetto), ".git/refs")

    def test_i_dati_in_comune_li_ha_solo_una_worktree(self):
        # una cartella che si chiama «worktrees» non basta a farsi credere una worktree
        self.progetto = self.nuovo("worktrees")
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "commondir").write_text("../..\n", encoding="utf-8")
        self.assertEqual(pc.git_fuori(self.progetto), ".git/commondir")
        (self.progetto / ".git").rename(self.progetto / "dati")
        self.git("config", "-f", "dati/config", "core.worktree", "..")
        (self.progetto / ".git").write_text("gitdir: dati\n", encoding="utf-8")
        self.assertEqual(pc.git_fuori(self.progetto), "dati/commondir")
        self.progetto = self.nuovo()
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "commondir").write_text("../dati\n", encoding="utf-8")  # nemmeno dentro il progetto
        self.assertEqual(pc.git_fuori(self.progetto), ".git/commondir")
        (self.progetto / ".git" / "commondir").unlink()
        self.git("init", "-q", "worktrees")
        (self.progetto / "worktrees" / ".git" / "commondir").write_text("../..\n", encoding="utf-8")
        self.assertEqual(pc.git_fuori(self.progetto), "worktrees/.git/commondir")

    def test_la_configurazione_non_sposta_i_dati(self):
        self.git("init", "-q", "-b", "main")
        config = self.progetto / ".git" / "config"
        buona = config.read_text(encoding="utf-8")
        altra = self.progetto / "altra.txt"
        altra.write_text("[http]\n\tsaveCookies = true\n", encoding="utf-8")
        for voce in ("[extensions]\n\trefStorage = files:///altrove", "[extensions]\n\trefStorage = reftable://x",
                     "[extensions]\n\trefStorage = files\n\trefStorage = files:///altrove", "[extensions]\n\trefStorage",
                     "[Extensions]\n\tnuovaDiDomani = true", "[init]\n\ttemplateDir = x", "[fsmonitor]\n\tsocketDir = /altrove",
                     "[gc]\n\trepackFilterTo = /altrove", "[lfs]\n\tstorage = /altrove",
                     "[http]\n\tsaveCookies = true", "[http \"https://x.y\"]\n\tsaveCookies = true",
                     "[include]\n\tpath = ../altra.txt", "[includeIf \"gitdir:/\"]\n\tpath = ../altra.txt"):
            with self.subTest(voce=voce):
                config.write_text(f"{buona}{voce}\n", encoding="utf-8")
                self.assertEqual(pc.git_fuori(self.progetto), ".git/config")
        config.write_text(buona, encoding="utf-8")
        (config.parent / "config.worktree").write_text("[http]\n\tsaveCookies = true\n", encoding="utf-8")
        self.assertEqual(pc.git_fuori(self.progetto), ".git/config.worktree")
        (config.parent / "config.worktree").unlink()
        altra.write_text("[http]\n\tpostBuffer = 1\n", encoding="utf-8")
        config.write_text(f"{buona}[include]\n\tpath = ../altra.txt\n[extensions]\n\trefStorage = files\n"
                          "\trefStorage = reftable\n\tworktreeConfig = true\n[remote \"origin\"]\n\turl = x\n", encoding="utf-8")
        self.assertIsNone(pc.git_fuori(self.progetto))

    def test_i_dati_in_comune_di_una_worktree_hanno_un_nome_solo(self):
        self.progetto = self.deposito("principale")
        self.git("worktree", "add", "-q", "lavori/uno")
        dati = self.progetto / ".git" / "worktrees" / "uno"
        os.link(dati / "commondir", dati / "COMMIT_EDITMSG")
        self.assertEqual(pc.git_fuori(self.progetto), ".git/worktrees/uno/commondir")
        (dati / "COMMIT_EDITMSG").unlink()
        self.assertIsNone(pc.git_fuori(self.progetto))
        (dati / "commondir").write_text("gitdir: ../..\n", encoding="utf-8")  # per git qui «gitdir: ..» è una cartella
        self.assertEqual(pc.git_fuori(self.progetto), ".git/worktrees/uno/commondir")

    def test_il_segno_del_ramo_porta_solo_a_un_ramo(self):
        self.git("init", "-q", "-b", "main")
        for arrivo in (self.fuori / "esiste.json", self.fuori / "manca", "config", "refs/tags/v1"):
            with self.subTest(arrivo=arrivo):
                (self.progetto / ".git" / "HEAD").unlink()
                self.collega(".git/HEAD", arrivo)
                self.assertEqual(pc.git_fuori(self.progetto), ".git/HEAD")

    def test_una_worktree_interna_va_bene_anche_se_il_progetto_e_stato_spostato(self):
        self.progetto = self.deposito("prima")
        self.git("worktree", "add", "-q", "lavori/uno")
        self.assertIsNone(pc.git_fuori(self.progetto))
        spostato = self.progetto.rename(self.dir / "dopo")  # la worktree indica ancora il posto di prima, che non c'è più
        self.assertIsNone(pc.git_fuori(spostato))
        (spostato / ".git").rename(spostato / "tolto")  # per il «.git» del progetto, invece, non basta
        (spostato / "lavori" / "uno" / ".git").rename(spostato / ".git")
        self.assertEqual(pc.git_fuori(spostato), ".git")

    def test_un_deposito_che_porta_altrove_non_va_bene(self):
        self.collega(".git", self.fuori / VUOTA)
        self.assertEqual(pc.git_fuori(self.progetto), ".git")
        (self.progetto / ".git").unlink()
        self.git("init", "-q", "-b", "main")
        (self.progetto / ".git" / "commondir").write_text(f"{self.fuori / VUOTA}\n", encoding="utf-8")
        self.assertEqual(pc.git_fuori(self.progetto), ".git/commondir")

    def test_un_altra_cartella_di_lavoro_e_un_sottomodulo_vanno_bene(self):
        altro = self.deposito("altro")
        self.git("worktree", "add", "-q", str(self.dir / "seconda"), cartella=altro)
        self.assertIsNone(pc.git_fuori(self.dir / "seconda"))
        (altro / ".git" / "hooks").mkdir(exist_ok=True)
        (altro / ".git" / "hooks" / "pre-commit").symlink_to("../../README.md")
        self.assertIsNone(pc.git_fuori(self.dir / "seconda"))
        grande = self.deposito("grande")
        self.git("submodule", "--quiet", "add", str(altro), "sotto", cartella=grande)
        self.assertIsNone(pc.git_fuori(grande / "sotto"))
        self.git("sparse-checkout", "set", "--cone", cartella=grande / "sotto")  # git sposta altrove la sua scritta
        self.assertIsNone(pc.git_fuori(grande / "sotto"))
        self.assertIsNone(pc.git_fuori(grande))

    def test_un_deposito_che_indica_un_altra_cartella_non_va_bene(self):
        altro = self.deposito("altro")
        self.git("worktree", "add", "-q", str(self.dir / "seconda"), cartella=altro)
        for deposito in (altro / ".git" / "worktrees" / "seconda", altro / ".git", self.fuori / "manca"):
            with self.subTest(deposito=deposito):
                (self.progetto / ".git").write_text(f"gitdir: {deposito}\n", encoding="utf-8")
                self.assertEqual(pc.git_fuori(self.progetto), ".git")

    def test_dalla_riga_di_comando_controlla_non_scrive(self):
        prima = self.foto(self.progetto)
        with mock.patch("sys.argv", ["project_config.py", str(self.progetto), "--controlla"]), \
                mock.patch.object(pc, "_load_env"), redirect_stdout(io.StringIO()) as uscita:
            pc.main()
        self.assertEqual(uscita.getvalue(), "")
        self.assertEqual(self.foto(self.progetto), prima)


if __name__ == "__main__":
    unittest.main()
