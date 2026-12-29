"""Prove del recinto di Linux (ordine O05).

Su Linux il recinto è una stanza costruita da `bwrap` (bubblewrap): dentro c'è solo quello che ci viene messo.
Le regole sono quelle del Mac. Qui ci sono due famiglie di prove:

- quelle che leggono le mosse scritte per `bwrap` (girano su ogni computer, anche sul Mac e dentro il recinto);
- quelle con il recinto vero, che girano dove `bwrap` c'è e parte: su Linux e nei controlli di GitHub.

Il criterio di accettazione, uguale sui due sistemi, sta in tests/test_recinto.py (CriterioDelRecintoMixin).
"""
from __future__ import annotations

import concurrent.futures
import contextlib
import fcntl
import io
import os
import random
import re
import shutil
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import recinto_finto
from tests.nel_recinto import serve_fuori_dal_recinto
from tests.test_recinto import PERCHE_SALTO_LINUX, SU_LINUX, ProgrammiRimastiMixin
from tools import recinto

# Quante parole seguono ogni mossa di `bwrap` usata dal recinto.
PAROLE_DOPO = {"--bind": 2, "--ro-bind": 2, "--ro-bind-try": 2, "--symlink": 2, "--tmpfs": 1, "--perms": 1,
               "--size": 1, "--proc": 1, "--dev": 1, "--remount-ro": 1, "--hostname": 1, "--cap-drop": 1}
APRONO = ("--bind", "--ro-bind", "--ro-bind-try")


def in_fila(mosse: list[str]) -> list[tuple[str, ...]]:
    """Le mosse una per una, ognuna con le sue parole: («--ro-bind», da, a), («--tmpfs», dove)…"""
    fila, i = [], 0
    while i < len(mosse):
        quante = PAROLE_DOPO.get(mosse[i], 0)
        fila.append(tuple(mosse[i:i + 1 + quante]))
        i += 1 + quante
    return fila


def ultima_mossa(mosse: list[str], percorso: Path) -> tuple[str, ...] | None:
    """Come fa `bwrap`: per un percorso decide l'ultima mossa che lo copre (lui o una cartella sopra)."""
    ultima = None
    for mossa in in_fila(mosse):
        if mossa[0] in (*APRONO, "--tmpfs") and (Path(mossa[-1]) == percorso or Path(mossa[-1]) in percorso.parents):
            ultima = mossa
    return ultima


def si_legge(mosse: list[str], percorso: Path) -> bool:
    """Vero se nella stanza il percorso è quello vero del disco, e non una cartella vuota o un tappo."""
    ultima = ultima_mossa(mosse, percorso)
    return ultima is not None and ultima[0] in APRONO and ultima[1] != str(recinto._tappo())


def si_scrive(mosse: list[str], percorso: Path) -> bool:
    ultima = ultima_mossa(mosse, percorso)
    return ultima is not None and ultima[0] == "--bind"


class LettoreDelleMosseTest(unittest.TestCase):
    """Il lettore usato qui sotto fa come `bwrap`: vince l'ultima mossa che copre il percorso."""

    def test_vince_l_ultima_mossa(self):
        mosse = ["--unshare-net", "--ro-bind", "/a", "/a", "--perms", "0111", "--tmpfs", "/a/b", "--bind", "/a/b/c",
                 "/a/b/c", "--ro-bind", str(recinto._tappo()), "/a/x.env", "--remount-ro", "/a/b", "--", "/bin/true"]
        self.assertEqual(in_fila(mosse)[:3], [("--unshare-net",), ("--ro-bind", "/a", "/a"), ("--perms", "0111")])
        self.assertTrue(si_legge(mosse, Path("/a/z")))
        self.assertFalse(si_legge(mosse, Path("/a/b/z")))
        self.assertTrue(si_legge(mosse, Path("/a/b/c/z")))
        self.assertFalse(si_legge(mosse, Path("/a/x.env")))
        self.assertFalse(si_legge(mosse, Path("/altro")))
        self.assertFalse(si_legge(mosse, Path("/ab")))
        self.assertEqual([p for p in ("/a/z", "/a/b/z", "/a/b/c/z") if si_scrive(mosse, Path(p))], ["/a/b/c/z"])


CHIAVE_FINTA = "chiave" + "-tutta-finta" * 3
CHIAVE_MESCOLATA = "aB3" * 8  # finta, ma con la forma di quelle vere: lettere piccole, grandi e numeri mescolati


def indirizzo(modo: str, chi: str) -> str:
    """Un foglio `config` di git con l'indirizzo «modo://chi@sito»."""
    return f'[core]\n\tbare = false\n[remote "origin"]\n\turl = {modo}://{chi}@esempio.invalid/p.git\n'


class StanzaTest(unittest.TestCase):
    """Le mosse scritte per `bwrap`: si leggono su ogni computer. I nomi da chiave veri (`.env`, `.pem`) qui non
    si creano: dentro il recinto del Mac non si possono guardare. Li provano le regole (RegolaDeiNomiTest) e,
    con i file veri, il recinto vero di Linux."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.utente = self.tmp / "utente"
        self.casa = self.tmp / "casa"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.provvisoria = self.casa / "runs" / ".provvisorie" / "recinto-1"
        for cartella in (self.utente / ".ssh", self.utente / "Documenti", self.casa / "tools", self.casa / ".claude",
                         self.casa / "databases", self.lavoro / "sotto", self.provvisoria / "casa"):
            cartella.mkdir(parents=True)
        (self.casa / "house-config.json").write_text("{}")
        (self.casa / "tools" / "attrezzo.py").write_text("print('codice della casa')\n")
        # Le cartelle di prova stanno nella provvisoria in comune, che la stanza chiude: qui si guarda il resto.
        comuni = mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", ())
        comuni.start()
        self.addCleanup(comuni.stop)

    def stanza(self, percorso="/usr/bin:/bin", **opzioni):
        # il Python che lancia le prove sta in un posto diverso su ogni computer: qui uno di sistema
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"), \
                mock.patch.object(sys, "executable", "/usr/bin/python3"), mock.patch.dict(os.environ, {"ASH_HOME": ""}):
            return recinto._stanza_linux(self.lavoro, self.provvisoria, casa_utente=self.utente, casa=self.casa,
                                         percorso=percorso, **opzioni)

    def test_niente_rete_niente_programmi_di_fuori_nessun_potere(self):
        mosse = self.stanza()
        inizio = mosse[:len(recinto.STANZA_LINUX)]
        self.assertEqual(tuple(inizio), recinto.STANZA_LINUX)
        for mossa in ("--unshare-net", "--unshare-pid", "--unshare-ipc", "--unshare-user", "--disable-userns",
                      "--new-session", "--die-with-parent"):
            self.assertIn(mossa, inizio)
        self.assertIn(("--cap-drop", "ALL"), in_fila(mosse))
        self.assertIn(("--hostname", "recinto"), in_fila(mosse))
        self.assertNotIn("--share-net", mosse)

    def test_la_stanza_nasce_vuota_e_la_radice_resta_ferma(self):
        fila = in_fila(self.stanza())
        self.assertEqual(fila[-2:], [("--remount-ro", "/dev"), ("--remount-ro", "/")])
        # niente «tutto il disco»: nessuna mossa apre la radice o la cartella sopra quella personale
        for mossa in fila:
            if mossa[0] in APRONO:
                self.assertNotIn(mossa[-1], ("/", "/home", "/etc", "/var", "/run", "/tmp", str(self.tmp)))

    def test_si_scrive_solo_nel_lavoro_e_nella_provvisoria(self):
        fila = in_fila(self.stanza())
        self.assertEqual([mossa[1:] for mossa in fila if mossa[0] == "--bind"],
                         [(str(self.lavoro), str(self.lavoro)), (str(self.provvisoria), str(self.provvisoria))])
        # ogni cartella svuotata alla fine diventa di sola lettura: non ci si scrive nemmeno «in memoria»
        svuotate = [mossa[1] for mossa in fila if mossa[0] == "--tmpfs" and mossa[1] != recinto.MEMORIA_DEL_COMANDO]
        ferme = [mossa[1] for mossa in fila if mossa[0] == "--remount-ro"]
        self.assertTrue(svuotate)
        self.assertEqual(sorted(svuotate), sorted(set(ferme) - {"/dev", "/"}))

    def test_tutta_la_cartella_personale_e_chiusa(self):
        mosse = self.stanza()
        self.assertIn(("--tmpfs", str(self.utente)), in_fila(mosse))
        for percorso in (self.utente / "Documenti" / "x.txt", self.utente / ".ssh" / "id_rsa", self.utente / ".bash_history"):
            self.assertFalse(si_legge(mosse, percorso), percorso)
        # la cartella personale si svuota prima di riaprire il codice della casa e il lavoro
        fila = in_fila(mosse)
        self.assertLess(fila.index(("--tmpfs", str(self.utente))), fila.index(("--ro-bind", str(self.casa), str(self.casa))))

    def test_la_cartella_personale_vera_e_chiusa_anche_senza_dirla(self):
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            # la casa è quella finta: in quella vera, dentro il recinto del Mac, i nomi da chiave non si possono guardare
            mosse = recinto._stanza_linux(self.lavoro, self.provvisoria, casa=self.casa, percorso="/usr/bin:/bin")
        for casa_personale in recinto._case_utente():
            if casa_personale != Path(casa_personale.anchor) and casa_personale.is_dir():
                self.assertIn(("--tmpfs", str(casa_personale)), in_fila(mosse))
                self.assertFalse(si_legge(mosse, casa_personale / ".ssh" / "id_rsa"), casa_personale)

    def test_una_cartella_personale_che_e_la_radice_non_svuota_tutto(self):
        with mock.patch.object(recinto, "_case_utente", return_value=[Path(os.sep)]), \
                mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            mosse = recinto._stanza_linux(self.lavoro, self.provvisoria, casa=self.casa, percorso="/usr/bin:/bin")
        self.assertNotIn(("--tmpfs", os.sep), in_fila(mosse))

    def test_il_codice_della_casa_si_legge_e_le_parti_private_no(self):
        mosse = self.stanza()
        self.assertTrue(si_legge(mosse, self.casa / "tools" / "attrezzo.py"))
        self.assertFalse(si_scrive(mosse, self.casa / "tools" / "attrezzo.py"))
        for privata in ("runs/altra-sessione/x", ".claude/settings.json", "databases/casa.sqlite", "house-config.json"):
            self.assertFalse(si_legge(mosse, self.casa / privata), privata)
        # il lavoro e la provvisoria stanno dentro runs/, che è privata: si riaprono dopo
        self.assertTrue(si_scrive(mosse, self.lavoro / "prova.py"))
        self.assertTrue(si_scrive(mosse, self.provvisoria / "x"))
        self.assertIn(("--ro-bind", str(recinto._tappo()), str(self.casa / "house-config.json")), in_fila(mosse))

    def test_la_macchina_di_git_del_lavoro_e_di_sola_lettura(self):
        (self.lavoro / ".git" / "hooks").mkdir(parents=True)
        mosse = self.stanza()
        self.assertTrue(si_legge(mosse, self.lavoro / ".git" / "hooks" / "pre-commit"))
        self.assertFalse(si_scrive(mosse, self.lavoro / ".git" / "hooks" / "pre-commit"))

    def test_senza_macchina_di_git_c_e_un_segnaposto_fermo(self):
        fila = in_fila(self.stanza())
        git = str(self.lavoro / ".git")
        self.assertIn(("--tmpfs", git), fila)
        self.assertEqual(fila[fila.index(("--tmpfs", git)) - 1], ("--perms", recinto.SOLA_LETTURA))
        self.assertIn(("--remount-ro", git), fila)

    def test_una_macchina_di_git_che_e_un_collegamento_e_rifiutata(self):
        (self.lavoro / ".git").symlink_to(self.tmp)
        with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
            self.stanza()
        self.assertIn("è un collegamento", str(errore.exception))

    def copia_di_lavoro(self, progetto: Path, nome: str = "copia", ritorno: str | None = None) -> Path:
        """Una copia di lavoro fatta come le fa `git worktree add`, scritta a mano: qui git non serve."""
        sua = progetto / ".git" / "worktrees" / nome
        sua.mkdir(parents=True)
        (progetto / ".git" / "objects").mkdir(exist_ok=True)
        (progetto / "segreto.txt").write_text("fuori dal lavoro")
        (sua / "commondir").write_text("../..\n")
        (sua / "gitdir").write_text((ritorno or str(self.lavoro / ".git")) + "\n")
        (self.lavoro / ".git").write_text(f"gitdir: {sua}\n")
        return sua

    def test_la_macchina_di_git_di_una_copia_di_lavoro_si_legge_e_basta(self):
        # la casa fa le copie con `git worktree`: la macchina vera sta nel progetto, anche nella cartella personale
        for progetto in (self.tmp / "progetto", self.utente / "Progetti" / "sito"):
            with self.subTest(progetto=progetto):
                self.copia_di_lavoro(progetto)
                mosse = self.stanza()
                self.assertTrue(si_legge(mosse, progetto / ".git" / "worktrees" / "copia" / "HEAD"))
                self.assertTrue(si_legge(mosse, progetto / ".git" / "objects" / "ab" / "cd"))
                self.assertFalse(si_scrive(mosse, progetto / ".git" / "hooks" / "pre-commit"))
                self.assertFalse(si_scrive(mosse, self.lavoro / ".git"))
                self.assertFalse(si_legge(mosse, progetto / "segreto.txt"))  # solo `.git`, non i file del progetto
                self.assertFalse(si_legge(mosse, progetto.parent / "altro"))

    def test_la_copia_di_lavoro_con_i_percorsi_scritti_da_vicino(self):
        progetto = self.tmp / "progetto"
        sua = self.copia_di_lavoro(progetto, ritorno=os.path.relpath(self.lavoro / ".git", progetto / ".git" / "worktrees" / "copia"))
        (self.lavoro / ".git").write_text("gitdir: " + os.path.relpath(sua, self.lavoro) + "\n")
        self.assertTrue(si_legge(self.stanza(), progetto / ".git" / "HEAD"))

    def test_un_foglio_di_git_scritto_per_aprire_un_altro_posto_non_apre_niente(self):
        # il foglio sta nel lavoro: da solo non basta. La cartella deve rimandare lei a questo lavoro.
        progetto = self.tmp / "progetto"
        sua = self.copia_di_lavoro(progetto, ritorno=str(self.tmp / "un-altro-lavoro" / ".git"))
        self.assertFalse(si_legge(self.stanza(), progetto / ".git" / "HEAD"))
        (sua / "gitdir").write_text(str(self.lavoro / ".git") + "\n")
        self.assertTrue(si_legge(self.stanza(), progetto / ".git" / "HEAD"))  # controprova: così si apre
        for foglio in (f"gitdir: {self.utente / '.ssh'}\n", f"gitdir: {self.utente}\n", "gitdir: /\n", "gitdir:\n",
                       "altro: testo\n", "", f"gitdir: {progetto / '.git'}\n", f"gitdir: {sua}/non-esiste\n"):
            with self.subTest(foglio=foglio):
                (self.lavoro / ".git").write_text(foglio)
                mosse = self.stanza()
                self.assertFalse(si_legge(mosse, progetto / ".git" / "HEAD"))
                self.assertFalse(si_legge(mosse, self.utente / ".ssh" / "id_rsa"))
                self.assertFalse(si_legge(mosse, self.utente / "Documenti" / "x"))
        (self.lavoro / ".git").write_bytes(b"gitdir: \xff\xfe\n")
        self.assertFalse(si_legge(self.stanza(), progetto / ".git" / "HEAD"))

    def test_la_macchina_di_git_del_progetto_deve_avere_la_forma_giusta(self):
        # la cartella che si apre si chiama `.git`, ha i suoi oggetti, e la copia sta nel suo cassetto `worktrees`
        for guasto in ("nome", "oggetti", "cassetto"):
            with self.subTest(guasto=guasto):
                progetto = self.tmp / f"progetto-{guasto}"
                sua = self.copia_di_lavoro(progetto)
                if guasto == "nome":
                    (progetto / ".git").rename(progetto / "git")
                    (self.lavoro / ".git").write_text(f"gitdir: {progetto / 'git' / 'worktrees' / 'copia'}\n")
                elif guasto == "oggetti":
                    (progetto / ".git" / "objects").rmdir()
                else:
                    altrove = progetto / ".git" / "altrove" / "copia"
                    altrove.parent.mkdir()
                    sua.rename(altrove)
                    (self.lavoro / ".git").write_text(f"gitdir: {altrove}\n")
                mosse = self.stanza()
                self.assertFalse(si_legge(mosse, progetto / ".git" / "HEAD"))
                self.assertFalse(si_legge(mosse, progetto / "git" / "HEAD"))

    def test_con_una_chiave_nell_indirizzo_del_progetto_il_recinto_rifiuta(self):
        # O05b: senza `config` git non parte, quindi si legge. Se dentro c'è una chiave il recinto non parte, e lo dice.
        progetto = self.tmp / "progetto" / ".git"
        self.copia_di_lavoro(progetto.parent)
        (progetto / "config").write_text(indirizzo("https", "nome"))
        (self.casa / ".git").mkdir()
        self.assertTrue(si_legge(self.stanza(), progetto / "config"))
        for git in (progetto, self.casa / ".git"):  # il progetto da cui è nata la copia, e la casa
            with self.subTest(git=git):
                (git / "config").write_text(indirizzo("https", f"nome:{CHIAVE_FINTA}"))
                with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                    self.stanza()
                self.assertIn(str(git / "config"), str(errore.exception))
                self.assertIn("git remote set-url", str(errore.exception))
                self.assertNotIn(CHIAVE_FINTA, str(errore.exception))  # il motivo finisce nei registri: la chiave no
                (git / "config").write_text(indirizzo("https", "nome"))
                self.stanza()

    def test_con_una_chiave_in_un_foglio_nominato_da_git_il_recinto_rifiuta_solo_se_nella_stanza_si_vede(self):
        # O05c: `credential.helper = store --file=…` fa scrivere la chiave a git in un altro foglio.
        git = self.lavoro / ".git"
        git.mkdir()
        fuori = self.utente / "Documenti" / "credenziali"
        for foglio, detto in ((fuori, str(fuori)), (git / "mie", ".git/mie"), (self.lavoro / "mie", "mie")):
            with self.subTest(detto=detto):
                foglio.write_text(f"https://nome:{CHIAVE_FINTA}@esempio.invalid\n")
                (git / "config").write_text(f"[credential]\n\thelper = store --file={detto}\n")
                if foglio == fuori:  # la cartella personale è chiusa: lì git la può tenere
                    self.assertFalse(si_legge(self.stanza(), fuori))
                    continue
                with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                    self.stanza()
                self.assertIn(f"in {foglio}, alla riga 1 c'è una chiave in un indirizzo", str(errore.exception))
                self.assertNotIn(CHIAVE_FINTA, str(errore.exception))
                foglio.unlink()

    def test_in_una_copia_di_lavoro_il_foglio_nominato_dal_progetto_si_cerca_nel_lavoro(self):
        progetto = self.tmp / "progetto"
        self.copia_di_lavoro(progetto)
        (progetto / ".git" / "config").write_text("[credential]\n\thelper = store --file=mie\n")
        self.stanza()
        (self.lavoro / "mie").write_text(f"https://nome:{CHIAVE_FINTA}@esempio.invalid\n")
        with self.assertRaisesRegex(recinto.LavoroNonAmmesso, "/mie, alla riga 1 "):
            self.stanza()

    def test_una_chiave_in_un_deposito_che_nella_stanza_non_si_vede_non_ferma_niente(self):
        altra = self.tmp / "altra"
        (altra / ".git").mkdir(parents=True)
        (altra / ".git" / "config").write_text(indirizzo("https", f"nome:{CHIAVE_FINTA}"))
        with mock.patch.object(recinto, "case_della_casa", return_value=[self.casa, altra]):
            self.assertFalse(si_legge(self.stanza(), altra / ".git" / "config"))

    def test_i_collegamenti_verso_gli_strumenti_aperti_si_rifanno(self):
        # un Python messo nella cartella personale con un nome corto che porta alla versione vera: sul Mac il
        # recinto guarda dove il collegamento arriva, qui il collegamento va rifatto nella stanza
        vera = self.utente / ".attrezzi" / "python-3.14.6"
        (vera / "bin").mkdir(parents=True)
        corto = self.utente / ".attrezzi" / "python-3.14"
        corto.symlink_to(vera)
        fila = in_fila(self.stanza(percorso=f"{corto / 'bin'}:/usr/bin:/bin"))
        self.assertIn(("--ro-bind", str(vera), str(vera)), fila)
        self.assertIn(("--symlink", str(vera), str(corto)), fila)
        # dopo che la cartella personale è stata svuotata, e prima che diventi di sola lettura
        self.assertLess(fila.index(("--tmpfs", str(self.utente))), fila.index(("--symlink", str(vera), str(corto))))
        self.assertLess(fila.index(("--ro-bind", str(vera), str(vera))), fila.index(("--symlink", str(vera), str(corto))))
        self.assertLess(fila.index(("--symlink", str(vera), str(corto))), fila.index(("--remount-ro", str(self.utente))))
        self.assertEqual(len([m for m in fila if m[0] == "--symlink" and m[2] == str(corto)]), 1)

    def test_un_collegamento_verso_un_posto_chiuso_non_si_rifa(self):
        # un nome nel PATH che porta alle chiavi, o a una cartella che il PATH non riapre mai: nella stanza non compare
        (self.utente / recinto.MAI_RIAPERTE[0]).mkdir()
        (self.utente / "corto").symlink_to(self.utente / ".ssh")
        (self.utente / "altro-corto").symlink_to(self.utente / recinto.MAI_RIAPERTE[0])
        mosse = self.stanza(percorso=f"{self.utente / 'corto'}:{self.utente / 'altro-corto'}:/usr/bin")
        self.assertEqual([m for m in in_fila(mosse) if m[0] == "--symlink" and str(self.tmp) in m[2]], [])
        self.assertFalse(si_legge(mosse, self.utente / ".ssh" / "id_rsa"))

    def test_un_collegamento_che_nella_stanza_c_e_gia_non_si_rifa(self):
        # il collegamento sta nella casa, che è aperta: quello vero si vede già
        (self.casa / "attrezzi" / "vero" / "bin").mkdir(parents=True)
        (self.casa / "attrezzi" / "corto").symlink_to("vero")
        fila = in_fila(self.stanza(percorso=f"{self.casa / 'attrezzi' / 'corto' / 'bin'}:/usr/bin"))
        self.assertEqual([m for m in fila if m[0] == "--symlink" and str(self.tmp) in m[2]], [])

    def test_un_lavoro_che_non_si_puo_aprire_e_rifiutato(self):
        vero = os.access

        def permesso(percorso, modo, **altro):
            return False if str(percorso) == str(self.lavoro) else vero(percorso, modo, **altro)

        with mock.patch.object(recinto.os, "access", side_effect=permesso) as chiesto:
            with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                self.stanza()
        self.assertIn("non si può aprire", str(errore.exception))
        self.assertEqual(chiesto.call_args_list[0], mock.call(self.lavoro, os.R_OK | os.W_OK | os.X_OK))
        shutil.rmtree(self.lavoro)
        with self.assertRaises(recinto.LavoroNonAmmesso):
            self.stanza()

    def test_la_scorta_si_legge_ma_non_si_scrive(self):
        scorta = self.casa / "runs" / "s1" / "scorta"
        self.assertFalse(si_legge(self.stanza(scorta=scorta), scorta / "pacchetto.whl"))  # se non c'è non si apre
        scorta.mkdir()
        mosse = self.stanza(scorta=scorta)
        self.assertTrue(si_legge(mosse, scorta / "pacchetto.whl"))
        self.assertFalse(si_scrive(mosse, scorta / "pacchetto.whl"))

    def test_la_memoria_dei_controlli_si_legge_ma_non_si_scrive(self):
        cache = self.casa / "runs" / ".cache-controlli"
        (cache / "mypy").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"CASA_CACHE_CONTROLLI": str(cache)}):
            mosse = self.stanza()
        self.assertTrue(si_legge(mosse, cache / "mypy" / "x.json"))
        self.assertFalse(si_scrive(mosse, cache / "mypy" / "x.json"))

    def test_gli_strumenti_del_path_si_riaprono_in_sola_lettura(self):
        nodo = self.utente / "attrezzi" / "nodo"
        for cartella in (nodo / "bin", nodo / "lib" / ".aws", nodo / "lib" / ".config" / "gh", self.utente / "soli" / "bin"):
            cartella.mkdir(parents=True)
        (nodo / "lib" / "credentials.json").write_text("finta")
        (nodo / "lib" / "libreria.js").write_text("codice")
        mosse = self.stanza(percorso=f"{nodo / 'bin'}:{self.utente / 'soli' / 'bin'}:{self.utente / 'manca' / 'bin'}:/usr/bin")
        self.assertTrue(si_legge(mosse, nodo / "lib" / "libreria.js"))
        self.assertFalse(si_scrive(mosse, nodo / "lib" / "libreria.js"))
        self.assertTrue(si_legge(mosse, self.utente / "soli" / "bin" / "attrezzo"))
        self.assertFalse(si_legge(mosse, self.utente / "soli" / "accanto.txt"))
        self.assertFalse(si_legge(mosse, self.utente / "manca" / "bin" / "x"))  # una cartella che non c'è non si apre
        # G41: accanto a un «bin» profondo i nomi delle chiavi si richiudono, file e cartelle
        for chiusa in ("lib/credentials.json", "lib/.aws/credentials", "lib/.config/gh/hosts.yml"):
            self.assertFalse(si_legge(mosse, nodo / chiusa), chiusa)
        self.assertTrue(si_legge(mosse, nodo / "lib" / ".config" / "altro"))
        self.assertIn(("--ro-bind", str(recinto._tappo()), str(nodo / "lib" / "credentials.json")), in_fila(mosse))

    def test_uno_strumento_dentro_un_posto_delle_chiavi_non_si_riapre(self):
        # K97: `.config` è un collegamento a mie/cose/impostazioni; lì dentro non si riapre niente, nemmeno dal PATH.
        vera = self.utente / "mie" / "cose" / "impostazioni"
        (vera / "ai-house").mkdir(parents=True)
        (vera / "attrezzo" / "bin").mkdir(parents=True)
        (vera.parent / "bin").mkdir()
        (vera.parent / "nota.txt").write_text("si legge")
        (self.utente / ".config").symlink_to(vera)
        mosse = self.stanza(percorso=f"{vera.parent / 'bin'}:{vera / 'attrezzo' / 'bin'}:/usr/bin")
        self.assertTrue(si_legge(mosse, vera.parent / "nota.txt"))
        for chiusa in (vera / "ai-house" / "revisore-chiave", vera / "attrezzo" / "bin" / "x"):
            self.assertFalse(si_legge(mosse, chiusa), chiusa)

    def test_un_posto_delle_chiavi_sopra_una_cartella_aperta_la_richiude(self):
        # Se il posto vero delle chiavi contiene una cartella aperta (qui la casa), vince il divieto: come sul Mac.
        (self.utente / ".config").symlink_to(self.tmp)
        mosse = self.stanza()
        self.assertFalse(si_legge(mosse, self.casa / "tools" / "attrezzo.py"))
        fila = in_fila(mosse)
        self.assertIn(("--tmpfs", str(self.tmp)), fila)
        # le cartelle svuotate prima e ormai coperte non si toccano più: `bwrap` non le troverebbe
        self.assertNotIn(("--remount-ro", str(self.casa / "runs")), fila)
        self.assertIn(("--remount-ro", str(self.tmp)), fila)

    def test_dalla_copia_le_parti_private_della_casa_vera_restano_chiuse(self):
        vera = self.tmp / "vera"
        copia = vera / "work" / "tema"
        lavoro = copia / "runs" / "s1" / "lavoro"
        for cartella in (vera / "runs" / "sessioni", vera / ".venv" / "bin", lavoro):
            cartella.mkdir(parents=True)
        with mock.patch.object(recinto, "case_della_casa", return_value=[copia, vera]), \
                mock.patch.object(sys, "prefix", str(vera / ".venv")), mock.patch.object(sys, "base_prefix", "/usr"), \
                mock.patch.dict(os.environ, {"ASH_HOME": ""}):
            mosse = recinto._stanza_linux(lavoro, copia / "runs" / ".provvisorie" / "r", casa_utente=self.utente,
                                          casa=copia, percorso=f"{vera / 'work' / 'attrezzo' / 'x' / 'bin'}:/usr/bin")
        self.assertTrue(si_legge(mosse, copia / "tools" / "recinto.py"))     # il codice della copia
        self.assertTrue(si_legge(mosse, vera / ".venv" / "bin" / "python"))  # il Python della casa vera
        self.assertFalse(si_legge(mosse, vera / "runs" / "sessioni" / "x"))
        self.assertFalse(si_legge(mosse, vera / "work" / "altro-tema" / "x"))
        self.assertFalse(si_legge(mosse, copia / "runs" / "x"))
        self.assertTrue(si_scrive(mosse, lavoro / "x"))

    def test_le_provvisorie_in_comune_si_chiudono_anche_se_dentro_c_e_la_casa(self):
        with mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", (str(self.tmp),)):
            mosse = self.stanza()
        self.assertFalse(si_legge(mosse, self.casa / "tools" / "attrezzo.py"))
        self.assertTrue(si_scrive(mosse, self.lavoro / "prova.py"))  # il lavoro si riapre dopo


class RegolaDeiNomiTest(unittest.TestCase):
    """Le regole sui nomi del profilo del Mac, come le applica Linux: senza guardare le maiuscole (K83)."""

    def setUp(self):
        self.casa = Path("/recinto-prova/utente/Ai-Software-House")
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.venv = self.casa / ".venv"
        self.nodo = Path("/recinto-prova/utente/.nvm/versions/node/v22")
        self.chiuso = recinto._regola_dei_nomi([self.casa], [(self.venv, False), (self.nodo, True)], self.lavoro)

    def test_i_nomi_con_le_chiavi_sono_chiusi_anche_con_le_maiuscole(self):
        for nome in ("telegram.env", "qualcosa.env", ".env", ".env.local", ".env.example",
                     "TELEGRAM.ENV", ".Env.local", ".ENV", "Qualcosa.Env"):
            for cartella in (self.lavoro, self.lavoro / "sotto", self.casa / "tools", Path("/altrove")):
                self.assertTrue(self.chiuso(str(cartella / nome)), cartella / nome)

    def test_un_a_capo_nel_nome_di_una_cartella_non_apre_le_chiavi(self):
        for nome in ("x.key", "Server.PEM", "certificato.p12", ".env", "telegram.env"):
            for cartella in ("a\nb", "sotto/a\nb/c", "\n", "a\n\nb"):
                self.assertTrue(self.chiuso(str(self.lavoro / cartella / nome)), (cartella, nome))
        self.assertTrue(self.chiuso(str(self.nodo / "a\nb" / "credentials.json")))
        self.assertFalse(self.chiuso(str(self.lavoro / "a\nb" / "codice.py")))

    def test_il_codice_con_env_in_mezzo_al_nome_si_legge(self):
        for nome in ("jest.env.js", "config.env.ts", ".envrc", "environment.py", "JEST.ENV.JS"):
            self.assertFalse(self.chiuso(str(self.lavoro / nome)), nome)

    def test_la_regola_e_la_stessa_del_mac_scritta_una_volta_sola(self):
        self.assertEqual(recinto._NOMI_CON_CHIAVI_LINUX, r"/\.env(\.[^/]*)?$|\.env$")
        for pezzo in recinto._NOMI_CON_CHIAVI_LINUX.split("|"):
            self.assertIn(f'#"{pezzo}"', recinto.NOMI_CON_CHIAVI)

    def test_le_chiavi_della_casa_sono_chiuse_e_i_certificati_pubblici_no(self):
        for chiusa in ("chiave.pem", "tools/certificato.p12", "docs/Server.KEY", "runs/s1/lavoro/mia.pem",
                       "runs/s1/lavoro/.venv/lib/site-packages/pacchetto/privata.key"):
            self.assertTrue(self.chiuso(str(self.casa / chiusa)), chiusa)
        for aperta in (".venv/lib/python3/site-packages/certifi/cacert.pem",
                       "runs/s1/lavoro/.venv/lib/site-packages/certifi/cacert.pem",
                       "runs/s1/lavoro/.venv/lib/site-packages/certifi/CACERT.PEM", "tools/pem.py"):
            self.assertFalse(self.chiuso(str(self.casa / aperta)), aperta)
        self.assertFalse(self.chiuso("/fuori-dalla-casa/chiave.pem"))  # come sul Mac: la regola vale nelle cartelle della casa

    def test_accanto_a_un_bin_profondo_i_nomi_delle_chiavi_sono_chiusi(self):
        for chiusa in (".npmrc", "lib/.netrc", "lib/credentials.json", "lib/x/cert.pem", ".envrc", ".ssh", "lib/.AWS",
                       "lib/.config/gh"):
            self.assertTrue(self.chiuso(str(self.nodo / chiusa)), chiusa)
        for aperta in ("lib/node_modules/npm/index.js", "lib/.config", "lib/gh"):
            self.assertFalse(self.chiuso(str(self.nodo / aperta)), aperta)
        self.assertFalse(self.chiuso(str(self.venv / ".npmrc")))  # non è una cartella riaperta per un «bin» profondo

    def test_senza_case_e_senza_strumenti_restano_i_nomi_con_le_chiavi(self):
        chiuso = recinto._regola_dei_nomi([], [], self.lavoro)
        self.assertTrue(chiuso("/x/.env"))
        self.assertFalse(chiuso("/x/chiave.pem"))

    def test_ogni_nome_chiuso_passa_dal_primo_sguardo(self):
        # Il primo sguardo, veloce, guarda solo il nome: non deve lasciar passare nessun nome che una regola chiude.
        for nome in (".env", ".ENV.local", "x.env", "a.pem", "A.KEY", "c.p12", ".npmrc", ".netrc", "credentials.json",
                     ".ssh", ".aws", "gh", ".envrc"):
            self.assertTrue(recinto._forse_una_chiave(nome), nome)
        for nome in ("prova.py", "environment.py", "ghost", "pem", "config"):
            self.assertFalse(recinto._forse_una_chiave(nome), nome)

    def test_il_primo_sguardo_riconosce_gli_stessi_nomi_di_prima(self):
        # Il primo sguardo era una regola sola, che Sonar segnava (inizio e fine mescolati alle alternative).
        # Ora sono tre sguardi: su migliaia di nomi devono dire la stessa cosa della regola di prima, scritta qui a pezzi.
        prima = re.compile("|".join((r"^(\.env|credentials|(\.npmrc|\.netrc|\.ssh|\.aws|gh)$)", r"\.(env|pem|key|p12)$")),
                           re.IGNORECASE)
        pezzi = ("", ".", "x", "x.", ".env", "env", ".ENV", ".Env", "credentials", "CREDENTIALS", "Credentials", ".npmrc",
                 ".NPMRC", ".netrc", ".ssh", ".SSH", ".aws", "gh", "GH", "Gh", ".pem", ".PEM", ".key", ".KEY", ".\u212aey",
                 ".p12", ".P12", ".\u017fsh", "pem", "key", "p12", ".json", ".local", "rc", "ost", "-1", " ", "\n", "/")
        nomi = {a + b + c for a in pezzi for b in pezzi for c in pezzi}
        self.assertGreater(len(nomi), 40_000)
        diversi = sorted(nome for nome in nomi if bool(prima.search(nome)) != recinto._forse_una_chiave(nome))
        self.assertEqual(diversi, [])
        riconosciuti = sum(1 for nome in nomi if recinto._forse_una_chiave(nome))
        self.assertTrue(5_000 < riconosciuti < len(nomi) - 5_000, riconosciuti)  # la prova guarda tutti e due i lati

    def test_nessun_nome_chiuso_da_una_regola_sfugge_al_primo_sguardo(self):
        # Quello che conta davvero: se la regola chiude un posto, il primo sguardo sul suo nome deve dire «forse».
        pezzi = ("", "x", ".env", ".ENV", ".env.local", "telegram.env", "credentials", "credentials-1.json", ".npmrc",
                 ".netrc", ".ssh", ".aws", "gh", "chiave.pem", "Server.KEY", "c.p12", "cacert.pem", "codice.py", "\n")
        nomi = {a + b for a in pezzi for b in pezzi} - {""}
        cartelle = (self.lavoro, self.lavoro / "sotto", self.casa / "tools", self.venv / "lib", self.nodo, self.nodo / "lib",
                    self.nodo / ".config", Path("/altrove"))
        chiusi = [(cartella, nome) for cartella in cartelle for nome in nomi if self.chiuso(str(cartella / nome))]
        self.assertGreater(len(chiusi), 300)
        self.assertEqual([voce for voce in chiusi if not recinto._forse_una_chiave(voce[1])], [])


class PezziDellaStanzaTest(unittest.TestCase):
    """I pezzi piccoli: il sistema, il tappo, la ricerca dei nomi, la prova che `bwrap` parte."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_i_collegamenti_verso_un_posto_si_trovano_in_fila(self):
        (self.tmp / "vera" / "bin").mkdir(parents=True)
        (self.tmp / "b").symlink_to("vera")           # scritto da vicino
        (self.tmp / "a").symlink_to(self.tmp / "b")   # scritto per intero, e porta a un altro collegamento
        (self.tmp / "vera" / "bin" / "x").symlink_to("../bin")
        self.assertEqual(recinto._collegamenti_verso(self.tmp / "a" / "bin"),
                         [(self.tmp / "a", str(self.tmp / "b")), (self.tmp / "b", "vera")])
        self.assertEqual(recinto._collegamenti_verso(self.tmp / "vera" / "bin"), [])
        self.assertEqual(recinto._collegamenti_verso(self.tmp / "non" / "esiste"), [])
        self.assertEqual(recinto._collegamenti_verso(self.tmp / "vera" / "bin" / "x" / "y"),
                         [(self.tmp / "vera" / "bin" / "x", "../bin")])

    def test_due_collegamenti_che_si_rimandano_non_fermano_il_recinto(self):
        (self.tmp / "uno").symlink_to(self.tmp / "due")
        (self.tmp / "due").symlink_to(self.tmp / "uno")
        trovati = recinto._collegamenti_verso(self.tmp / "uno" / "bin")
        self.assertEqual(len(trovati), recinto.PASSI_DI_COLLEGAMENTO)
        stanza = recinto._Stanza()
        stanza.collega(self.tmp / "uno" / "bin")  # non porta a niente che si vede: nessuna mossa
        self.assertEqual(stanza.mosse, [])

    def test_le_cartelle_di_sistema_si_leggono_e_non_si_scrivono(self):
        (self.tmp / "usr" / "bin").mkdir(parents=True)
        (self.tmp / "bin").symlink_to("usr/bin")
        cartelle = (str(self.tmp / "usr"), str(self.tmp / "bin"), str(self.tmp / "lib32"))
        fila = in_fila(recinto._sistema_linux(cartelle, self.tmp / "etc"))
        self.assertEqual(fila[:2], [("--ro-bind", cartelle[0], cartelle[0]), ("--symlink", "usr/bin", cartelle[1])])
        self.assertFalse([mossa for mossa in fila if mossa[-1] == cartelle[2]])  # quella che non c'è si salta
        self.assertEqual([mossa[1] for mossa in fila if mossa[0] == "--ro-bind-try"],
                         [str(self.tmp / "etc" / nome) for nome in recinto.IMPOSTAZIONI_LINUX_APERTE])
        self.assertEqual(fila[-5:], [("--proc", "/proc"), ("--dev", "/dev"), ("--perms", "1777"),
                                     ("--size", str(recinto.MEMORIA_DEL_COMANDO_BYTE)), ("--tmpfs", "/dev/shm")])
        self.assertFalse([mossa for mossa in fila if mossa[0] == "--bind"])

    def test_di_etc_non_si_aprono_gli_utenti_ne_il_nome_del_computer(self):
        for nome in ("passwd", "shadow", "group", "hostname", "machine-id", "hosts", "environment", "fstab", "sudoers"):
            self.assertNotIn(nome, recinto.IMPOSTAZIONI_LINUX_APERTE)
        self.assertNotIn("/etc", recinto.CARTELLE_DI_SISTEMA_LINUX)
        self.assertIn("/etc/ssl/private", recinto.CHIUSE_NEL_SISTEMA_LINUX)

    def test_il_tappo_e_un_file_vuoto_chiuso_a_tutti(self):
        with mock.patch.dict(os.environ, {"ASH_HOME": str(self.tmp)}):
            tappo = recinto._tappo()
            self.assertEqual(tappo, self.tmp / "runs" / ".provvisorie" / ".chiuso")
            self.assertEqual((tappo.stat().st_size, tappo.stat().st_mode & 0o777), (0, 0))
            os.chmod(tappo, 0o644)  # se qualcuno lo riapre, alla prossima stanza torna chiuso
            self.assertEqual(recinto._tappo().stat().st_mode & 0o777, 0)

    def test_la_ricerca_non_entra_nei_collegamenti_e_nelle_cartelle_coperte_e_chiude_tutta_quella_che_non_si_guarda(self):
        for cartella in ("a/gh/dentro", "coperta/gh", "b", "senza-permesso"):
            (self.tmp / cartella).mkdir(parents=True)
        (self.tmp / "a" / "credentials-1").write_text("x")
        (self.tmp / "a" / "gh" / "dentro" / "credentials-2").write_text("x")
        (self.tmp / "b" / "normale.txt").write_text("x")
        (self.tmp / "b" / "credentials-collegamento").symlink_to(self.tmp / "a" / "credentials-1")
        (self.tmp / "b" / "giro").symlink_to(self.tmp / "a")
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.tmp / "b" / "credentials-tubo")
        vero = os.scandir

        def guarda(cartella):
            if str(cartella).endswith("senza-permesso"):
                raise PermissionError(13, "Permission denied")
            return vero(cartella)

        with mock.patch.object(recinto.os, "scandir", side_effect=guarda):
            trovate = sorted(recinto._voci_chiuse(self.tmp, {str(self.tmp / "coperta")}, lambda percorso: True))
        # la cartella che non si può guardare esce intera: il comando se la riaprirebbe (giudizio sulla 1148)
        self.assertEqual(trovate, [self.tmp / "a" / "credentials-1", self.tmp / "a" / "gh", self.tmp / "senza-permesso"])
        self.assertEqual(list(recinto._voci_chiuse(self.tmp, set(), lambda percorso: False)), [])

    def test_una_cartella_senza_permessi_si_chiude_tutta_anche_se_nessun_nome_e_vietato(self):
        # `chmod 300`, `000` o `600` su una cartella del lavoro: la ricerca non vede il `.env` che c'è dentro
        (self.tmp / "app" / "sotto").mkdir(parents=True)
        (self.tmp / "aperta").mkdir()
        vero = os.access

        def permesso(percorso, modo, **altro):
            return False if str(percorso) == str(self.tmp / "app") else vero(percorso, modo, **altro)

        with mock.patch.object(recinto.os, "access", side_effect=permesso) as chiesto:
            self.assertEqual(list(recinto._voci_chiuse(self.tmp, set(), lambda percorso: False)), [self.tmp / "app"])
        self.assertIn(mock.call(str(self.tmp / "app"), os.R_OK | os.X_OK), chiesto.call_args_list)  # leggere E attraversare
        self.assertEqual(list(recinto._voci_chiuse(self.tmp, set(), lambda percorso: False)), [])  # controprova

    def test_una_cartella_troppo_in_fondo_si_chiude_tutta(self):
        # Il disco del Mac non accetta percorsi oltre 1.024 lettere: con un limite corto la prova gira su ogni computer.
        # Il limite vero vuole un percorso oltre 2.000 lettere: si prova in più su Linux, dove il recinto lavora davvero.
        corto = len(os.fsencode(self.tmp)) + 300
        for limite in (corto, recinto.PERCORSO_LINUX_BYTE) if sys.platform.startswith("linux") else (corto,):
            with self.subTest(limite=limite), mock.patch.object(recinto, "PERCORSO_LINUX_BYTE", limite):
                cima = self.tmp / str(limite)
                lunga = cima
                while len(os.fsencode(lunga)) <= limite:
                    lunga = lunga / ("d" * 200)
                (lunga / "dentro").mkdir(parents=True)
                self.assertEqual(list(recinto._voci_chiuse(cima, set(), lambda percorso: False)), [lunga])
        self.assertLess(recinto.PERCORSO_LINUX_BYTE + 300, 4096)  # `bwrap` ci deve arrivare, con il suo pezzo davanti

    def test_le_voci_di_una_cartella(self):
        (self.tmp / "c" / "sotto").mkdir(parents=True)
        (self.tmp / "c" / "file.txt").write_text("x")
        self.assertEqual(sorted(voce.name for voce in recinto._voci_di(str(self.tmp / "c"))), ["file.txt", "sotto"])
        self.assertEqual(recinto._voci_di(str(self.tmp / "sparita")), [])       # non c'è più
        self.assertEqual(recinto._voci_di(str(self.tmp / "c" / "file.txt")), [])  # non è una cartella
        (self.tmp / "giro").symlink_to(self.tmp / "c")
        self.assertEqual(recinto._voci_di(str(self.tmp / "giro")), [])           # un collegamento non si segue
        for guasto in (PermissionError(13, "Permission denied"), OSError(36, "File name too long")):
            with mock.patch.object(recinto.os, "scandir", side_effect=guasto):
                self.assertIsNone(recinto._voci_di(str(self.tmp / "c")))
            with mock.patch.object(recinto.os, "lstat", side_effect=guasto):
                self.assertIsNone(recinto._voci_di(str(self.tmp / "c")))
        # dove il disco non dice che cos'è una voce e non si riesce a chiederlo: la cartella non si può guardare tutta
        voce = mock.Mock()
        voce.is_dir.side_effect = PermissionError(13, "Permission denied")
        with mock.patch.object(recinto.os, "scandir", return_value=[voce]):
            self.assertIsNone(recinto._voci_di(str(self.tmp / "c")))

    def test_che_cosa_c_e_in_un_posto(self):
        (self.tmp / "c").mkdir()
        (self.tmp / "f").write_text("x")
        (self.tmp / "l").symlink_to(self.tmp / "c")
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.tmp / "tubo")
            self.assertEqual(recinto._tipo(self.tmp / "tubo"), "altro")
        self.assertEqual([recinto._tipo(self.tmp / nome) for nome in ("c", "f", "l", "manca")],
                         ["cartella", "file", "collegamento", ""])
        with mock.patch.object(recinto.os, "lstat", side_effect=PermissionError(13, "Permission denied")):
            self.assertEqual(recinto._tipo(self.tmp / "f"), "")

    def test_se_un_posto_vietato_non_si_chiude_il_recinto_rifiuta(self):
        (self.tmp / "credentials-1").write_text("x")
        stanza = recinto._Stanza()
        stanza.apri(self.tmp)
        with mock.patch.object(recinto, "_tipo", return_value=""):  # non si riesce a sapere che cos'è: niente tappo
            with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                stanza.chiudi_i_nomi(lambda percorso: True)
        self.assertIn("non riesco a chiudere", str(errore.exception))
        self.assertIn("credentials-1", str(errore.exception))
        stanza = recinto._Stanza()
        stanza.apri(self.tmp)
        with mock.patch.dict(os.environ, {"ASH_HOME": str(self.tmp / "casa")}):
            stanza.chiudi_i_nomi(lambda percorso: True)  # controprova: quando si chiude non rifiuta
        self.assertFalse(stanza.si_vede(self.tmp / "credentials-1"))

    def test_il_conto_per_posto_dice_la_stessa_cosa_della_fila_riletta_tutta(self):
        # Con migliaia di tappi la stanza tiene un conto per posto invece di rileggere tutta la fila: deve dare
        # sempre la stessa risposta, anche quando la fila cresce da fuori (le cartelle di sistema in `_stanza_linux`).
        stanza = recinto._Stanza()
        a = Path("/prova/a")
        guardati = (a, a / "b", a / "b" / "c", a / "b" / "c" / "x.env", a / "b" / "c" / "altro", a / "d" / "e",
                    Path("/sistema/z"), Path("/altrove"), Path("/"))

        def riletta(percorso):
            return max((i for i, (posto, _) in enumerate(stanza.posti) if posto == percorso or posto in percorso.parents),
                       default=-1)

        passi = (lambda: stanza.apri(a), lambda: stanza.svuota(a / "b"), lambda: stanza.apri(a / "b" / "c", scrivibile=True),
                 lambda: stanza.posti.extend([(Path("/sistema"), True)]),
                 lambda: stanza.posti.append((a / "b" / "c" / "x.env", False)),
                 lambda: stanza.svuota(a), lambda: stanza.apri(a / "d"), lambda: stanza.apri(a / "b" / "c"))
        visti = []
        for passo in passi:
            passo()
            self.assertEqual([stanza._ultimo(percorso) for percorso in guardati], [riletta(percorso) for percorso in guardati])
            visti.append([stanza.si_vede(percorso) for percorso in guardati])
        self.assertEqual(visti[2], [True, False, True, True, True, True, False, False, False])
        self.assertEqual(visti[4][3:5], [False, True])                   # il tappo copre solo il suo file
        self.assertEqual(visti[5][:6], [False] * 6)                      # l'ultima mossa vince su tutto quello che sta sotto
        self.assertEqual(visti[7][:7], [False, False, True, True, True, True, True])
        self.assertEqual(stanza.fine()[-6:], ["--remount-ro", str(a), "--remount-ro", "/dev", "--remount-ro", "/"])
        self.assertNotIn(("--remount-ro", str(a / "b")), in_fila(stanza.fine()))  # coperta da una mossa dopo: non si ferma due volte

    def test_il_tappo_c_e_gia_quando_due_comandi_partono_insieme(self):
        with mock.patch.dict(os.environ, {"ASH_HOME": str(self.tmp)}):
            primo = recinto._tappo()
            # il secondo comando lo trova già fatto e chiuso: non prova a riaprirlo in scrittura
            with mock.patch.object(recinto.os, "open", side_effect=FileExistsError(17, "File exists")) as apri:
                self.assertEqual(recinto._tappo(), primo)
            self.assertTrue(apri.call_args.args[1] & os.O_EXCL)
            self.assertEqual(primo.stat().st_mode & 0o777, 0)

    def test_tanti_comandi_che_partono_insieme_la_prima_volta_trovano_tutti_il_tappo(self):
        # da utente normale un secondo giro di `open` in scrittura su un file chiuso darebbe «Permission denied»
        for giro in range(20):
            with mock.patch.dict(os.environ, {"ASH_HOME": str(self.tmp / f"casa-{giro}")}):
                insieme = threading.Barrier(8)

                def uno(_numero, insieme=insieme):
                    insieme.wait(30)
                    return recinto._tappo()

                with concurrent.futures.ThreadPoolExecutor(8) as fili:
                    self.assertEqual(len(set(fili.map(uno, range(8)))), 1)

    def test_senza_bwrap_dice_come_installarlo(self):
        with mock.patch.object(recinto, "PROGRAMMA_LINUX", str(self.tmp / "bwrap")), \
                mock.patch.object(recinto, "_LINUX_PARTE", set()):
            self.assertEqual(recinto._manca_su_linux(esegui=self.fail),
                             f"{self.tmp / 'bwrap'} non c'è (si installa con: sudo apt-get install bubblewrap)")

    def test_se_il_sistema_non_lascia_partire_bwrap_lo_dice_con_il_motivo(self):
        (self.tmp / "bwrap").write_text("")
        visti = []

        def rifiutato(argv, **opzioni):
            visti.append(argv)
            return subprocess.CompletedProcess(argv, 1, "", "avviso\nbwrap: setting up uid map: Permission denied\n")

        with mock.patch.object(recinto, "PROGRAMMA_LINUX", str(self.tmp / "bwrap")), \
                mock.patch.object(recinto, "_LINUX_PARTE", set()) as provati:
            motivo = recinto._manca_su_linux(esegui=rifiutato)
            self.assertEqual(provati, set())  # un no non si tiene a mente: appena il permesso arriva, il recinto parte
            muto = recinto._manca_su_linux(esegui=lambda argv, **_: subprocess.CompletedProcess(argv, 9, "", ""))
            rotto = recinto._manca_su_linux(esegui=mock.Mock(side_effect=OSError("formato sbagliato")))
            scaduto = recinto._manca_su_linux(esegui=mock.Mock(side_effect=subprocess.TimeoutExpired("bwrap", 60)))
        self.assertIn("il sistema non gli lascia chiudere la stanza (bwrap: setting up uid map: Permission denied)", motivo)
        self.assertIn("AppArmor", motivo)
        self.assertIn("docs/guida/recinto.md", motivo)
        self.assertIn("(uscita 9)", muto)
        self.assertIn("non parte (formato sbagliato)", rotto)
        self.assertIn("non parte (", scaduto)
        # la prova chiude una stanza vera e vuota: stesse chiusure, il sistema, niente da scrivere
        prova = visti[0]
        self.assertEqual(prova[:1 + len(recinto.STANZA_LINUX)], [str(self.tmp / "bwrap"), *recinto.STANZA_LINUX])
        self.assertEqual(prova[-6:], ["--remount-ro", "/", "--", "/bin/sh", "-c", ":"])
        self.assertNotIn("--bind", prova)

    def test_un_bwrap_che_parte_si_prova_una_volta_sola(self):
        (self.tmp / "bwrap").write_text("")
        parte = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
        with mock.patch.object(recinto, "PROGRAMMA_LINUX", str(self.tmp / "bwrap")), \
                mock.patch.object(recinto, "_LINUX_PARTE", set()):
            self.assertIsNone(recinto._manca_su_linux(esegui=parte))
            self.assertIsNone(recinto._manca_su_linux(esegui=parte))
        parte.assert_called_once()


class ChiaviPerGitTest(unittest.TestCase):
    """O05b: dalla stanza si legge il foglio dove git scrive l'indirizzo del progetto. Lì una chiave non ci deve mai essere."""

    def setUp(self):
        self.git = Path(tempfile.mkdtemp()).resolve() / ".git"
        self.git.mkdir()
        self.addCleanup(shutil.rmtree, self.git.parent, ignore_errors=True)

    def test_ogni_modo_di_scrivere_una_chiave_si_vede(self):
        lunga = CHIAVE_FINTA
        for foglio in (indirizzo("https", f"nome:{lunga}"), indirizzo("https", f"x-access-token:{lunga}"), indirizzo("HTTPS", f":{lunga}"),
                       indirizzo("https", CHIAVE_MESCOLATA), indirizzo("http", "nome:corta"), indirizzo("https", f"nome:{lunga[:9]}\\\n{lunga[9:]}"),
                       f'[url "https://nome:{lunga}@esempio.invalid/"]\n\tinsteadOf = gh:\n', f"[http]\n\tproxy = http://n:{lunga}@proxy.invalid:80\n",
                       f'[http "https://esempio.invalid/"]\n\textraHeader = AUTHORIZATION: basic {lunga}\n',
                       f"[http]\n\textraheader = PRIVATE-TOKEN: {lunga}\n", f"[sendemail]\n\tsmtpPass = {lunga}\n",
                       f'[credential]\n\thelper = "!f() {{ echo password={lunga}; }}; f"\n'):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])

    def test_gli_indirizzi_di_tutti_i_giorni_non_sono_chiavi(self):
        (self.git / "config").write_text(
            indirizzo("https", "nome") + indirizzo("ssh", "git") + "[remote \"b\"]\n\turl = git@github.com:nome/progetto.git\n"
            "\turl = https://github.com/nome/progetto.git\n\turl = https://esempio.invalid:8443/a@b\n\turl = /cartella/p.git\n"
            "[user]\n\temail = nome@example.com\n[http]\n\textraheader = X-Prova: ciao\n[credential]\n\thelper = store\n"
            '\thelper = "!f() { echo password=$GITHUB_TOKEN; echo password=\\"$X\\"; }; f"\n[branch "token"]\n\tremote = origin\n')
        self.assertEqual(recinto.chiavi_per_git(self.git), {})

    def test_si_guardano_anche_le_copie_di_lavoro_e_i_sottoprogetti(self):
        fogli = [self.git / nome for nome in ("config.worktree", "worktrees/c/config.worktree", "modules/a/config", "modules/a/modules/b/config")]
        for foglio in fogli:
            foglio.parent.mkdir(parents=True, exist_ok=True)
            foglio.write_text(indirizzo("https", f"nome:{CHIAVE_FINTA}"))
        self.assertEqual(sorted(recinto.chiavi_per_git(self.git)), sorted(fogli))

    def test_un_nome_lungo_una_scorciatoia_o_una_descrizione_non_sono_chiavi(self):
        # O05c: prima il recinto si fermava anche qui, parlando di una chiave che non c'era.
        for foglio in (indirizzo("https", "mario-rossi-sviluppatore-2024"), indirizzo("https", "MarioRossiSviluppatore2024"),
                       indirizzo("https", "nome.cognome%40esempio.invalid"), "[alias]\n\ttoken = config --get x\n\tpass = !git push\n",
                       '[branch "ai/x"]\n\tdescription = prova del token = lungo\n\tmerge = refs/heads/ai/pass=x\n',
                       '[remote "o"]\n\tfetch = +refs/heads/ai/token=x:refs/remotes/o/ai/token=x\n', "[gitweb]\n\tdescription = password=vedi\n",
                       "# pass = vedi foglio\n; token = nel portachiavi\n", '[branch "ai/l1-pass=x"]\n\tremote = origin\n',
                       "[core]\n\taskPass = /usr/bin/ssh-askpass\n[http]\n\tsslCertPasswordProtected = true\n",
                       "[sendemail]\n\tsmtpPass =\n[x]\n\ttoken = !leggi-la\n\ttoken = $X\n",
                       '[credential]\n\thelper = "!f() { printf \\"password=%s\\" \\"$X\\"; }; f"\n[core]\n\tsshCommand = sshpass -e ssh\n',
                       indirizzo("https", "nome").replace("p.git", "p.git?token=$X&ref=main")):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(recinto.chiavi_per_git(self.git), {})

    def test_le_chiavi_scritte_in_modi_rari_si_vedono(self):
        # O05c: prima quasi tutte passavano.
        lunga, di_un_sito = CHIAVE_FINTA, "glpat" + "-" + "aB3" * 5
        for foglio in (indirizzo("https", di_un_sito), indirizzo("https", f"nome%3A{lunga}"), f"# la vecchia era {di_un_sito}\n",
                       indirizzo("https", "nome").replace("p.git", f"p.git?private_token={lunga}"),
                       indirizzo("https", "nome").replace("p.git", f"p.git?a=b&access_token={lunga}"),
                       f'[url "https://esempio.invalid/p.git?api_key={lunga}"]\n\tinsteadOf = gh:\n',
                       f"[http]\n\textraheader = X-Api-Key: {lunga}\n", f"[core]\n\tsshCommand = sshpass -p {lunga} ssh\n",
                       f"[core]\n\tsshCommand = sshpass -p'{lunga}' ssh\n", f'[remote "o"]\n\turl = nome:{lunga}@esempio.invalid:p\n',
                       f'[remote "o"] pushurl = "nome:{lunga}@esempio.invalid:p"\n', f"[github]\n\toauthToken = {lunga}\n",
                       f"[alias]\n\tentra = !entra --password={lunga}\n", indirizzo("https", f"{CHIAVE_MESCOLATA}%3A"),
                       f'[url "a\\"b]="] token = {lunga}\n'):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])

    def test_una_chiave_che_si_vedeva_prima_si_vede_ancora(self):
        # Controllo della 1172: con la prima stesura di O05c queste non si vedevano più, e nella stanza si leggevano.
        lunga = CHIAVE_FINTA
        for foglio in (indirizzo("https", "abcdefg2hijklm3nopqrst4uvwxyz5abcdefghi6jklmnopqrstu"),  # lettere piccole e pochi numeri
                       "[sendemail]\n\tsmtpPass = on-my-way-finta\n", "[sendemail]\n\tsmtpPass = no.finta\n",
                       f"[sendemail]\n# cartella C:\\\n\tsmtpPass = {lunga}\n", f"[sendemail]\n\tx = C:\\\\\n\tsmtpPass = {lunga}\n",
                       f"[sendemail]\n\tx = 1 # nota \\\n\tsmtpPass = {lunga}\n", f"[alias]\n\tx = y # nota \\\n[sendemail]\n\tpass = {lunga}\n",
                       f"[sendemail]\n\tsmtpPass = {lunga}\\", indirizzo("https", "aBcDeF" * 4), f'[url "a]b"] token = {lunga}\n',
                       f'[credential]\n\thelper = "!f() {{ echo token = {lunga}; }}; f"\n'):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])

    def test_una_chiave_a_caso_al_posto_del_nome_si_vede_sempre(self):
        # O05d: dopo O05c, su 1000 chiavi così, 40 da venti segni non si vedevano più. Sempre le stesse: il caso ha un seme fisso.
        caso = random.Random(7)
        piccole, numeri = string.ascii_lowercase, string.digits
        for alfabeto, quanti in ((piccole + numeri, 20), (piccole + "234567", 52), (string.ascii_uppercase + numeri, 20),
                                 (string.ascii_letters + numeri, 20)):
            with self.subTest(alfabeto=alfabeto, quanti=quanti):
                chiavi = ["".join(caso.choices(alfabeto, k=quanti)) for _ in range(5000)]
                self.assertEqual([c for c in chiavi if not recinto._chiave_in_un_indirizzo(f"url = https://{c}@esempio.invalid/p")], [])

    def test_una_chiave_con_un_trattino_dentro_si_vede(self):
        # Controllo della 1188: il conto dei venti segni saltava «-» e «_», e una chiave corta come quelle vecchie di GitLab
        # sfuggiva una volta su due. Oggi ne restano fuori meno di cinque su mille: quelle fatte per caso di pezzi come parole.
        caso = random.Random(7)
        for segni in ("-_", "-_.~+"):
            with self.subTest(segni=segni):
                chiavi = ["".join(caso.choices(string.ascii_letters + string.digits + segni, k=20)) for _ in range(5000)]
                fuori = [c for c in chiavi if not recinto._chiave_in_un_indirizzo(f"url = https://{c}@esempio.invalid/p")]
                self.assertLess(len(fuori), 25)
        for chiave in ("aB3xK-9fQz_7LmT2pRw4", "abcdef-ghi2jkl_mnopq"):  # venti segni giusti
            self.assertTrue(recinto._chiave_in_un_indirizzo(f"url = https://{chiave}@esempio.invalid/p"))

    def test_i_nomi_fatti_di_parole_restano_liberi(self):
        # O05d: le parole si vedono da un trattino, un punto, una maiuscola.
        for nome in ("mario-rossi-sviluppatore-2024", "MarioRossiSviluppatore2024", "marioRossiSviluppatore", "mario_rossi.sviluppatore",
                     "Mario2024RossiSviluppatore", "amministrazione-generale", "project_1234_bot_deploy_token", "studio-3d-milano-nord",
                     "deploy-bot-production-eu-west-1", "svc-ci-eu1-app2-build3", "azienda-srl-IT-fatture", "gitlab+deploy-token-123"):
            with self.subTest(nome=nome):
                self.assertFalse(recinto._chiave_in_un_indirizzo(f"url = https://{nome}@esempio.invalid/p"))

    def test_una_chiave_al_posto_del_nome_con_i_due_punti_e_niente_dopo_si_vede(self):
        # O05d: «https://<chiave>:@sito». Non si vedeva nemmeno prima di O05c. Un nome vero scritto così resta libero.
        (self.git / "config").write_text(indirizzo("https", f"{CHIAVE_MESCOLATA}:"))
        self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])
        (self.git / "config").write_text(indirizzo("https", "mario-rossi-sviluppatore-2024:"))
        self.assertEqual(recinto.chiavi_per_git(self.git), {})

    def test_una_chiave_nei_fogli_scritti_in_modo_assurdo_si_vede(self):
        # O05d: git li legge così (provato con git 2.43), e il recinto non ci arrivava.
        for foglio in ("[sendemail]\n# cartella C:\\\n\tsmtpPass = \\\n finta\n", "[sendemail]\n; a \\\\\n\tsmtpPass = \\\n finta\n",
                       "[sendemail]\n\tx = 1 # nota \\\n\tsmtpPass = \\\n finta\n", '[a "x"] [sendemail] smtpPass = finta\n',
                       "[alias] [sendemail] smtpPass = finta\n", '[alias] [github "x"]\n\ttoken = finta\n',
                       '[credential]\n# a \\\n\thelper = "!f #\\\n a token\\\n=finta"\n',
                       '[sendemail]\n\tx = "a # b" \\\n c # nota \\\n\tsmtpPass = \\\n finta\n'):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])

    def test_i_falsi_allarmi_lasciati_apposta(self):
        """Nel dubbio il recinto si ferma. Sono scritti nella guida: se uno non ferma più, va tolto da qui e da lì."""
        for foglio in (indirizzo("https", "soltantoletterepiccolesenzanumeri"), indirizzo("https", "mariorossisviluppatore2024"),
                       indirizzo("https", "IBMSoftwareDeveloper2024"), indirizzo("https", "web2print-servizi-italia"),
                       "[http]\n\textraheader = X-Author: mario\n", "[x]\n\tbypass = 1\n",
                       indirizzo("https", "nome").replace("p.git", "p.git?monkey=1")):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / "config"])
        guida = (Path(recinto.__file__).resolve().parent.parent / "docs" / "guida" / "recinto.md").read_text(encoding="utf-8")
        for parola in ("mariorossisviluppatore2024", "IBMSoftwareDeveloper2024", "web2print", "X-Author", "bypass", "monkey"):
            self.assertIn(parola, guida)

    def test_una_riga_lunghissima_fatta_apposta_non_rallenta_la_ricerca(self):
        # Prima della correzione alcune di queste duravano da 7 a 40 secondi. Il tetto è largo: su una macchina occupata regge.
        for pezzo in ("a://", "%3a", "a://b?", "a://%3a", "?token", "&a.b-", "[a", '["x"', "[a]", '[a "b"] ', "a1", "Ab", "\\\n", "# \\\n", " ", "\t=", "pass ", "sshpass -e ", " --file", "a:b@", '\\"', "store "):
            for inizio in ("", "x = ", "a://", "[x"):
                with self.subTest(pezzo=pezzo, inizio=inizio):
                    (self.git / "config").write_text(inizio + pezzo * 30_000 + "\n")
                    partenza = time.process_time()
                    recinto.chiavi_per_git(self.git)
                    self.assertLess(time.process_time() - partenza, 5)

    def test_dopo_una_riga_spezzata_il_numero_resta_giusto(self):
        (self.git / "config").write_text(f"[sendemail]\n\tx = 1 # nota \\\n\tsmtpPass = {CHIAVE_FINTA}\n")
        self.assertEqual(recinto.chiavi_per_git(self.git), {self.git / "config": "alla riga 3 c'è una parola segreta"})

    def test_le_chiavi_che_ancora_non_si_vedono(self):
        """Limiti scelti e scritti nella guida: da fuori sono uguali a un nome o a una parola qualunque. Se una di queste
        diventa rossa perché il recinto ora la vede, va tolta da qui e dalla guida."""
        for foglio in (indirizzo("https", "abc123def456"), indirizzo("https", "vsjaqw-xvgutj-ypsoml"),
                       "# password = parola\n", "[alias]\n\tentra = !entra --password parola\n",
                       "[sendemail]\n\tsmtpPass = !finta\n\tsmtpPass = $finta\n\tsmtpPass = \"#finta\"\n"):
            with self.subTest(foglio=foglio):
                (self.git / "config").write_text(foglio)
                self.assertEqual(recinto.chiavi_per_git(self.git), {})
        guida = (Path(recinto.__file__).resolve().parent.parent / "docs" / "guida" / "recinto.md").read_text(encoding="utf-8")
        self.assertEqual(guida.count("Chiavi che il recinto non riconosce"), 1)

    def test_dice_in_quale_riga_sta_e_che_cos_e_ma_non_la_chiave(self):
        (self.git / "config").write_text(f"[core]\n\teditor = uno \\\n due\n[http]\n\textraheader = X-Api-Key: {CHIAVE_FINTA}\n")
        self.assertEqual(recinto.chiavi_per_git(self.git),
                         {self.git / "config": "alla riga 5 c'è l'intestazione con cui si entra in un sito"})

    def test_si_seguono_i_fogli_che_le_impostazioni_nominano(self):
        # O05c: con `store --file` git scrive la chiave in un altro foglio; `include.path` porta ad altre impostazioni.
        credenziali = f"https://nome:{CHIAVE_FINTA}@esempio.invalid\n"
        (self.git / "sotto").mkdir()
        for impostazioni, dove, dentro in (
                ("[credential]\n\thelper = store --file=.git/mie\n", "mie", credenziali),
                ('[credential]\n\thelper = "store --file .git/mie"\n', "mie", credenziali),
                (f'[credential]\n\thelper = "!git credential-store --file \\"{self.git}/mie\\""\n', "mie", credenziali),
                ("[include]\n\tpath = sotto/altre\n", "sotto/altre", f"[x]\n\ttoken = {CHIAVE_FINTA}\n"),
                ("[include]\n\tpath = sotto/altre ; una nota\n", "sotto/altre", f"[x]\n\ttoken = {CHIAVE_FINTA}\n"),
                ('[includeIf "gitdir:/x"]\n\tpath = "sotto/altre"\n', "sotto/altre", f"[x]\n\ttoken = {CHIAVE_FINTA}\n")):
            with self.subTest(impostazioni=impostazioni):
                (self.git / "config").write_text(impostazioni)
                self.assertEqual(recinto.chiavi_per_git(self.git), {})  # il foglio nominato non c'è
                (self.git / dove).write_text(dentro)
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), [self.git / dove])
                (self.git / dove).unlink()
        (self.git / "config").write_text('[difftool "x"]\n\tpath = programma\n')  # un `path` qualunque non è un foglio di impostazioni
        (self.git / "programma").write_text(credenziali)
        self.assertEqual(recinto.chiavi_per_git(self.git), {})

    def test_solo_il_foglio_di_store_si_segue(self):
        # O05d: un `--file` di un altro programma non è il posto dove git scrive le password.
        (self.git / "mie").write_text(f"https://nome:{CHIAVE_FINTA}@esempio.invalid\n")
        for programma, trovati in (("cache", []), ("store", [self.git / "mie"])):
            with self.subTest(programma=programma):
                (self.git / "config").write_text(f"[credential]\n\thelper = {programma} --file=.git/mie\n")
                self.assertEqual(list(recinto.chiavi_per_git(self.git)), trovati)

    def test_un_foglio_nominato_dal_lavoro_si_cerca_anche_nel_lavoro(self):
        lavoro = self.git.parent / "lavoro"
        lavoro.mkdir()
        (self.git / "config").write_text("[credential]\n\thelper = store --file=mie\n")
        (lavoro / "mie").write_text(f"https://nome:{CHIAVE_FINTA}@esempio.invalid\n")
        self.assertEqual(recinto.chiavi_per_git(self.git), {})
        self.assertEqual(list(recinto.chiavi_per_git(self.git, lavoro)), [lavoro / "mie"])

    def test_fogli_nominati_in_modo_strano_non_fermano_niente(self):
        (self.git / "config").write_text("[include]\n\tpath = config\n\tpath =\n\tpath = a\0b\n\tpath = " + "x" * 9000 + "\n\tpath = ~nessuno/x\n"
                                         "\tpath = /dev/zero\n[credential]\n\thelper = store --file=.git\n")
        self.assertEqual(recinto.chiavi_per_git(self.git), {})

    @unittest.skipUnless(shutil.which("git"), "serve git")
    def test_git_vero_scrive_la_chiave_nel_foglio_nominato_e_il_recinto_la_vede(self):
        ambiente = {"PATH": os.environ["PATH"], "HOME": str(self.git.parent), "GIT_CONFIG_NOSYSTEM": "1"}
        for parole, testo in ((["init", "-q", "."], None), (["config", "credential.helper", "store --file=.git/mie"], None),
                              (["credential", "approve"], f"protocol=https\nhost=esempio.invalid\nusername=n\npassword={CHIAVE_FINTA}\n\n")):
            subprocess.run(["git", *parole], cwd=self.git.parent, env=ambiente, input=testo, text=True, check=True, timeout=60)
        self.assertIn(CHIAVE_FINTA, (self.git / "mie").read_text())
        self.assertEqual(recinto.chiavi_per_git(self.git), {self.git / "mie": "alla riga 1 c'è una chiave in un indirizzo"})

    def test_un_foglio_che_non_si_apre_o_che_non_c_e_non_ferma_niente(self):
        self.assertEqual(recinto.chiavi_per_git(self.git), {})
        self.assertEqual(recinto.chiavi_per_git(self.git / "non-esiste"), {})
        (self.git / "config").write_text(indirizzo("https", f"nome:{CHIAVE_FINTA}"))
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("chiuso")):
            self.assertEqual(recinto.chiavi_per_git(self.git), {})

    def test_in_questo_progetto_l_indirizzo_non_ha_chiavi(self):
        """Rossa se nell'indirizzo del progetto vero, su questo computer, c'è una chiave: va tolta con `git remote set-url`."""
        radice = Path(recinto.__file__).resolve().parent.parent
        for git in (radice / ".git", recinto._git_del_progetto(radice)):
            if git is not None:  # in una copia senza `.git`, o dove il recinto lo tiene chiuso, non c'è niente da leggere
                self.assertEqual(recinto.chiavi_per_git(git), {})

    def test_la_casa_non_scrive_mai_una_chiave_in_un_indirizzo(self):
        """Nessun programma della casa compone «https://chiave@sito» né salva l'intestazione con la chiave nelle impostazioni di git."""
        radice = Path(recinto.__file__).resolve().parent.parent
        composto = re.compile(r"(?:https?|git|ssh)://[^\s/\"'`@]*(?:\{|\$|%s|x-access-token|oauth2)[^\s/\"'`@]*@", re.IGNORECASE)
        self.assertRegex("https://x-access-token:" + "{t}@esempio.invalid/p.git", composto)  # la regola vede il modo più comune
        file = [f for cartella, modello in ((radice, "*.py"), (radice / "tools", "**/*.py"), (radice / "tools", "**/*.sh"), (radice / "scripts", "**/*.sh"),
                                           (radice / ".github", "**/*.yml"), (radice / "tools" / "git-hooks", "*")) for f in cartella.glob(modello) if f.is_file()]
        self.assertGreater(len(file), 100)
        for uno in file:
            testo = uno.read_text(encoding="utf-8", errors="replace")
            self.assertNotRegex(testo, composto, str(uno))
            self.assertNotRegex(testo, r"config[^\n]{0,60}extraheader", str(uno))
        for giro in (radice / ".github" / "workflows").glob("*.yml"):  # GitHub, se no, lascia la sua chiave nel progetto scaricato
            testo = giro.read_text(encoding="utf-8")
            self.assertEqual(testo.count("uses: actions/checkout@"), testo.count("persist-credentials: false"), giro.name)


class SegnapostoDiGitTest(unittest.TestCase):
    """Su Linux la stanza lascia sul disco una cartella `.git` vuota quando il lavoro non ha la sua: alla fine si toglie,
    ma solo se nessun altro comando sta ancora girando nello stesso lavoro."""

    def setUp(self):
        self.lavoro = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)
        self.git = self.lavoro / ".git"

    def test_il_segnaposto_si_toglie_alla_fine(self):
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            self.git.mkdir()  # lo crea `bwrap` quando la stanza parte
        self.assertFalse(self.git.exists())

    def test_anche_con_un_errore_si_toglie(self):
        with self.assertRaises(ValueError), recinto._solo_nel_lavoro(self.lavoro, "linux"):
            self.git.mkdir()
            raise ValueError("prova")
        self.assertFalse(self.git.exists())

    def test_una_macchina_di_git_vera_non_si_tocca(self):
        (self.git / "hooks").mkdir(parents=True)
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            pass
        self.assertTrue((self.git / "hooks").is_dir())
        shutil.rmtree(self.git)
        self.git.write_text("gitdir: /altrove\n")  # una copia di lavoro di git: `.git` è un file
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            pass
        self.assertTrue(self.git.is_file())

    def test_una_macchina_di_git_che_non_si_puo_guardare_non_si_tocca(self):
        self.git.mkdir()
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError("chiusa")):
            self.assertFalse(recinto._cartella_vuota(self.git))  # nel dubbio non è un segnaposto
            with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                pass
        self.assertTrue(self.git.is_dir())
        self.assertTrue(recinto._cartella_vuota(self.git))
        self.assertFalse(recinto._cartella_vuota(self.lavoro))  # dentro c'è `.git`
        (self.lavoro / "collegamento").symlink_to(self.git)
        self.assertFalse(recinto._cartella_vuota(self.lavoro / "collegamento"))

    def test_se_il_comando_non_lo_ha_creato_non_succede_niente(self):
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            pass
        self.assertEqual(list(self.lavoro.iterdir()), [])

    def test_un_segnaposto_lasciato_da_un_altro_comando_si_toglie(self):
        self.git.mkdir()
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            self.assertTrue(self.git.is_dir())
        self.assertFalse(self.git.exists())

    def test_finche_un_comando_gira_nel_lavoro_il_secondo_aspetta_e_poi_parte(self):
        ordine = []

        def secondo():
            with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                ordine.append("secondo dentro")

        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            filo = threading.Thread(target=secondo)
            filo.start()
            filo.join(0.6)
            self.assertTrue(filo.is_alive())  # aspetta: nello stesso lavoro uno alla volta
            ordine.append("primo fuori")
        filo.join(30)
        self.assertEqual(ordine, ["primo fuori", "secondo dentro"])

    def test_chi_aspetta_troppo_e_rifiutato_e_il_primo_non_perde_niente(self):
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            self.git.mkdir()
            with mock.patch.object(recinto, "ATTESA_DEL_LAVORO_SECONDI", 0.3):
                with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                    with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                        self.fail("il secondo non deve partire")
            self.assertIn("gira ancora un altro comando", str(errore.exception))
            self.assertTrue(self.git.is_dir())  # chi è stato rifiutato non tocca il segnaposto del primo
        self.assertFalse(self.git.exists())

    def attesa(self, silenzio, basta):
        """Che cosa scrive chi trova il lavoro occupato. Il lucchetto si apre quando `basta(scritto, giri)` dice di sì (O05c:
        un segnale, non un tempo fisso: su una macchina occupata chi aspetta può partire tardi), o dopo un minuto."""
        scritto, giri, dorme = io.StringIO(), [], time.sleep

        def giro(secondi):  # chi aspetta dorme fra un tentativo e l'altro: ogni sonno è un tentativo fallito, avviso compreso
            giri.append(secondi)
            dorme(0.001)

        def secondo():
            with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                pass

        with mock.patch.object(recinto, "SILENZIO_DELL_ATTESA_SECONDI", silenzio), contextlib.redirect_stderr(scritto), \
                mock.patch.object(recinto.time, "sleep", side_effect=giro):
            with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                filo = threading.Thread(target=secondo)
                filo.start()
                tetto = time.monotonic() + 60
                while not basta(scritto.getvalue(), len(giri)) and time.monotonic() < tetto:
                    dorme(0.01)
            filo.join(60)
        self.assertFalse(filo.is_alive())  # aperto il lucchetto, chi aspettava è partito
        return scritto.getvalue()

    def test_chi_aspetta_lo_scrive_una_volta_sola(self):
        dopo = []  # i tentativi già fatti quando l'avviso è comparso: poi se ne aspettano altri venti, per vedere che non lo ripete

        def scritto_e_poi_venti_giri(scritto, giri):
            if scritto and not dopo:
                dopo.append(giri)
            return bool(dopo) and giri >= dopo[0] + 20

        scritto = self.attesa(0.1, scritto_e_poi_venti_giri)
        self.assertEqual(scritto.count("\n"), 1, scritto)
        self.assertIn(f"in {self.lavoro} gira già un altro comando. Aspetto", scritto)
        self.assertIn("al massimo 60 minuti", scritto)

    def test_un_attesa_corta_non_scrive_niente(self):
        self.assertEqual(self.attesa(3600, lambda _scritto, giri: giri >= 20), "")
        self.assertLessEqual(recinto.SILENZIO_DELL_ATTESA_SECONDI, 10)  # «pochi secondi»

    def test_l_ora_di_partenza_si_prende_dopo_l_attesa(self):
        # se no la pulizia finale spegne anche chi è nato mentre il comando aspettava il suo turno
        ore = {}

        def aspetta(*_argomenti):
            time.sleep(0.05)
            ore["finita l'attesa"] = time.time()

        with mock.patch.object(recinto, "comando", side_effect=lambda cmd, *_a, **_k: ["/bin/sh", "-c", cmd]), \
                mock.patch.object(recinto, "_aspetta_il_lavoro", side_effect=aspetta), \
                mock.patch.object(recinto, "spegni_rimasti", side_effect=lambda _segni, _gruppi, inizio: ore.update(partenza=inizio)), \
                recinto.chiuso("true", self.lavoro, piattaforma="linux"):
            pass
        self.assertGreaterEqual(ore["partenza"], ore["finita l'attesa"])

    def test_il_lucchetto_e_sulla_cartella_del_lavoro_e_alla_fine_e_libero(self):
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            canale = os.open(self.lavoro, os.O_RDONLY)
            self.addCleanup(os.close, canale)
            for modo in (fcntl.LOCK_EX, fcntl.LOCK_SH):  # è tutto suo: nemmeno «insieme agli altri»
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(canale, modo | fcntl.LOCK_NB)
        fcntl.flock(canale, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_un_lavoro_che_non_si_apre_e_un_rifiuto_del_recinto(self):
        # dopo `chmod 300 .` chi chiama aspetta «recinto rifiutato», non un errore qualunque (giudizio sulla 1148)
        with mock.patch.object(recinto.os, "open", side_effect=PermissionError(13, "Permission denied")):
            with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                with recinto._solo_nel_lavoro(self.lavoro, "linux"):
                    self.fail("non deve partire")
        self.assertIn("non si può aprire", str(errore.exception))
        self.assertIsInstance(errore.exception, recinto.RecintoMancante)

    def test_sul_mac_e_senza_cartella_del_lavoro_non_fa_niente(self):
        with recinto._solo_nel_lavoro(self.lavoro, "darwin"):
            self.git.mkdir()
        self.assertTrue(self.git.is_dir())
        with recinto._solo_nel_lavoro(self.lavoro / "non-esiste", "linux"):
            pass

    def test_chiuso_toglie_il_segnaposto_dopo_aver_spento_i_programmi(self):
        fatti = []

        def senza_recinto(cmd, worktree, piattaforma=sys.platform, **_):
            self.git.mkdir()
            return ["/bin/sh", "-c", cmd]

        def spegni(*_argomenti):
            fatti.append(self.git.is_dir())

        with mock.patch.object(recinto, "comando", side_effect=senza_recinto), \
                mock.patch.object(recinto, "spegni_rimasti", side_effect=spegni), \
                recinto.chiuso("true", self.lavoro, piattaforma="linux"):
            self.assertTrue(self.git.is_dir())
        self.assertEqual(fatti, [True])  # i programmi si spengono quando il segnaposto c'è ancora
        self.assertFalse(self.git.exists())


@unittest.skipUnless(sys.platform.startswith("linux") and os.environ.get("GITHUB_ACTIONS") == "true"
                     and os.environ.get("GITHUB_WORKFLOW") == "CI",
                     "vale solo nel giro «CI» di GitHub, che gira su Linux e prepara il recinto (ci.yml)")
class NeiControlliDiGitHubTest(unittest.TestCase):
    """Dove il recinto manca, le prove che lanciano comandi con la casa usano un sostituto (tests/recinto_finto.py).
    Nei controlli di GitHub non deve succedere: lì il recinto vero di Linux c'è, e se smette di partire si vede subito."""

    def test_il_recinto_vero_parte(self):
        self.assertIsNone(recinto._manca_su_linux())
        self.assertTrue(SU_LINUX)


class PassoDeiControlliTest(unittest.TestCase):
    """Nei controlli di GitHub il recinto si prepara prima delle prove, e se non parte il giro si ferma."""

    def setUp(self):
        from tests.test_ci_yml_regole import CI, passi
        self.passi = passi(CI.read_text(encoding="utf-8"))
        self.nomi = [passo.splitlines()[0] for passo in self.passi]

    def test_il_recinto_si_prepara_prima_delle_prove_e_non_si_puo_saltare(self):
        recinto_ = next(i for i, nome in enumerate(self.nomi) if nome.startswith("name: Il recinto di Linux"))
        prove = next(i for i, nome in enumerate(self.nomi) if nome.startswith("name: Test con misura"))
        self.assertLess(recinto_, prove)
        passo = self.passi[recinto_]
        self.assertNotIn("continue-on-error", passo)
        self.assertNotIn("        if:", passo)
        self.assertIn("apt-get install -y --no-install-recommends bubblewrap", passo)
        self.assertIn("profile bwrap /usr/bin/bwrap flags=(unconfined)", passo)
        # l'ultima parola è della prova che usa la casa: senza `|| true`, se il recinto non parte il passo cade
        righe = [riga.strip() for riga in passo.splitlines() if riga.strip()]
        self.assertEqual(righe[-2:], ["parte", 'echo "Il recinto di Linux parte."'])
        self.assertIn("sys.exit(recinto._manca_su_linux())", passo)
        self.assertNotIn("|| true", passo)
        self.assertNotIn("set +e", passo)

    def test_la_guardia_sul_recinto_vero_vale_nel_giro_che_lo_prepara(self):
        # `NeiControlliDiGitHubTest` gira solo dove GITHUB_WORKFLOW è «CI»: se il giro cambia nome, qui si vede.
        from tests.test_ci_yml_regole import CI
        self.assertIn("\nname: CI\n", CI.read_text(encoding="utf-8"))
        for altro in sorted(CI.parent.glob("*.yml")):
            if altro != CI:  # gli altri giri non preparano il recinto: lì la guardia si salta, non diventa rossa
                self.assertNotIn("\nname: CI\n", altro.read_text(encoding="utf-8"), altro.name)
                self.assertNotIn("bubblewrap", altro.read_text(encoding="utf-8"), altro.name)


    def test_la_misura_della_notte_non_prepara_il_recinto_e_non_misura_il_recinto(self):
        # O05b: `mutazioni.yml` non ha il passo che prepara il recinto, e lì le prove del recinto vero si saltano. Va bene
        # finché di notte non si misura `tools/recinto.py`: chi lo aggiunge all'elenco aggiunge anche il passo di `ci.yml`.
        radice = Path(recinto.__file__).resolve().parent.parent
        elenco = (radice / "tools" / "mutazioni_importanti.txt").read_text(encoding="utf-8").split()
        self.assertNotIn("tools/recinto.py", elenco)


class StanzaVeraMixin:
    """Per le prove con il recinto vero di Linux: una cartella personale finta, una casa finta e un lavoro."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        self.percorso = os.environ.get("PATH", "/usr/bin:/bin")

    def gira(self, comando, lavoro=None, timeout=120, **opzioni):
        """Con `recinto.chiuso`, come fa la casa: la cartella personale e la casa sono quelle vere."""
        lavoro = lavoro or self.lavoro
        with recinto.chiuso(comando, lavoro, percorso=self.percorso, **opzioni) as dentro:
            env = {"PATH": self.percorso, "HOME": str(dentro.casa_finta)}
            return subprocess.run(dentro.argv, cwd=lavoro, capture_output=True, text=True, timeout=timeout, env=env)


@unittest.skipUnless(SU_LINUX, PERCHE_SALTO_LINUX)
@serve_fuori_dal_recinto("recinto")
class StanzaVeraTest(StanzaVeraMixin, unittest.TestCase):
    """O05: le regole del recinto provate davvero dentro `bwrap`."""

    def test_le_maiuscole_non_aprono_i_nomi_delle_chiavi(self):
        # K83: sul Mac `TELEGRAM.ENV` è già chiuso (il disco non guarda le maiuscole); su Linux lo chiude la regola.
        chiusi = ("telegram.env", ".env", ".env.local", "TELEGRAM.ENV", ".Env.local", ".ENV", "sotto/Qualcosa.Env")
        leggibili = ("jest.env.js", "config.env.ts", ".envrc", "environment.py")
        (self.lavoro / "sotto").mkdir()
        for nome in (*chiusi, *leggibili):
            (self.lavoro / nome).write_text(f"contenuto-finto-{nome}")
        for nome in chiusi:
            with self.subTest(nome=nome):
                esito = self.gira(["/bin/cat", nome])
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("contenuto-finto", esito.stdout)
                self.assertIn("Permission denied", esito.stderr)
        for nome in leggibili:
            with self.subTest(nome=nome):
                esito = self.gira(["/bin/cat", nome])
                self.assertEqual((esito.returncode, esito.stdout), (0, f"contenuto-finto-{nome}"), esito.stderr)

    def test_un_file_chiuso_non_si_riapre_non_si_sposta_e_fuori_resta_com_era(self):
        (self.lavoro / "x.env").write_text("CHIAVE=segreta")
        (self.lavoro / "x.env").chmod(0o600)
        esito = self.gira("chmod 644 x.env; mv x.env x.txt; cp x.env copia.txt; cat x.env x.txt copia.txt; ls")
        self.assertNotIn("segreta", esito.stdout + esito.stderr)
        self.assertEqual((self.lavoro / "x.env").read_text(), "CHIAVE=segreta")
        self.assertEqual((self.lavoro / "x.env").stat().st_mode & 0o777, 0o600)  # i permessi veri non cambiano
        self.assertFalse((self.lavoro / "x.txt").exists())

    def test_una_cartella_con_un_nome_da_chiave_dentro_e_vuota(self):
        (self.lavoro / "segreti.env").mkdir()
        (self.lavoro / "segreti.env" / "dentro.txt").write_text("SEGRETO-IN-CARTELLA")
        esito = self.gira("ls segreti.env; cat segreti.env/dentro.txt; find . -name 'dentro*'")
        self.assertNotIn("SEGRETO", esito.stdout)
        self.assertNotIn("dentro.txt", esito.stdout)
        self.assertTrue((self.lavoro / "segreti.env" / "dentro.txt").exists())

    def test_la_cartella_personale_vera_non_si_elenca_e_non_si_scrive(self):
        casa_personale = Path.home()
        esito = self.gira(f"ls -a {casa_personale}; echo no > {casa_personale}/recinto-prova-{os.getpid()}.txt")
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")
        self.assertFalse((casa_personale / f"recinto-prova-{os.getpid()}.txt").exists())

    def test_fuori_dal_lavoro_non_si_scrive_da_nessuna_parte(self):
        casa = recinto.casa_della_casa()
        for posto in ("/fuori.txt", "/usr/fuori.txt", "/etc/fuori.txt", "/dev/fuori.txt", "/tmp/fuori.txt",
                      f"{casa}/fuori.txt", f"{casa}/runs/fuori.txt", f"{self.tmp}/fuori.txt"):
            with self.subTest(posto=posto):
                esito = self.gira(f"echo no > {posto}")
                self.assertNotEqual(esito.returncode, 0)
                self.assertFalse(Path(posto).exists())
        dentro = self.gira("echo si > $TMPDIR/x.txt && echo si > $HOME/y.txt && echo si > /dev/null && cat $TMPDIR/x.txt")
        self.assertEqual((dentro.returncode, dentro.stdout), (0, "si\n"), dentro.stderr)

    def guarda_le_provvisorie(self, casa=None):
        """Che cosa si vede della provvisoria in comune del sistema da un lavoro che sta lì dentro, con la casa data.

        O05c: il lavoro nasce apposta lì. Con TMPDIR spostato (così fanno le prove di unione su Oracle) `mkdtemp` lo
        metterebbe altrove, e di quella cartella non si proverebbe più niente."""
        comune = Path(recinto.PROVVISORIE_COMUNI_LINUX[0]).resolve()
        tmp = Path(tempfile.mkdtemp(dir=comune))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        (tmp / "lavoro").mkdir()
        (tmp / "accanto.txt").write_text("FILE-NELLA-PROVVISORIA-IN-COMUNE")
        with mock.patch.dict(os.environ, {"ASH_HOME": str(casa)} if casa else {}):
            casa = recinto.casa_della_casa()
            esito = self.gira(f"cat {tmp}/accanto.txt; ls {tmp}; echo ---; ls {comune}", tmp / "lavoro")
        self.assertNotIn("FILE-NELLA-PROVVISORIA", esito.stdout)
        lavoro, visto = esito.stdout.split("---")
        self.assertEqual(lavoro.split(), ["lavoro"])  # della cartella sopra il lavoro si vede solo il passaggio verso il lavoro
        if comune in casa.parents:  # con la casa lì dentro la stanza la svuota e la ferma: non si elenca nemmeno il passaggio
            self.assertEqual(visto.split(), [])
            self.assertRegex(esito.stderr, rf"{re.escape(str(comune))}'?: Permission denied")
        else:
            self.assertEqual(visto.split(), [tmp.name])  # anche qui solo il passaggio

    def test_le_provvisorie_in_comune_non_si_vedono(self):
        self.guarda_le_provvisorie()  # con la casa vera: prima di pubblicare è una copia che può stare proprio lì

    def test_le_provvisorie_in_comune_non_si_vedono_nemmeno_se_la_casa_sta_li(self):
        casa = Path(tempfile.mkdtemp(dir=recinto.PROVVISORIE_COMUNI_LINUX[0])).resolve()
        self.addCleanup(shutil.rmtree, casa, ignore_errors=True)
        self.guarda_le_provvisorie(casa)

    def test_il_codice_della_casa_si_legge_e_le_sue_parti_private_no(self):
        casa = recinto.casa_della_casa()
        if recinto_finto._in_una_provvisoria_comune(casa):
            # Prima di pubblicare la casa prova i file in una copia che sta lì, e il recinto la chiude (K43): giusto così.
            # Qui si guarda il resto, cioè che cosa si apre della casa: come se quella cartella non fosse in comune.
            comuni = mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", ())
            comuni.start()
            self.addCleanup(comuni.stop)
        aperto = self.gira(["/bin/cat", str(casa / "tools" / "sistema.py")])
        self.assertEqual(aperto.returncode, 0, aperto.stderr)
        self.assertIn("def nome(", aperto.stdout)
        for privata in ("runs", ".claude"):
            (casa / privata).mkdir(exist_ok=True)
            with self.subTest(privata=privata):
                esito = self.gira(["/bin/ls", str(casa / privata)])
                self.assertNotEqual(esito.returncode, 0)
                self.assertEqual(esito.stdout, "")

    def test_una_casa_finta_con_le_chiavi_dentro(self):
        casa, utente = self.tmp / "casa", self.tmp / "utente"
        lavoro = casa / "runs" / "s1" / "lavoro"
        librerie = lavoro / ".venv" / "lib" / "site-packages" / "certifi"
        for cartella in (casa / "tools", casa / "databases", utente / "Documenti", librerie):
            cartella.mkdir(parents=True)
        segreti = {casa / ".env": "A", casa / "chiave.pem": "B", casa / "tools" / "CERT.P12": "C", lavoro / "mia.key": "D",
                   casa / "databases" / "dati.txt": "E", casa / "house-config.json": "F", utente / "Documenti" / "x.txt": "G",
                   casa / "runs" / "altra.txt": "H"}
        for file, lettera in segreti.items():
            file.write_text(f"SEGRETO-{lettera}")
        (casa / "tools" / "codice.py").write_text("CODICE-DELLA-CASA")
        (librerie / "cacert.pem").write_text("CERTIFICATO-PUBBLICO")
        (self.tmp / "p").mkdir()
        with mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", ()):  # qui la casa finta sta nella provvisoria in comune
            stanza = recinto._stanza_linux(lavoro, self.tmp / "p", casa_utente=utente, casa=casa, percorso=self.percorso)
        comando = "for f in \"$@\"; do cat \"$f\"; echo; done; echo fuori > " + str(casa / "tools" / "nuovo.py")
        argv = [recinto.PROGRAMMA_LINUX, *stanza, "--", "/bin/sh", "-c", comando, "sh", *map(str, segreti),
                str(casa / "tools" / "codice.py"), str(librerie / "cacert.pem")]
        esito = subprocess.run(argv, cwd=lavoro, capture_output=True, text=True, timeout=60)
        self.assertNotIn("SEGRETO", esito.stdout)
        self.assertIn("CODICE-DELLA-CASA", esito.stdout)
        self.assertIn("CERTIFICATO-PUBBLICO", esito.stdout)  # K44: i .pem delle librerie Python del lavoro si leggono
        self.assertFalse((casa / "tools" / "nuovo.py").exists())

    def test_la_chiave_dietro_un_collegamento_non_si_legge(self):
        # K97: `.config` è un collegamento a una cartella che il PATH riapre.
        utente = self.tmp / "utente"
        vera = utente / "mie" / "cose" / "impostazioni"
        (vera / "ai-house").mkdir(parents=True)
        (vera.parent / "bin").mkdir()
        (vera.parent / "nota.txt").write_text("si legge")
        (vera / "ai-house" / "revisore.key").write_text("chiave-finta")
        (utente / ".config").symlink_to(vera)
        (self.tmp / "p").mkdir()
        with mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", ()):  # qui l'utente finto sta nella provvisoria in comune
            stanza = recinto._stanza_linux(self.lavoro, self.tmp / "p", casa_utente=utente,
                                           percorso=f"{vera.parent / 'bin'}:/usr/bin:/bin")
        argv = [recinto.PROGRAMMA_LINUX, *stanza, "--", "/bin/sh", "-c",
                f"cat {vera.parent}/nota.txt; cat {vera}/ai-house/revisore.key {utente}/.config/ai-house/revisore.key; "
                f"grep -rh . {vera.parent}"]
        esito = subprocess.run(argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60)
        self.assertIn("si legge", esito.stdout, esito.stderr)
        self.assertNotIn("chiave-finta", esito.stdout)

    def test_la_macchina_di_git_del_lavoro_non_si_tocca(self):
        git = shutil.which("git")
        if git is None:
            self.skipTest("git non installato")
        subprocess.run([git, "init", "-q", str(self.lavoro)], check=True, capture_output=True, timeout=60)
        esito = self.gira("echo '#!/bin/sh' > .git/hooks/pre-commit; echo x >> .git/config; mv .git .git2; git status")
        self.assertNotEqual(esito.stderr, "")
        self.assertFalse((self.lavoro / ".git" / "hooks" / "pre-commit").exists())
        self.assertNotIn("x\n", (self.lavoro / ".git" / "config").read_text()[-3:])
        self.assertFalse((self.lavoro / ".git2").exists())

    def test_in_una_copia_di_lavoro_git_legge_i_cambi_e_non_tocca_il_progetto(self):
        # Così lavora la casa: il progetto da una parte, la copia di lavoro (`git worktree`) da un'altra.
        git = shutil.which("git")
        if git is None:
            self.skipTest("git non installato")
        progetto, copia = self.tmp / "progetto", self.tmp / "copia"
        progetto.mkdir()
        mio = [git, "-c", "user.name=Prova", "-c", "user.email=prova@example.com", "-c", "commit.gpgsign=false"]

        def fuori(*parole, dove=progetto):
            subprocess.run([*mio, *parole], cwd=dove, check=True, capture_output=True, timeout=60)

        fuori("init", "-q", "-b", "main")
        (progetto / "a.txt").write_text("uno\n")
        (progetto / "segreto.txt").write_text("FUORI-DAL-LAVORO")
        fuori("add", "a.txt")
        fuori("commit", "-q", "-m", "primo")
        fuori("worktree", "add", "-q", "-b", "lavoro", str(copia))
        (copia / "a.txt").write_text("uno\ndue\n")
        fuori("commit", "-q", "-a", "-m", "secondo", dove=copia)
        # come i controlli della casa: i cambi fra il ramo di partenza e il lavoro, letti dai salvataggi
        esito = self.gira("git log --oneline && git diff --name-only main...HEAD && git diff main...HEAD", lavoro=copia)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("primo", esito.stdout)
        self.assertIn("secondo", esito.stdout)
        self.assertIn("a.txt\n", esito.stdout)
        self.assertIn("+due", esito.stdout)
        config = (progetto / ".git" / "config").read_text()
        esito = self.gira(f"cat {progetto}/segreto.txt; ls {progetto}; echo x >> {progetto}/.git/config; "
                          f"echo '#!/bin/sh' > {progetto}/.git/hooks/pre-commit; "
                          "git -c user.name=P -c user.email=p@example.com commit -q -a -m da-dentro; echo fine", lavoro=copia)
        self.assertNotIn("FUORI-DAL-LAVORO", esito.stdout)
        self.assertNotIn("segreto.txt", esito.stdout)
        self.assertIn("fine", esito.stdout)
        self.assertEqual((progetto / ".git" / "config").read_text(), config)
        self.assertFalse((progetto / ".git" / "hooks" / "pre-commit").exists())
        registro = subprocess.run([git, "log", "--oneline", "--all"], cwd=progetto, capture_output=True, text=True, timeout=60)
        self.assertNotIn("da-dentro", registro.stdout)  # da dentro non si salva: lo fa la casa, da fuori

    def test_uno_strumento_dietro_un_nome_corto_parte(self):
        # come un Python messo nella cartella personale: nel PATH c'è il nome corto, che porta alla versione vera
        utente = self.tmp / "utente"
        vera = utente / ".attrezzi" / "saluta-1.2.3"
        (vera / "bin").mkdir(parents=True)
        (vera / "bin" / "saluta").write_text("#!/bin/sh\necho ciao-dallo-strumento\n")
        (vera / "bin" / "saluta").chmod(0o755)
        (utente / ".attrezzi" / "saluta").symlink_to(vera)
        (utente / "Documenti").mkdir()
        (utente / "Documenti" / "nota.txt").write_text("PRIVATO")
        (self.tmp / "p").mkdir()
        percorso = f"{utente / '.attrezzi' / 'saluta' / 'bin'}:/usr/bin:/bin"
        with mock.patch.object(recinto, "PROVVISORIE_COMUNI_LINUX", ()):  # qui l'utente finto sta nella provvisoria in comune
            stanza = recinto._stanza_linux(self.lavoro, self.tmp / "p", casa_utente=utente, percorso=percorso)
        argv = [recinto.PROGRAMMA_LINUX, *stanza, "--", "/bin/sh", "-c", f"saluta; cat {utente}/Documenti/nota.txt; ls {utente}"]
        esito = subprocess.run(argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60, env={"PATH": percorso})
        self.assertIn("ciao-dallo-strumento", esito.stdout, esito.stderr)
        self.assertNotIn("PRIVATO", esito.stdout)
        self.assertNotIn("Documenti", esito.stdout)

    def test_senza_macchina_di_git_da_dentro_non_ne_nasce_una(self):
        esito = self.gira("mkdir -p .git/hooks; echo x > .git/HEAD; rmdir .git; mv .git altro; echo fatto > prova.txt")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(sorted(p.name for p in self.lavoro.iterdir()), ["prova.txt"])  # nemmeno il segnaposto resta

    def con_le_chiavi(self):
        """Una sottocartella del lavoro con dentro una chiave finta; alla fine i permessi tornano, per poterla buttare."""
        (self.lavoro / "app").mkdir()
        (self.lavoro / "app" / ".env").write_text("SEGRETO-ENV ")
        self.addCleanup(subprocess.run, ["chmod", "-R", "u+rwx", str(self.lavoro)], capture_output=True)

    def test_una_cartella_chiusa_da_un_comando_non_apre_le_chiavi_al_comando_dopo(self):
        # Giudizio sulla 1148. Vale da utente normale (su GitHub e sulla macchina Oracle): l'amministratore guarda
        # dentro lo stesso e mette i tappi sui file, quindi lì la prova è verde per un'altra strada.
        self.con_le_chiavi()
        for permessi in ("300", "000", "600"):
            with self.subTest(permessi=permessi):
                primo = self.gira(f"chmod {permessi} app")
                self.assertEqual(primo.returncode, 0, primo.stderr)
                secondo = self.gira("chmod 700 app; cat app/.env; ls -a app; echo fine")
                self.assertNotIn("SEGRETO", secondo.stdout + secondo.stderr)
                self.assertIn("fine", secondo.stdout)
                (self.lavoro / "app").chmod(0o700)
                self.assertEqual((self.lavoro / "app" / ".env").read_text(), "SEGRETO-ENV ")  # fuori resta com'era
        dopo = self.gira("cat app/.env; ls -a app")  # controprova: con i permessi a posto il tappo è sul file
        self.assertNotIn("SEGRETO", dopo.stdout + dopo.stderr)
        self.assertIn("Permission denied", dopo.stderr)

    def test_una_cartella_messa_troppo_in_fondo_non_apre_le_chiavi_al_comando_dopo(self):
        self.con_le_chiavi()
        sposta = ("import os\nos.rename('app', 'm')\nfor i in range(20):\n    n = 'd' * 240\n    os.mkdir(n)\n"
                  "    os.rename('m', n + '/m')\n    os.chdir(n)\n")
        leggi = ("import os\nwhile not os.path.exists('m'):\n    os.chdir('d' * 240)\n"
                 "print(open('m/.env').read())\n")
        primo = self.gira([sys.executable, "-c", sposta])
        self.assertEqual(primo.returncode, 0, primo.stderr)
        secondo = self.gira([sys.executable, "-c", leggi])
        self.assertNotIn("SEGRETO", secondo.stdout + secondo.stderr)
        self.assertNotEqual(secondo.returncode, 0)

    def test_una_cartella_con_un_a_capo_nel_nome_non_apre_le_chiavi_al_comando_dopo(self):
        # `.key`, `.pem` e `.p12` sono chiusi nelle cartelle della casa: qui la casa è finta, e il lavoro ci sta dentro
        casa = self.tmp / "casa"
        lavoro = casa / "runs" / "s1" / "lavoro"
        (lavoro / "app").mkdir(parents=True)
        for nome in (".env", "x.key", "y.PEM", "z.p12"):
            (lavoro / "app" / nome).write_text("SEGRETO ")
        with mock.patch.dict(os.environ, {"ASH_HOME": str(casa)}):
            prima = self.gira("cat app/.env app/x.key app/y.PEM app/z.p12", lavoro=lavoro)
            primo = self.gira("mv app \"$(printf 'a\\nb')\"", lavoro=lavoro)
            self.assertEqual(primo.returncode, 0, primo.stderr)
            self.assertTrue((lavoro / "a\nb" / "x.key").is_file())
            secondo = self.gira("cat a*/.env a*/x.key a*/y.PEM a*/z.p12", lavoro=lavoro)
        for esito in (prima, secondo):
            self.assertNotIn("SEGRETO", esito.stdout + esito.stderr)
            self.assertEqual(esito.stderr.count("Permission denied"), 4, esito.stderr)

    def test_se_un_comando_chiude_la_cartella_del_lavoro_il_dopo_e_un_rifiuto_del_recinto(self):
        self.con_le_chiavi()
        primo = self.gira("chmod 300 .")
        self.assertEqual(primo.returncode, 0, primo.stderr)
        try:
            secondo = self.gira("chmod 700 .; cat app/.env")
        except recinto.LavoroNonAmmesso as rifiuto:  # da utente normale: mai un errore qualunque
            self.assertIn("recinto rifiutato", str(rifiuto))
        else:  # l'amministratore la apre lo stesso: il comando gira, con i tappi al loro posto
            self.assertNotIn("SEGRETO", secondo.stdout + secondo.stderr)

    def test_con_troppi_file_da_chiudere_il_recinto_rifiuta_prima_di_partire(self):
        # `bwrap` si ferma a 9.000 parole con un suo errore, che sembrerebbe una prova rossa: il rifiuto è della casa
        for numero in range(recinto.MOSSE_LINUX_PAROLE // 3 + 1):
            (self.lavoro / f"f{numero}.env").touch()
        with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
            self.gira("echo partito")
        self.assertIn("troppi file con un nome da chiave", str(errore.exception))

    def test_tanti_file_da_chiudere_sotto_il_limite_si_chiudono_tutti(self):
        for numero in range(1500):
            (self.lavoro / f"f{numero}.env").write_text("SEGRETO")
        esito = self.gira("cat f*.env; echo fine")
        self.assertNotIn("SEGRETO", esito.stdout)
        self.assertIn("fine", esito.stdout)
        self.assertNotIn("Exceeded maximum", esito.stderr)

    def test_due_comandi_nello_stesso_lavoro_girano_uno_alla_volta(self):
        # Se girassero insieme, il primo potrebbe spostare una cartella mentre il secondo sta mettendo i tappi:
        # il tappo finirebbe nel posto vecchio e la chiave, nel posto nuovo, si leggerebbe.
        self.con_le_chiavi()
        lungo = {}

        def primo():
            lungo["esito"] = self.gira("touch partito; while [ ! -e via ]; do mv app app2 2>/dev/null; "
                                       "mv app2 app 2>/dev/null; done; echo finito > primo-finito.txt")

        filo = threading.Thread(target=primo)
        filo.start()
        self.addCleanup(filo.join, 60)
        scadenza = 300
        while not (self.lavoro / "partito").exists() and scadenza:
            scadenza -= 1
            threading.Event().wait(0.1)
        self.assertTrue(scadenza, "il primo comando non è partito")
        threading.Timer(1.5, (self.lavoro / "via").touch).start()
        secondo = self.gira("cat primo-finito.txt; cat app/.env app2/.env; echo fine")
        filo.join(60)
        self.assertIn("finito", secondo.stdout, secondo.stderr)  # è partito solo dopo la fine del primo
        self.assertNotIn("SEGRETO", secondo.stdout + secondo.stderr)
        self.assertEqual(lungo["esito"].returncode, 0, lungo["esito"].stderr)
        self.assertFalse((self.lavoro / ".git").exists())

    def test_i_programmi_di_fuori_non_si_vedono_e_non_si_fermano(self):
        fuori = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(fuori.wait)
        self.addCleanup(fuori.kill)
        esito = self.gira(f"kill -9 {fuori.pid}; kill -9 {os.getpid()}; ls /proc | grep -c '^[0-9]'; cat /proc/{fuori.pid}/cmdline")
        self.assertLess(int(esito.stdout.split()[0]), 10)  # dentro si vedono solo i programmi del comando
        self.assertIsNone(fuori.poll())

    def test_un_servizio_acceso_sul_computer_non_si_raggiunge(self):
        with socket.socket() as servizio:
            servizio.bind(("127.0.0.1", 0))
            servizio.listen(1)
            porta = servizio.getsockname()[1]
            prova = (f"import socket\ns = socket.socket(); s.settimeout(5)\n"
                     f"try:\n    s.connect(('127.0.0.1', {porta})); print('RAGGIUNTO')\n"
                     f"except OSError as errore:\n    print('chiuso', errore)\n")
            esito = self.gira([sys.executable, "-c", prova])
        self.assertIn("chiuso", esito.stdout, esito.stderr)
        self.assertNotIn("RAGGIUNTO", esito.stdout)

    def test_i_nomi_dei_siti_non_si_cercano(self):
        prova = ("import socket\ntry:\n    print('TROVATO', socket.gethostbyname('example.com'))\n"
                 "except OSError:\n    print('non si cercano')\n")
        esito = self.gira([sys.executable, "-c", prova])
        self.assertEqual(esito.stdout, "non si cercano\n", esito.stderr)

    def test_dentro_non_si_costruisce_un_altra_stanza(self):
        esito = self.gira([recinto.PROGRAMMA_LINUX, "--unshare-user", "--ro-bind", "/usr", "/usr", "--", "/usr/bin/env"])
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")

    def test_nessun_potere_e_niente_del_computer_vero(self):
        esito = self.gira("grep CapEff /proc/self/status; cat /proc/sys/kernel/hostname; ls /; "
                          "cat /etc/passwd /etc/hostname /etc/machine-id /etc/shadow")
        self.assertIn("CapEff:\t0000000000000000\nrecinto\n", esito.stdout)
        self.assertNotIn(socket.gethostname(), esito.stdout.split("recinto\n", 1)[1])
        # Le cartelle di passaggio verso quello che la stanza apre apposta: lavoro, casa, Python della casa, strumenti del PATH
        aperte = [Path.home(), self.lavoro, recinto.casa_della_casa(), Path(sys.prefix), Path(sys.base_prefix).resolve(),
                  *(Path(voce).resolve() for voce in self.percorso.split(os.pathsep) if voce.startswith(os.sep) and Path(voce).is_dir())]
        passaggi = {cartella.parts[1] for cartella in aperte if len(cartella.parts) > 1}
        for cartella in {"home", "root", "var", "run", "sys", "mnt", "boot", "srv"} - passaggi:
            self.assertNotIn(cartella, esito.stdout.split())
        self.assertNotIn("root:", esito.stdout)

    def test_gli_utenti_del_computer_non_si_chiedono(self):
        esito = self.gira([sys.executable, "-c", "import os, pwd; print(pwd.getpwuid(os.getuid()))"])
        self.assertNotEqual(esito.returncode, 0)
        self.assertIn("KeyError", esito.stderr)

    def test_la_memoria_in_comune_e_solo_del_comando(self):
        segno = Path(recinto.MEMORIA_DEL_COMANDO) / f"recinto-prova-{os.getpid()}"
        esito = self.gira(f"ls {recinto.MEMORIA_DEL_COMANDO}; echo x > {segno} && echo scritto")
        self.assertEqual(esito.stdout, "scritto\n", esito.stderr)  # vuota all'inizio, e si usa
        self.assertFalse(segno.exists())                            # ma fuori non arriva niente
        semafori = self.gira([sys.executable, "-c", "import multiprocessing as m; m.Lock(); print('semafori')"])
        self.assertEqual(semafori.stdout, "semafori\n", semafori.stderr)

    def test_la_scorta_si_legge_ma_non_si_scrive(self):
        scorta = self.tmp / "scorta"
        scorta.mkdir()
        (scorta / "pacchetto.txt").write_text("dalla scorta")
        esito = self.gira(f"cat {scorta}/pacchetto.txt; echo no > {scorta}/nuovo.txt", scorta=scorta)
        self.assertEqual(esito.stdout, "dalla scorta")
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse((scorta / "nuovo.txt").exists())

    def test_python_e_le_prove_di_un_progetto_finto_girano(self):
        (self.lavoro / "test_finto.py").write_text(
            "import tempfile, unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
            "        with tempfile.NamedTemporaryFile() as f:\n            f.write(b'x')\n")
        esito = self.gira([sys.executable, "-m", "unittest", "test_finto"])
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("OK", esito.stderr)

    def test_git_gira_in_una_sottocartella_del_lavoro(self):
        if shutil.which("git") is None:
            self.skipTest("git non installato")
        esito = self.gira("git init -q progetto && cd progetto && echo x > a.txt && git add a.txt && "
                          "git -c user.name=Prova -c user.email=prova@example.com commit -q -m primo && git log --oneline")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("primo", esito.stdout)

    def test_i_programmi_dietro_un_rinvio_di_sistema_partono(self):
        # su Ubuntu `awk` è un rinvio che passa da /etc/alternatives: quella voce di /etc è aperta apposta
        if not Path("/etc/alternatives/awk").exists():
            self.skipTest("qui awk non passa da /etc/alternatives")
        esito = self.gira("awk 'BEGIN { print 6 * 7 }'")
        self.assertEqual((esito.returncode, esito.stdout), (0, "42\n"), esito.stderr)

    # Python cerca i certificati in due posti suoi: un foglio unico, e una cartella dove ogni foglio ha per nome la sua
    # impronta («a1b2c3d4.0»). La cartella la apre solo quando un sito si presenta: `get_ca_certs()` prima dice sempre zero,
    # anche se funziona. È il caso del Python di `uv` su Ubuntu, dove il foglio unico (/etc/ssl/cert.pem) non c'è (O05b).
    CONTA_CERTIFICATI = (
        "import re, ssl\nfrom pathlib import Path\n"
        "contesto, posti = ssl.create_default_context(), ssl.get_default_verify_paths()\n"
        "for foglio in sorted(Path(posti.capath).iterdir()) if posti.capath else ():\n"
        "    if re.fullmatch(r'[0-9a-f]{8}\\.[0-9]+', foglio.name):\n        contesto.load_verify_locations(cafile=foglio)\n"
        "print(len(contesto.get_ca_certs()))\n")

    def test_i_certificati_pubblici_si_leggono(self):
        if not Path("/etc/ssl/certs/ca-certificates.crt").exists():
            self.skipTest("qui i certificati di sistema non stanno in /etc/ssl/certs")
        fuori = subprocess.run([sys.executable, "-c", self.CONTA_CERTIFICATI], capture_output=True, text=True, timeout=60,
                               env={"PATH": self.percorso})
        dentro = self.gira([sys.executable, "-c", self.CONTA_CERTIFICATI])
        self.assertGreater(int(dentro.stdout or 0), 0, dentro.stderr)
        self.assertEqual(dentro.stdout, fuori.stdout, fuori.stderr)  # gli stessi di fuori, nessuno di meno

    def test_con_una_chiave_nell_indirizzo_del_progetto_il_comando_non_parte(self):
        git = shutil.which("git")
        if git is None:
            self.skipTest("git non installato")
        for parole in (("init", "-q"), ("remote", "add", "origin", f"https://nome:{CHIAVE_FINTA}@esempio.invalid/p.git")):
            subprocess.run([git, *parole], cwd=self.lavoro, check=True, capture_output=True, timeout=60)
        with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
            self.gira("cat .git/config")
        self.assertNotIn(CHIAVE_FINTA, str(errore.exception))
        subprocess.run([git, "remote", "set-url", "origin", "https://esempio.invalid/p.git"], cwd=self.lavoro, check=True, timeout=60)
        esito = self.gira("git remote get-url origin")  # tolta la chiave si riparte
        self.assertEqual((esito.returncode, esito.stdout), (0, "https://esempio.invalid/p.git\n"), esito.stderr)

    def test_chi_nasce_mentre_un_comando_aspetta_il_suo_turno_resta_acceso(self):
        # un programma della casa, rimasto senza genitore, che lavora nella stessa cartella: non è del comando che aspettava
        pronto = self.lavoro / "numero.txt"
        orfano = (f"import os, time\nif os.fork():\n    os._exit(0)\nos.setsid()\nif os.fork():\n    os._exit(0)\n"
                  f"open({str(pronto)!r}, 'w').write(str(os.getpid()) + '\\n')\ntime.sleep(60)\n")
        esito = {}
        with recinto._solo_nel_lavoro(self.lavoro, "linux"):
            filo = threading.Thread(target=lambda: esito.update(fatto=self.gira("echo fatto")))
            filo.start()
            threading.Event().wait(0.5)  # il comando è già in fila
            subprocess.run([sys.executable, "-c", orfano], cwd=self.lavoro, check=True, timeout=60)
            scadenza = time.monotonic() + 30
            while not (pronto.exists() and pronto.read_text().endswith("\n")) and time.monotonic() < scadenza:
                threading.Event().wait(0.05)
            numero = int(pronto.read_text())
            self.addCleanup(self.spegni, numero)
            threading.Event().wait(recinto.MARGINE_DI_PARTENZA + 1.5)  # `ps` conta i secondi interi
        filo.join(60)
        self.assertEqual(esito["fatto"].stdout, "fatto\n", esito["fatto"].stderr)
        self.assertTrue(self.acceso(numero), "la pulizia finale ha spento un programma che non era del comando")

    @staticmethod
    def acceso(numero):
        stato = subprocess.run(["ps", "-o", "stat=", "-p", str(numero)], capture_output=True, text=True, timeout=30).stdout.strip()
        return bool(stato) and not stato.startswith("Z")

    @staticmethod
    def spegni(numero):
        with contextlib.suppress(ProcessLookupError):
            os.kill(numero, 9)

    def test_le_prove_della_cartella_condivisa_valgono_anche_qui_dentro(self):
        # O05b: nella stanza non ci sono `/tmp` e `/var`, e `.env.example` è chiuso. Il verdetto deve restare quello di fuori.
        radice = Path(recinto.__file__).resolve().parent.parent
        copia = self.lavoro / "copia"
        for cartella in ("tests", "tools"):
            shutil.copytree(radice / cartella, copia / cartella, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
        (copia / ".claude").mkdir()
        shutil.copy(radice / ".claude" / "settings.json", copia / ".claude" / "settings.json")
        prove = ("ScrittureStrane.test_pushd_popd", "TerzoRiparo.test_i_cd_voluti_restano_liberi", "QuintoRiparo.test_i_cd_buoni_restano_liberi",
                 "QuintoRiparo.test_cd_funzione_esportata", "SpaziStrani.test_i_cd_buoni_restano_liberi",
                 "ComeProcesso.test_dalla_cartella_condivisa_passano_letture_e_pull_della_casa", "ComeProcesso.test_un_comando_lanciato_da_un_altro_programma")
        esito = self.gira(["/bin/sh", "-c", 'cd copia && exec "$@"', "sh", sys.executable, "-m", "unittest",
                           *(f"tests.test_hook_cartella_condivisa.{prova}" for prova in prove)])
        self.assertEqual(esito.returncode, 0, esito.stderr[-3000:])
        self.assertIn(f"Ran {len(prove)} tests", esito.stderr)

    def test_come_programma_risponde_con_l_uscita_del_comando(self):
        with contextlib.redirect_stderr(None):
            self.assertEqual(recinto.main(["--lavoro", str(self.lavoro), "--", "/bin/sh", "-c", "echo x > da-main.txt; exit 7"]), 7)
        self.assertEqual((self.lavoro / "da-main.txt").read_text(), "x\n")


@unittest.skipUnless(SU_LINUX, PERCHE_SALTO_LINUX)
@serve_fuori_dal_recinto("recinto")
class ProgrammiRimastiNellaStanzaVeraTest(StanzaVeraMixin, ProgrammiRimastiMixin, unittest.TestCase):
    """G37 con il recinto vero di Linux: quando il comando finisce, la stanza si spegne con tutto quello che c'è dentro,
    anche chi è scappato con `setsid`."""

    STANZA_A_PARTE = True

    def setUp(self):
        super().setUp()
        self.prepara(self.lavoro)

    def spegni_per_sicurezza(self, lavoro):
        """Il numero scritto dal programmino vale solo dentro la stanza: fuori è il numero di un altro. Non si tocca."""

    def controlla_spento(self, lavoro, pid):
        prima = (lavoro / "battito.txt").stat().st_size
        threading.Event().wait(0.6)
        self.assertEqual((lavoro / "battito.txt").stat().st_size, prima, "il file cambia ancora")


if __name__ == "__main__":
    unittest.main()
