"""Ordine G74g, la regola: durante l'importazione git lavora in un deposito solo, quello del progetto.

Un deposito dentro il progetto (sottomodulo, clone in una sottocartella) git lo guarderebbe entrandoci con un altro git, che
segue la configurazione di QUEL deposito. Le difese sono due, e qui si provano una alla volta:
- la prima è nello script (scripts/import_project.sh): git non ci entra. Non si prova una strada alla volta: si chiede a
  git stesso, con la sua traccia, dove ha lavorato e che cosa ha lanciato. In queste prove la seconda difesa è spenta;
- la seconda è nel controllo di prima (project_config.py): quello che non conosce, o non riesce a guardare, ferma.

Nel recinto della casa un file o una cartella con un nome da chiave (`.env`, `.key`…) non si apre, nemmeno finto (S22e): qui
si usano, dove basta, altri nomi che per lo script sono da non salvare (`id_rsa`, `credentials-….json`, `.sqlite`). Il
caso che vuole proprio `.env` o `.key` nel recinto si salta, da solo, e fuori gira come sempre.

Script, generatore del foglio e git sono veri, in cartelle temporanee. Il programma «portato dal progetto» è innocuo.
"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import unittest
from collections.abc import Callable
from unittest import mock
from pathlib import Path

from tests import nel_recinto
from tests.test_import_niente_parte import NON_ACCETTO, ConUnProgrammaDentro
from tests.test_import_progetto_storia import FIRMA
from tools import project_config as pc

SCRITTO_A_MANO = "dove git non lo segna mai"
STRANO = "x[a] \\b*?\nc/\\d"  # un nome con tutti i segni che per git vogliono dire altro
SPENTE = ("def _guarda_sottocartelle(project: Path) -> None:\n", "def _ferma_se_chiusa(project: Path) -> None:\n")
GUARDIA_DI_CLAUDE = "Claude Code couldn't copy git's index"  # lo scrive solo la guardia di Claude su git, nel cloud
CHIUSA_ANCHE_QUI = "    return os.path.relpath(str(chiuse[0].filename), project) if chiuse else None\n"


def cambia_nome_nell_elenco(indice: Path, vecchio: str, nuovo: str) -> None:
    """Riscrive un nome nell'elenco dei file di git (versione 2), come farebbe chi lo scrive a mano: «git add» certi nomi li rifiuta."""
    dati = indice.read_bytes()
    assert dati[:4] == b"DIRC" and struct.unpack(">I", dati[4:8])[0] == 2
    posto, voci = 12, []
    for _ in range(struct.unpack(">I", dati[8:12])[0]):
        fine = dati.index(b"\0", posto + 62)
        testa, nome = dati[posto:posto + 60], dati[posto + 62:fine]
        posto += (62 + len(nome) + 8) & ~7
        voci.append((nuovo.encode() if nome == vecchio.encode() else nome, testa))
    scritto = bytearray(dati[:12])
    for nome, testa in sorted(voci):
        voce = testa + struct.pack(">H", len(nome)) + nome
        scritto += voce + b"\0" * (((len(voce) + 8) & ~7) - len(voce))
    indice.write_bytes(bytes(scritto) + hashlib.sha1(scritto, usedforsecurity=False).digest())  # senza le estensioni: git le rifà


class ConUnDepositoDentro(ConUnProgrammaDentro):
    """In più: un deposito dentro il progetto che, se git ci entra, fa partire il programma."""

    def dentro(self, nome: str, assorbito: bool = False, salvato: bool = True) -> Path:
        """Un deposito in questa sottocartella, con un filtro e un aggancio suoi, e un file che git rileggerebbe."""
        nel_recinto.salta_con_una_chiave(nome)  # prima di crearla: poi nel recinto non si riuscirebbe nemmeno a toglierla
        sotto = self.progetto / nome
        sotto.mkdir(parents=True)
        (sotto / "a.txt").write_text("a\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main", cartella=sotto)
        self.git("add", "-A", cartella=sotto)
        self.git("commit", "-q", "-m", "a", cartella=sotto)
        self.git("config", "filter.x.clean", str(self.programma), cartella=sotto)
        self.git("config", "hook.x.command", str(self.programma), cartella=sotto)
        self.git("config", "hook.x.event", "post-index-change", cartella=sotto)
        (sotto / ".git/info/attributes").write_text("* filter=x\n", encoding="utf-8")
        if assorbito:  # come un sottomodulo vero: i dati stanno nel «.git» del progetto
            dati = self.progetto / ".git/modules" / nome.replace("/", "-")
            dati.parent.mkdir(exist_ok=True)
            (sotto / ".git").rename(dati)
            (sotto / ".git").write_text(f"gitdir: {dati}\n", encoding="utf-8")
            self.git("config", "core.worktree", str(sotto), cartella=sotto)
        if salvato:
            self.git("add", "-f", nome)
            self.git("commit", "-q", "-m", "con un deposito dentro")
        os.utime(sotto / "a.txt", (1, 1))  # stesso testo, data diversa: come in un progetto appena aperto da un pacchetto
        return sotto

    def spegni_la_seconda_difesa(self) -> None:
        file = self.script.parent.parent / "tools/project_config.py"
        testo = file.read_text(encoding="utf-8")
        for riga in SPENTE:
            self.assertEqual(testo.count(riga), 1)
            testo = testo.replace(riga, riga + "    return\n")
        self.assertEqual(testo.count(CHIUSA_ANCHE_QUI), 1)
        file.write_text(testo.replace(CHIUSA_ANCHE_QUI, "    return None\n"), encoding="utf-8")

    def fuori_dal_deposito(self, traccia: Path, progetto: Path) -> list[str]:
        """Quello che git ha fatto fuori dal deposito del progetto, o lanciato da solo: lo dice la sua traccia."""
        trovate = []
        for riga in traccia.read_text(encoding="utf-8").splitlines() if traccia.exists() else []:
            evento = json.loads(riga)
            dove = evento.get("worktree")
            if evento["event"] == "def_repo" and evento.get("repo") == 1 and dove and not Path(dove).samefile(progetto):
                trovate.append(f"git ha lavorato in {dove}")
            if evento["event"] == "child_start" and (evento.get("cd") or evento.get("use_shell") or evento.get("child_class") == "hook"):
                trovate.append("git ha lanciato: " + " ".join(evento["argv"]))
        traccia.unlink(missing_ok=True)
        return trovate

    def copia_con_git_semplice(self, *comandi: tuple[str, ...]) -> list[str]:
        """Su una copia del progetto, i comandi di git senza la regola: serve a sapere che la strada c'è e che la traccia la vede."""
        gemello, traccia = self.dir / "gemello", self.dir / "traccia-gemello.json"
        shutil.rmtree(gemello, ignore_errors=True)
        shutil.copytree(self.progetto, gemello, symlinks=True)
        for testo in gemello.rglob(".git"):  # i «.git» scritti come file portano ancora al progetto vero: si girano sulla copia
            if testo.is_file():
                testo.write_text(testo.read_text(encoding="utf-8").replace(str(self.progetto), str(gemello)), encoding="utf-8")
        for foglio in gemello.rglob("config"):
            if foglio.is_file() and str(self.progetto) in foglio.read_text(encoding="utf-8"):
                foglio.write_text(foglio.read_text(encoding="utf-8").replace(str(self.progetto) + "/", str(gemello) + "/"),
                                  encoding="utf-8")
        ambiente = {**os.environ, "HOME": str(self.dir), **FIRMA, "GIT_TRACE2_EVENT": str(traccia)}
        for comando in comandi:
            subprocess.run(["git", *comando], cwd=gemello, env=ambiente, capture_output=True, check=False)
        return self.fuori_dal_deposito(traccia, gemello)

    def importa_guardando(self, *opzioni: str, **ambiente: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        traccia = self.dir / "traccia.json"
        esito = self.importa(*opzioni, GIT_TRACE2_EVENT=str(traccia), **ambiente)
        return esito, self.fuori_dal_deposito(traccia, self.progetto)


class GitNonEntraTest(ConUnDepositoDentro):
    """La prima difesa, da sola: qualunque sia la strada, git resta nel deposito del progetto."""

    def setUp(self):
        super().setUp()
        self.spegni_la_seconda_difesa()

    # Ogni strada prepara il progetto e dice con quali comandi semplici git ci entrerebbe (None: non con tutte le versioni).
    def fermo_e_salvato(self) -> list[tuple[str, ...]] | None:
        self.dentro("sotto")
        return [("add", "-A")]

    def assorbito(self) -> list[tuple[str, ...]] | None:
        self.dentro("sotto", assorbito=True)
        return [("add", "-A")]

    def con_un_nome_pieno_di_segni(self) -> list[tuple[str, ...]] | None:
        self.dentro(STRANO)
        return [("add", "-A")]

    def con_il_nome_di_un_file_da_non_salvare(self) -> list[tuple[str, ...]] | None:
        self.dentro(".env", assorbito=True)
        return [("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".env")]

    def con_il_nome_di_una_base_dati_piu_giu(self) -> list[tuple[str, ...]] | None:
        self.dentro("dati/x.db", assorbito=True)
        return [("rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", "*.db", ":(glob)**/*.db")]

    def con_il_nome_di_una_chiave_riacceso(self) -> list[tuple[str, ...]] | None:
        (self.progetto / "chiavi").mkdir()
        (self.progetto / "chiavi/.gitignore").write_text("!credentials-certs.json\n", encoding="utf-8")
        self.dentro("chiavi/credentials-certs.json", assorbito=True, salvato=False)
        return [("add", "-A"), ("rm", "-q", "--cached", "--", "chiavi/credentials-certs.json")]

    def con_il_nome_di_una_chiave_gia_preparato(self) -> list[tuple[str, ...]] | None:
        self.dentro("id_rsa", assorbito=True, salvato=False)
        self.git("add", "-f", "id_rsa")
        return [("rm", "-q", "--cached", "--", "id_rsa")]

    def che_lavora_in_una_cartella_nascosta(self) -> list[tuple[str, ...]] | None:
        sotto = self.dentro("sotto")
        nascosta = self.progetto / ".git/nascosta"
        nascosta.mkdir()
        (sotto / "a.txt").rename(nascosta / "a.txt")
        self.git("config", "core.worktree", "../../.git/nascosta", cartella=sotto)
        return [("add", "-A")]

    def scritto_a_mano_nell_elenco(self) -> list[tuple[str, ...]] | None:
        sotto = self.dentro("sotto")
        (self.progetto / ".git/nascosta").mkdir()
        sotto.rename(self.progetto / ".git/nascosta/sub")
        self.git("update-index", "--index-version", "2")
        cambia_nome_nell_elenco(self.progetto / ".git/index", "sotto", ".git/nascosta/sub")
        return [("add", "-A")]

    def dietro_un_collegamento_con_un_nome_da_non_salvare(self) -> list[tuple[str, ...]] | None:
        (self.progetto / "x.sqlite").write_text("dati\n", encoding="utf-8")  # un file vero da togliere: così «git rm» parte
        self.git("add", "-f", "x.sqlite")
        self.dentro("d/x.sqlite", assorbito=True)
        (self.progetto / "d").rename(self.progetto / ".git/nascosta")
        (self.progetto / "d").symlink_to(".git/nascosta")
        return None

    def a_meta_di_un_unione(self) -> list[tuple[str, ...]] | None:
        sotto = self.dentro("sotto")
        punto = self.git("rev-parse", "HEAD", cartella=sotto).strip()
        self.git("update-index", "--force-remove", "sotto")
        tre = "".join(f"160000 {punto} {numero}\tsotto\n" for numero in (1, 2, 3))
        subprocess.run(["git", "update-index", "--index-info"], cwd=self.progetto, input=tre, text=True, check=True)
        return None

    def dato_per_fermo(self) -> list[tuple[str, ...]] | None:
        self.dentro("sotto")
        self.git("update-index", "--assume-unchanged", "sotto")
        return None

    def in_una_cartella_che_non_si_elenca(self) -> list[tuple[str, ...]] | None:
        self.dentro("node_modules/sotto")
        chiusa = self.progetto / "node_modules"
        chiusa.chmod(0o311)
        self.addCleanup(lambda: chiusa.exists() and chiusa.chmod(0o755))
        return None

    STRADE: tuple[Callable[["GitNonEntraTest"], list[tuple[str, ...]] | None], ...] = (
        fermo_e_salvato, assorbito, con_un_nome_pieno_di_segni, con_il_nome_di_un_file_da_non_salvare,
        con_il_nome_di_una_base_dati_piu_giu,
        con_il_nome_di_una_chiave_riacceso, con_il_nome_di_una_chiave_gia_preparato, che_lavora_in_una_cartella_nascosta,
        scritto_a_mano_nell_elenco, dietro_un_collegamento_con_un_nome_da_non_salvare, a_meta_di_un_unione, dato_per_fermo)

    def fermata_scritto_a_mano(self, esito) -> None:
        """L'importazione si ferma e dice perché. Nel cloud la guardia di Claude non legge un elenco scritto a mano e ferma git
        prima della casa: che niente parta e che ci si fermi si guarda anche lì, la frase della casa sul Mac e su GitHub."""
        self.assertEqual(esito.returncode, 1, esito.stdout)
        if GUARDIA_DI_CLAUDE in esito.stderr:
            self.skipTest("l'importazione si è fermata, ma prima della casa ha parlato la guardia di Claude su git: "
                          "la frase della casa si controlla sul Mac e nella copia pubblica")
        self.assertIn(SCRITTO_A_MANO, esito.stderr)

    def test_qualunque_strada_git_resta_nel_deposito_del_progetto(self):
        for strada in self.STRADE:
            with self.subTest(strada=strada.__name__):
                self.rifai()
                semplici = strada(self)
                if semplici:  # la strada c'è davvero: con git semplice ci si entra, il programma parte e la traccia lo vede
                    self.assertTrue(any("git ha lavorato in" in riga for riga in self.copia_con_git_semplice(*semplici)))
                    self.assertTrue(self.segno.exists(), "con git semplice il programma doveva partire")
                    self.segno.unlink()
                esito, viste = self.importa_guardando()
                self.niente_partito()
                self.assertEqual(viste, [])
                if strada.__name__ == "scritto_a_mano_nell_elenco":
                    self.fermata_scritto_a_mano(esito)
                    self.assertIn("'.git/nascosta/sub'", esito.stderr)
                else:
                    self.assertEqual(esito.returncode, 0, esito.stderr)
                    self.assertIn("Fatto.", esito.stdout)

    def test_un_elenco_scritto_a_mano_ferma_anche_con_le_maiuscole(self):
        """Sul Mac «.GIT» e «.git» sono la stessa cartella."""
        for nome in (".GIT/nascosta/sub", "a/.Git/sub"):
            with self.subTest(nome=nome):
                self.rifai()
                sotto = self.dentro("sotto")
                (self.progetto / nome).parent.mkdir(parents=True, exist_ok=True)
                sotto.rename(self.progetto / nome)
                self.git("update-index", "--index-version", "2")
                cambia_nome_nell_elenco(self.progetto / ".git/index", "sotto", nome)
                prima = self.git("rev-parse", "HEAD")
                esito, viste = self.importa_guardando()
                self.niente_partito()
                self.assertEqual(viste, [])
                self.assertEqual(self.git("rev-parse", "HEAD"), prima)
                self.fermata_scritto_a_mano(esito)
                self.assertIn(repr(nome), esito.stderr)
                self.assertIn("Non ho salvato niente", esito.stderr)

    @unittest.skipIf(os.geteuid() == 0, "l'amministratore legge tutte le cartelle: il caso non si vede")
    def test_anche_in_una_cartella_che_non_si_lascia_elencare(self):
        self.assertIsNone(self.in_una_cartella_che_non_si_elenca())
        esito, viste = self.importa_guardando()
        self.niente_partito()
        self.assertEqual(viste, [])
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_anche_pubblicando_git_resta_nel_deposito_del_progetto(self):
        self.dentro("sotto", assorbito=True)
        self.dentro("id_rsa")  # un nome da chiave nella storia: per questo serve l'opzione qui sotto
        self.dentro("x.sqlite")
        ambiente = self.github_sul_disco()
        traccia = self.dir / "traccia.json"
        esito = self.importa("--ho-cambiato-le-chiavi", GIT_TRACE2_EVENT=str(traccia), **ambiente)
        self.niente_partito()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        arrivo = self.dir / "github/io/progetto.git"  # il GitHub finto è una cartella: lì git ci lavora, ed è giusto
        viste = [riga for riga in self.fuori_dal_deposito(traccia, self.progetto) if str(arrivo) not in riga]
        self.assertEqual(viste, [])
        self.assertEqual(self.git("log", "-1", "--format=%s", "main", cartella=arrivo).strip(), "Import in Ai-Software-House")


class SiSalvaComePrimaTest(ConUnDepositoDentro):
    """Saltare i depositi dentro non deve cambiare che cosa si salva. Qui i depositi sono normali, e le difese tutte accese."""

    def normale(self, nome: str, salvato: bool = True) -> Path:
        sotto = self.dentro(nome, salvato=False)
        for voce in ("filter.x.clean", "hook.x.command", "hook.x.event"):
            self.git("config", "--unset", voce, cartella=sotto)
        if salvato:
            self.git("add", "-f", nome)
            self.git("commit", "-q", "-m", "con un deposito dentro")
        return sotto

    def nel_salvataggio(self) -> dict[str, str]:
        """Nome → tipo (160000 è un deposito dentro) di quello che c'è nell'ultimo salvataggio."""
        righe = self.git("ls-tree", "-r", "-z", "HEAD").split("\0")[:-1]
        return {riga.partition("\t")[2]: riga.split(" ", 1)[0] for riga in righe}

    def test_un_deposito_con_il_nome_di_una_chiave_resta_e_le_chiavi_vere_no(self):
        """Il deposito dentro non è un file: di suo si salva solo il punto. I file con quei nomi restano fuori come sempre."""
        for riaccese, dentro, chiave, tracciato in (("*.key", "chiavi/certs.key", "chiavi/mia.key", ".env"),
                                                    ("credentials*.json", "chiavi/credentials-certs.json",
                                                     "chiavi/credentials-mie.json", "x.sqlite")):
            with self.subTest(dentro=dentro, tracciato=tracciato):
                nel_recinto.salta_con_una_chiave(dentro, chiave, tracciato)
                self.rifai()
                (self.progetto / "chiavi").mkdir()
                (self.progetto / "chiavi/.gitignore").write_text(f"!{riaccese}\n", encoding="utf-8")
                (self.progetto / chiave).write_text("SEGRETO\n", encoding="utf-8")
                self.normale(dentro, salvato=False)
                self.normale("dati/x.db")
                self.normale(tracciato)
                (self.progetto / "dati/vero.db").write_text("dati\n", encoding="utf-8")
                self.git("add", "-f", "dati/vero.db")
                self.git("commit", "-q", "-m", "una base dati salvata per sbaglio")
                esito = self.importa()
                self.assertEqual(esito.returncode, 0, esito.stderr)
                salvati = self.nel_salvataggio()
                self.assertEqual({nome: salvati.get(nome) for nome in (dentro, "dati/x.db", tracciato)},
                                 {dentro: "160000", "dati/x.db": "160000", tracciato: "160000"})
                self.assertNotIn(chiave, salvati)
                self.assertNotIn("dati/vero.db", salvati)
                self.assertIn(f"non la salvo: {chiave}", esito.stdout)
                self.assertNotIn(f"non la salvo: {dentro}", esito.stdout)
                self.assertIn("file '*.db' già tracciati", esito.stdout)
                self.assertNotIn(f"file '{tracciato.replace('x.', '*.')}' già tracciati", esito.stdout)
                self.assertTrue((self.progetto / "dati/vero.db").exists())

    def test_un_deposito_diventato_un_file_di_chiavi_non_si_salva(self):
        for nome, detto in ((".env", ".env"), ("x.sqlite", "*.sqlite")):
            with self.subTest(nome=nome):
                nel_recinto.salta_con_una_chiave(nome)
                self.rifai()
                sotto = self.normale(nome)
                shutil.rmtree(sotto)
                sotto.write_text("SEGRETO=1\n", encoding="utf-8")
                esito = self.importa()
                self.assertEqual(esito.returncode, 0, esito.stderr)
                self.assertNotIn(nome, self.nel_salvataggio())
                self.assertIn(f"file '{detto}' già tracciati", esito.stdout)
                self.assertEqual(sotto.read_text(encoding="utf-8"), "SEGRETO=1\n")

    def test_andato_avanti_tolto_o_cambiato_si_salva_come_fa_git(self):
        casi = ("andato avanti", "nome strano", "in una cartella da non salvare", "tolto", "diventato un file",
                "dietro un collegamento", "a metà di un'unione", "senza salvataggi")
        avanti = ("andato avanti", "nome strano", "in una cartella da non salvare", "a metà di un'unione")
        for caso in casi:
            with self.subTest(caso=caso):
                self.rifai()
                nome = {"nome strano": STRANO, "in una cartella da non salvare": "node_modules/sotto"}.get(caso, "d/sotto")
                sotto = self.normale(nome)
                (self.progetto / "nuovo.txt").write_text("nuovo\n", encoding="utf-8")
                prima = self.git("rev-parse", f"HEAD:{nome}").strip()
                if caso in avanti:
                    self.git("commit", "-q", "--allow-empty", "-m", "avanti", cartella=sotto)
                if caso == "tolto":
                    shutil.rmtree(sotto)
                if caso == "diventato un file":
                    shutil.rmtree(sotto)
                    sotto.write_text("ora è un file\n", encoding="utf-8")
                if caso == "dietro un collegamento":
                    (self.progetto / "d").rename(self.progetto / "vero")
                    (self.progetto / "d").symlink_to("vero")
                if caso == "a metà di un'unione":
                    self.git("update-index", "--force-remove", nome)
                    tre = "".join(f"160000 {prima} {numero}\t{nome}\n" for numero in (1, 2, 3))
                    subprocess.run(["git", "update-index", "--index-info"], cwd=self.progetto, input=tre, text=True, check=True)
                if caso == "senza salvataggi":
                    self.git("checkout", "-q", "--orphan", "vuoto", cartella=sotto)
                # una variabile del Terminale che cambia come git legge i nomi non deve cambiare niente
                esito, viste = self.importa_guardando(GIT_LITERAL_PATHSPECS="1", GIT_ICASE_PATHSPECS="1")
                self.assertEqual(esito.returncode, 0, esito.stderr)
                self.assertEqual(viste, [])
                salvati = self.nel_salvataggio()
                self.assertEqual(salvati["nuovo.txt"], "100644")
                if caso == "in una cartella da non salvare":
                    self.assertEqual(self.git("check-ignore", "--no-index", "node_modules/").strip(), "node_modules/")
                if caso in avanti:
                    self.assertEqual(self.git("rev-parse", f"HEAD:{nome}"), self.git("rev-parse", "HEAD", cartella=sotto))
                    self.assertNotEqual(self.git("rev-parse", f"HEAD:{nome}").strip(), prima)
                elif caso == "senza salvataggi":
                    self.assertEqual(self.git("rev-parse", f"HEAD:{nome}").strip(), prima)
                elif caso == "diventato un file":
                    self.assertEqual(salvati[nome], "100644")
                elif caso == "dietro un collegamento":
                    self.assertEqual((salvati.get(nome), salvati["d"], salvati["vero/sotto"]), (None, "120000", "160000"))
                else:
                    self.assertNotIn(nome, salvati)
                self.assertEqual(self.git("status", "--porcelain", "--ignore-submodules=dirty"), "")

    def test_se_git_non_sa_dire_l_elenco_o_segnare_il_punto_ci_si_ferma(self):
        vero = shutil.which("git")
        elenco = "non riesco a leggere l'elenco dei file di git"
        casi = ((" ls-files -s -z ", 1, elenco), (" ls-files -s -z ", 2, elenco), (" ls-files -s -z ", 3, elenco),  # lo chiede tre volte
                (" diff-files --raw ", 1, "non riesco a preparare il salvataggio"),
                (" update-index --add --remove ", 1, "non riesco a preparare il salvataggio"))
        conta = self.dir / "conta"
        for quando, volta, detto in casi:
            with self.subTest(quando=quando, volta=volta):
                self.rifai()
                sotto = self.normale("sotto")
                self.git("commit", "-q", "--allow-empty", "-m", "avanti", cartella=sotto)
                (self.progetto / "id_rsa").write_text("SEGRETO\n", encoding="utf-8")
                prima = self.git("rev-parse", "HEAD").strip()
                conta.unlink(missing_ok=True)
                self.a.finto("git", f'case " $* " in *"{quando}"*) echo x >> "{conta}"\n'
                                    f'[[ $(wc -l < "{conta}") -eq {volta} ]] && exit 1;; esac\nexec "{vero}" "$@"')
                esito = self.importa()
                (self.a.bin / "git").unlink()
                self.assertEqual(esito.returncode, 1, esito.stdout)
                self.assertIn(detto, esito.stderr)
                self.assertIn("Non ho salvato niente", esito.stderr)
                self.assertEqual(self.git("rev-parse", "HEAD").strip(), prima)


class SecondaDifesaTest(ConUnDepositoDentro):
    """Il controllo di prima: quello che non riesce a guardare, o che porterebbe git dove non ha guardato, ferma."""

    def ferma(self) -> str:
        prima = self.foto(self.progetto)
        with self.assertRaises(SystemExit) as uscita:
            pc.controlla(self.progetto)
        self.assertEqual(self.foto(self.progetto), prima)
        return str(uscita.exception.code)

    def pulito(self, nome: str) -> Path:
        sotto = self.dentro(nome)
        for voce in ("filter.x.clean", "hook.x.command", "hook.x.event"):
            self.git("config", "--unset", voce, cartella=sotto)
        return sotto

    @unittest.skipIf(os.geteuid() == 0, "l'amministratore legge tutte le cartelle: il caso non si vede")
    def test_una_cartella_che_non_si_lascia_elencare_ferma(self):
        """Git, se il nome lo sa già, ci entra lo stesso. La copia di scorta queste tre le salta: non si fermerebbe nessuno."""
        for nome in ("node_modules", "venv", "roba"):
            with self.subTest(nome=nome):
                self.rifai()
                self.dentro(f"{nome}/sotto")
                chiusa = self.progetto / nome
                chiusa.chmod(0o311)
                self.addCleanup(lambda chiusa=chiusa: chiusa.exists() and chiusa.chmod(0o755))
                self.assertEqual(pc.git_fuori(self.progetto), nome)
                with self.assertRaises(SystemExit) as uscita:
                    pc.controlla(self.progetto)
                self.assertIn("non riesco a guardare dentro", str(uscita.exception.code))
                self.assertIn(repr(nome), str(uscita.exception.code))
                esito = self.importa()
                self.niente_partito()
                self.assertEqual(esito.returncode, 1, esito.stdout)
                self.assertIn("non riesco a guardare dentro", esito.stderr)
                self.assertEqual(list((self.a.home / "Desktop").iterdir()), [])  # nemmeno la copia di scorta
                chiusa.chmod(0o755)

    def test_il_messaggio_dice_quale_cartella_non_si_lascia_guardare(self):
        """Lo stesso, con un giro delle cartelle finto: così si prova anche dove chi lancia le prove legge tutto."""
        def giro(cima, onerror, **_altro):
            onerror(PermissionError(13, "chiusa", os.path.join(cima, "roba", "chiusa")))
            return iter(())

        with mock.patch.object(pc.os, "walk", giro):
            self.assertEqual(pc.git_fuori(self.progetto), "roba/chiusa")
            errore = self.ferma()
        self.assertIn("una cartella dove non riesco a guardare dentro: 'roba/chiusa'", errore)
        self.assertIn("Mi fermo senza scrivere niente", errore)

    def test_un_deposito_che_lavora_in_un_altra_cartella_ferma(self):
        """«core.worktree» è una voce buona solo se porta alla cartella del deposito, come nei sottomoduli veri."""
        sotto = self.pulito("sotto")
        nascosta = self.progetto / ".git/nascosta"
        nascosta.mkdir()
        for dove in ("../../.git/nascosta", str(nascosta), "../..", str(self.fuori)):
            with self.subTest(dove=dove):
                self.git("config", "core.worktree", dove, cartella=sotto)
                errore = self.ferma()
                self.assertIn(NON_ACCETTO, errore)
                self.assertIn("'core.worktree'", errore)
                self.assertIn("in un'altra cartella", errore)
        for dove in ("..", str(sotto)):  # scritta in tutti e due i modi porta lì: va bene
            self.git("config", "core.worktree", dove, cartella=sotto)
            pc.controlla(self.progetto)
        esito = self.importa()
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_un_sottomodulo_vero_e_una_sua_cartella_di_lavoro_in_piu_passano(self):
        self.git("submodule", "--quiet", "add", str(self.deposito("altro")), "sotto")
        self.git("commit", "-q", "-m", "sotto")
        self.git("worktree", "add", "-q", "../lavoro", "-b", "lavoro", cartella=self.progetto / "sotto")
        pc.controlla(self.progetto)  # lì il «core.worktree» del foglio comune porta a «sotto», e git non lo segue
        # con «worktreeConfig» git lo segue anche dalla cartella di lavoro in più: allora deve portare proprio lì
        self.git("config", "extensions.worktreeConfig", "true", cartella=self.progetto / "sotto")
        errore = self.ferma()
        self.assertIn("'core.worktree'", errore)
        self.assertIn("in un'altra cartella", errore)

    def test_un_deposito_scaricato_a_meta_non_prende_i_pezzi_da_un_deposito_del_progetto(self):
        """Salvando, git andrebbe a prendere lì quello che manca, e in quel deposito le difese dello script non valgono."""
        sotto = self.pulito("sotto")
        self.git("init", "-q", "--bare", "scorta.git")
        self.git("config", "remote.origin.promisor", "true", cartella=sotto)
        for indirizzo in ("../scorta.git", str(self.progetto / "scorta.git"), f"file://{self.progetto}/scorta.git", "ext::sh -c x"):
            with self.subTest(indirizzo=indirizzo):
                self.git("config", "remote.origin.url", indirizzo, cartella=sotto)
                errore = self.ferma()
                self.assertIn("'remote.origin.url'", errore)
                self.assertIn("i pezzi che mancano", errore)
        for indirizzo in ("https://github.com/io/altro.git", str(self.fuori / "altro.git"), "git@github.com:io/altro.git"):
            self.git("config", "remote.origin.url", indirizzo, cartella=sotto)
            pc.controlla(self.progetto)
        self.git("config", "remote.origin.url", "../scorta.git", cartella=sotto)
        self.git("config", "--unset", "remote.origin.promisor", cartella=sotto)
        pc.controlla(self.progetto)  # scaricato per intero: da lì git non prende niente
        self.git("config", "extensions.partialClone", "origin", cartella=sotto)
        self.assertIn("i pezzi che mancano", self.ferma())


if __name__ == "__main__":
    unittest.main()
