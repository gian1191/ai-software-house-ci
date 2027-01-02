"""O38: l'installazione del portiere sul Mac. Il Mac è una cartella provvisoria; nessun comando vero, nessun file dalla rete."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import plistlib
import runpy
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.fagotto_finto import CASA_MAC, fagotto
from tools import ferma_tutto, giri_da_oracle, portiere_progetto
from tools import portiere_installa as pi

RADICE = Path(__file__).resolve().parent.parent
MAIN = "d" * 40
ORA = 1_798_800_000.0  # il primo gennaio 2027: un istante fisso, non l'orologio vero
UTENTI, GRUPPI = {"root": 0, "mario": 501, "altro": 360}, {"wheel": 0, "suo": 361}


def pacco(file: dict[str, str], collegamento: str = "", modo: str = "w") -> bytes:
    dentro = io.BytesIO()
    with tarfile.open(fileobj=dentro, mode=modo) as tar:
        for nome, testo in file.items():
            voce = tarfile.TarInfo(nome)
            voce.size, voce.mode = len(testo), 0o775
            tar.addfile(voce, io.BytesIO(testo.encode()))
        if collegamento:
            voce = tarfile.TarInfo(collegamento)
            voce.type, voce.linkname = tarfile.SYMTYPE, "/etc"
            tar.addfile(voce)
    return dentro.getvalue()


def compresso() -> bytes:
    dentro = io.BytesIO()
    with zipfile.ZipFile(dentro, "w") as archivio:
        archivio.writestr("gh_x/LICENSE", "x")
        archivio.writestr("gh_x/bin/gh", "programma")
    return dentro.getvalue()


class MacFinto:
    """I comandi del Mac: ricorda chi c'è e che cosa è acceso, e segna tutto ciò che gli chiedono."""

    def __init__(self):
        self.utenti, self.gruppi = dict(UTENTI), dict(GRUPPI)
        self.accesi: set[str] = set()
        self.lenti = 0  # quante volte un servizio spento risponde ancora
        self.main, self.indirizzo, self.guasto = MAIN, f"https://github.com/{pi.PROGETTO}.git", ""
        self.chiesti: list[list[str]] = []
        self.file = {"python": pacco({"python/bin/python3": "python"}, modo="w:gz"), "gh": compresso()}
        self.codice = pacco({"tools/x.py": "uno = 1\n", "requirements-ci.txt": (RADICE / "requirements-ci.txt").read_text(encoding="utf-8")},
                            collegamento="tools/trucco")

    def __call__(self, comando, **scelte):
        self.chiesti.append(comando)
        if comando[0] == "/usr/bin/tar":  # questo è vero: apre in una cartella provvisoria
            return subprocess.run(comando, **scelte)
        testo = " ".join(comando)
        if self.guasto and self.guasto in testo:
            return subprocess.CompletedProcess(comando, 1, b"", "così non va".encode())
        codice, detto = 0, b""
        if comando[0] == "/usr/bin/curl":
            detto = next(dati for nome, dati in self.file.items() if comando[-1] == pi.SCARICHI[nome][0])
        elif "-list" in comando:
            elenco = self.utenti if "/Users" in comando else self.gruppi
            detto = "\n".join([*(f"{nome}   {numero}" for nome, numero in elenco.items()), "rotta"]).encode()
        elif comando[-2:-1] in (["UniqueID"], ["PrimaryGroupID"]) and "-create" in comando:
            dove, nome = comando[3].strip("/").split("/")
            if (dove, comando[-2]) in (("Users", "UniqueID"), ("Groups", "PrimaryGroupID")):
                (self.utenti if dove == "Users" else self.gruppi)[nome] = int(comando[-1])
        elif "get-url" in comando:
            detto = self.indirizzo.encode()
        elif "rev-parse" in comando:
            detto = (MAIN if comando[-1] == "HEAD" else self.main).encode()
        elif "archive" in comando:
            detto = self.codice
        elif comando[0] == "/usr/bin/id":
            detto = b"mario"
        elif comando[-1] == "elenchi":
            detto = fagotto().encode()
        elif comando[:2] == ["/bin/launchctl", "bootstrap"]:
            self.accesi.add("system/" + Path(comando[-1]).stem)
        elif comando[:2] == ["/bin/launchctl", "bootout"]:
            self.accesi.discard(comando[-1])
        elif comando[:2] == ["/bin/launchctl", "print"]:
            codice = 0 if comando[-1] in self.accesi else 1
            if codice and self.lenti and comando[-1].startswith("system/") and any("bootout" in uno for uno in self.chiesti):
                self.lenti, codice = self.lenti - 1, 0
        elif "corri" in comando:
            detto = ("detto: " + " ".join(comando[comando.index("corri") + 1:])).encode()
        return subprocess.CompletedProcess(comando, codice, detto, b"")


class Scena(unittest.TestCase):
    def setUp(self):
        dove = tempfile.TemporaryDirectory()
        self.addCleanup(dove.cleanup)
        self.radice = Path(dove.name).resolve() / "mac"
        for nome in (pi.APPLE, "opt", "var/lib", "var/log", pi.SERVIZI, "etc/newsyslog.d"):
            (self.radice / nome).mkdir(parents=True)
        for cartella in (self.radice, *(posto for posto in self.radice.rglob("*") if posto.is_dir())):
            cartella.chmod(0o755)
        self.casa = self.radice.parent / "mario"
        (self.casa / ".local/bin").mkdir(parents=True)
        (self.casa / "Downloads").mkdir()
        (self.casa / ".local/bin/claude").write_text("claude", encoding="utf-8")
        self.finto, self.di_chi, self.pause = MacFinto(), {}, []
        impronte = {nome: (indirizzo, hashlib.sha256(self.finto.file[nome]).hexdigest()) for nome, (indirizzo, _) in pi.SCARICHI.items()}
        # nel recinto del Mac un file .pem non si legge, nemmeno se è finto
        for nome, valore in (("SCARICHI", impronte), ("CHIAVE", "portiere.finta"), ("SCARICATA", "*.finta")):
            pezzo = mock.patch.object(pi, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)
        self.mac = pi.Mac(self.radice, self.finto, os.getuid(), self.chown, self.pause.append)

    def chown(self, posto, utente, gruppo, follow_symlinks=True):
        if isinstance(posto, int):
            posto = os.stat(posto).st_ino
        elif posto.is_symlink():
            self.assertFalse(follow_symlinks)
        else:
            posto = posto.stat().st_ino
        self.di_chi[posto] = (utente, gruppo)

    def azione(self, *parole, chi="501"):
        return pi._azione(list(parole), self.mac, chi, lambda _chi: self.casa)

    def scheda(self, nome):
        posto = self.radice / nome
        return *self.di_chi[posto.stat().st_ino], oct(posto.stat().st_mode & 0o777)

    def rifiuta(self, perche, *parole):
        with self.assertRaisesRegex(pi.Fermo, perche):
            self.azione(*(parole or ("installa",)))


class Installa(Scena):
    def test_tutto_al_suo_posto_e_portiere_spento(self):
        detto = self.azione("installa")
        self.assertIn("dalla versione dddddddd di main", detto)
        self.assertIn("Chiavi: chiave di GitHub no, Telegram no, gettone di Claude no.", detto)
        self.assertEqual(detto.count("al suo posto"), 3)
        self.assertEqual({nome: self.finto.utenti.get(nome) for nome in (pi.PORTIERE, pi.CONTROLLORE)}, {pi.PORTIERE: 362, pi.CONTROLLORE: 363})
        self.assertEqual(self.finto.gruppi[pi.POSTA], 364)
        self.assertFalse((self.mac.dati / "acceso").exists())
        self.assertFalse(any("accendi" in comando for comando in self.finto.chiesti))

    def test_chi_entra_dove(self):
        self.azione("installa")
        d = pi.DATI
        for nome, attesa in {d: (362, 362, "0o711"), f"{d}/chiavi": (362, 362, "0o700"), f"{d}/si": (362, 362, "0o700"),
                             f"{d}/elenchi": (362, 362, "0o700"), f"{d}/posta": (362, 364, "0o750"), f"{d}/posta/biglietti": (362, 364, "0o750"),
                             f"{d}/posta/risposte": (363, 364, "0o750"), pi.DATI_CONTROLLORE: (363, 363, "0o700"),
                             f"{d}/interruttore": (501, 364, "0o750"), f"{pi.REGISTRI}/interruttore.log": (501, 0, "0o644"),
                             f"{d}/dal-mac.json": (362, 362, "0o600"), f"{d}/elenchi/parole-private.txt": (362, 362, "0o600"),
                             f"{pi.REGISTRI}/controllore.log": (363, 0, "0o644")}.items():
            self.assertEqual(self.scheda(nome), attesa, nome)
        self.assertEqual((self.mac.dati / "casa-vera.txt").read_text(encoding="utf-8"), CASA_MAC + "\n")

    def test_programmi_solo_dell_amministratore(self):
        self.azione("installa")
        io_stesso = os.getuid()
        for posto in (self.mac.programmi, *self.mac.programmi.rglob("*")):
            if not posto.is_symlink():
                self.assertEqual(self.di_chi[posto.stat().st_ino], (io_stesso, 0), posto)
                self.assertFalse(posto.stat().st_mode & 0o022, posto)
        self.assertTrue(os.access(self.mac.programmi / "bin/gh", os.X_OK))
        self.assertTrue((self.mac.programmi / "codice/tools/x.py").is_file())
        pip = next(comando for comando in self.finto.chiesti if "pip" in comando)
        self.assertIn("--require-hashes", pip)
        self.assertTrue(any("codesign" in comando[0] and pi.FIRMA_CLAUDE in comando for comando in self.finto.chiesti))

    def test_rilanciarlo_aggiorna_e_non_tocca_chiavi_e_si(self):
        self.azione("installa")
        for nome in ("acceso", "registro.json", "chiavi/portiere.finta", "si/" + MAIN):
            (self.mac.dati / nome).write_text("mio", encoding="utf-8")
        for nome in ("portiere.nuovo", "portiere.vecchio"):  # resti di un'installazione fermata a metà
            (self.radice / "opt" / nome).mkdir()
        self.finto.lenti = 2
        self.azione("installa")
        self.assertEqual(self.pause, [1, 1])
        self.assertEqual(self.finto.utenti[pi.PORTIERE], 362)
        self.assertEqual(len(self.finto.accesi), 3)
        for nome in ("acceso", "registro.json", "chiavi/portiere.finta", "si/" + MAIN):
            self.assertEqual((self.mac.dati / nome).read_text(encoding="utf-8"), "mio")
        self.assertEqual([posto.name for posto in (self.radice / "opt").iterdir()], ["portiere"])

    def test_un_servizio_che_non_si_ferma(self):
        self.azione("installa")
        self.finto.lenti = 1000
        self.rifiuta("non si ferma")

    def test_se_qualcosa_va_storto_resta_quello_di_prima(self):
        self.azione("installa")
        for guasto in ("codesign", "pip install", "elenchi"):
            with self.subTest(guasto):
                self.finto.guasto = guasto
                self.rifiuta("così non va")
                self.assertEqual(len(self.finto.accesi), 3)
                self.assertTrue((self.mac.programmi / "versione.txt").is_file())

    def test_file_scaricato_diverso(self):
        self.finto.file["python"] += b"x"
        self.rifiuta("«python» non è quello giusto")
        self.assertFalse(self.mac.programmi.exists())

    def test_solo_da_main_del_progetto(self):
        self.finto.main = "e" * 40
        self.rifiuta("solo da una copia nuova di main")
        self.finto.indirizzo = "https://github.com/altro/ai-software-house"
        self.rifiuta("non è una copia del progetto")

    def test_cartelle_che_altri_possono_cambiare(self):
        (self.radice / "opt").chmod(0o775)
        self.rifiuta("non sarebbe al sicuro")
        (self.radice / "opt").chmod(0o755)
        self.mac.padrone += 1
        self.rifiuta("non sarebbe al sicuro")

    def test_cartella_dei_dati_che_porta_altrove(self):
        (self.radice / pi.DATI).symlink_to(self.casa)
        self.rifiuta("è un collegamento")

    def test_senza_claude(self):
        (self.casa / ".local/bin/claude").unlink()
        self.rifiuta("non trovo Claude")

    def test_utenti_che_ci_sono_gia(self):
        self.finto.utenti[pi.PORTIERE] = 399  # fermato prima di fare il gruppo
        self.azione("installa")
        self.assertEqual(self.finto.gruppi[pi.PORTIERE], 399)
        self.finto.gruppi[pi.PORTIERE] = 20
        self.rifiuta("non è quello del portiere")

    def test_numeri_finiti(self):
        self.finto.utenti |= {f"u{numero}": numero for numero in pi.NUMERI}
        self.rifiuta("non ci sono numeri liberi")

    def test_un_comando_che_non_c_e(self):
        self.mac.esegui = mock.Mock(side_effect=FileNotFoundError)
        self.rifiuta("non riesco a lanciare «id»")


class Servizi(Scena):
    def test_fogli_dei_servizi(self):
        for servizio, utente in (("giro", pi.PORTIERE), ("controllore", pi.CONTROLLORE)):
            foglio = plistlib.loads(pi.foglio_servizio(servizio, "mario", self.casa))
            self.assertEqual((foglio["UserName"], foglio["Umask"], foglio["RunAtLoad"]), (utente, 0o027, True))
            self.assertEqual(foglio["ProgramArguments"][-2:], ["corri", servizio])
            self.assertTrue(foglio["EnvironmentVariables"]["PATH"].startswith("/opt/portiere/bin:/Library/Developer/"))
            self.assertNotIn("homebrew", str(foglio))

    def test_il_servizio_dell_interruttore_e_di_titolare(self):
        self.azione("installa")
        foglio = plistlib.loads((self.radice / pi.SERVIZI / "com.ai-software-house.portiere-interruttore.plist").read_bytes())
        runs = str(self.casa / "Ai-Software-House/runs")
        self.assertEqual((foglio["UserName"], foglio["ProgramArguments"][-2:], foglio["WatchPaths"]),
                         ("mario", ["interruttore", runs], [runs + "/ferma-tutto.txt"]))
        self.assertIn("interruttore.log mario:wheel", (self.radice / pi.ROTAZIONE).read_text(encoding="utf-8"))

    def test_con_ferma_tutto_premuto_i_due_utenti_non_lavorano(self):
        self.azione("installa")
        (self.mac.dati / "acceso").touch()
        self.addCleanup(os.umask, os.umask(0o022))
        runs = self.casa / "Ai-Software-House/runs"

        def copia():
            pi.corri(["interruttore", str(runs)], self.radice)
            os.utime(self.mac.dati / portiere_progetto.INTERRUTTORE / ferma_tutto.FILE, (ORA, ORA))  # un'ora fissa: la prova non guarda l'orologio

        def detto():
            fuori = io.StringIO()
            with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(fuori), mock.patch.object(portiere_progetto.resource, "setrlimit"), \
                    mock.patch.object(portiere_progetto, "_vero", lambda cartella: portiere_progetto.Portiere(cartella, ORA)), \
                    mock.patch.object(portiere_progetto.time, "time", return_value=ORA), \
                    mock.patch.object(portiere_progetto, "_sviluppo", side_effect=portiere_progetto.Aspetta("ha cominciato")):
                for servizio in ("giro", "controllore"):
                    pi.corri([servizio], self.radice)
            return fuori.getvalue()
        self.assertEqual(detto().count("manca o è vecchia"), 2)
        copia()  # la casa non c'è: nel dubbio è ferma
        self.assertEqual(detto().count("casa ferma"), 2)
        runs.mkdir(parents=True)
        for testo in ("spento 2026-12-31 02:10:00\n", "boh"):
            (runs / ferma_tutto.FILE).write_text(testo, encoding="utf-8")
            copia()
            self.assertEqual(detto().count("casa ferma"), 2, testo)
        (runs / ferma_tutto.FILE).unlink()
        copia()
        self.assertIn("ha cominciato", detto())
        self.assertIn("Risposte nuove", detto())

    def test_corri_legge_solo_il_segreto_del_suo_utente(self):
        self.azione("installa")
        (self.mac.dati / "chiavi/telegram.json").write_text('{"TELEGRAM_CHAT_ID": "7"}', encoding="utf-8")
        (self.radice / pi.DATI_CONTROLLORE / "claude.json").write_text('{"CLAUDE_CODE_OAUTH_TOKEN": "finto"}', encoding="utf-8")
        self.addCleanup(os.umask, os.umask(0o022))
        (self.casa / "runs").mkdir()
        pi.corri(["interruttore", str(self.casa / "runs")], self.radice)
        for servizio, atteso in (("controllore", {"CLAUDE_CODE_OAUTH_TOKEN"}), ("giro", {"TELEGRAM_CHAT_ID"})):
            with mock.patch.dict(os.environ, clear=True), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pi.corri([servizio], self.radice), 0)
                self.assertEqual(os.environ.keys() & {"CLAUDE_CODE_OAUTH_TOKEN", "TELEGRAM_CHAT_ID"}, atteso)
        self.assertEqual(os.umask(0o022), 0o027)

    def test_corri_senza_segreti(self):
        self.azione("installa")
        self.addCleanup(os.umask, os.umask(0o022))
        detto = io.StringIO()
        with contextlib.redirect_stdout(detto):
            pi.corri(["giro"], self.radice)
        self.assertIn("Il portiere è spento", detto.getvalue())


class Comandi(Scena):
    def test_i_comandi_passano_all_utente_del_portiere(self):
        for parole in (["spegni"], ["giro"], ["si", MAIN], ["accendi"]):
            self.assertEqual(self.azione(*parole), "detto: " + " ".join(parole))
            self.assertEqual(self.finto.chiesti[-1][:3], ["/usr/bin/sudo", "-u", pi.PORTIERE])

    def test_mai_insieme_alle_unioni_da_sole(self):
        self.finto.accesi.add(f"gui/501/{pi.UNISCI}")
        self.rifiuta("prima si spengono quelle", "accendi")
        self.assertFalse(any("accendi" in comando for comando in self.finto.chiesti))

    def test_stato_dice_che_cosa_manca(self):
        self.assertEqual(self.azione("stato").count("MANCA"), 3)

    def test_togli_lascia_chiavi_e_ricordi(self):
        self.azione("installa")
        for _ in range(2):  # anche se è già tolto
            self.assertIn("Portiere tolto", self.azione("togli"))
        self.assertEqual(self.finto.accesi, set())
        self.assertEqual(list((self.radice / pi.SERVIZI).iterdir()), [])
        self.assertFalse(self.mac.programmi.exists())
        self.assertTrue((self.mac.dati / "dal-mac.json").is_file())

    def test_comando_sconosciuto_o_senza_sudo(self):
        self.rifiuta("comandi: installa", "boh")
        for chi in ("", "0"):
            with self.assertRaisesRegex(pi.Fermo, "con sudo, dal tuo utente"):
                self.azione("stato", chi=chi)

    def metti(self, risposte, segreti):
        prossima, segreto = iter(risposte), iter(segreti)
        return pi.chiavi(self.mac, self.casa / "Downloads", lambda _d: next(prossima), lambda _d: next(segreto))

    def test_chiavi(self):
        with self.assertRaisesRegex(pi.Fermo, "non è installato"):
            self.metti([""], ["", ""])
        self.azione("installa")
        with self.assertRaisesRegex(pi.Fermo, "fra i file scaricati"):
            self.metti(["12"], [])
        (self.casa / "Downloads/x.finta").write_text("chiave finta", encoding="utf-8")
        detto = self.metti(["12", "7"], ["gettone finto", "bot finto"])
        self.assertIn("ora butta x.finta", detto)
        for nome, chi in ((f"{pi.DATI}/chiavi/portiere.finta", 362), (f"{pi.DATI}/chiavi/portiere.txt", 362), (f"{pi.DATI}/chiavi/telegram.json", 362),
                          (f"{pi.DATI_CONTROLLORE}/claude.json", 363)):
            self.assertEqual(self.scheda(nome), (chi, chi, "0o600"), nome)
        self.assertEqual(json.loads((self.mac.dati / "chiavi/telegram.json").read_text(encoding="utf-8")),
                         {"TELEGRAM_BOT_TOKEN": "bot finto", "TELEGRAM_CHAT_ID": "7"})
        self.assertIn("Messe: nessuna", self.metti([""], ["", ""]))
        self.assertIn("Telegram sì, gettone di Claude sì", self.azione("stato"))

    def test_le_chiavi_non_passano_da_un_collegamento(self):
        """Chi ha rubato l'utente del portiere scambia una sua cartella: l'amministratore non deve scrivere altrove."""
        self.azione("installa")
        (self.casa / "Downloads/x.finta").write_text("chiave finta", encoding="utf-8")
        altrove = self.radice / "altrove"
        (altrove / "chiavi").mkdir(parents=True)
        for scambiata, meta in ((self.mac.dati / "chiavi", altrove / "chiavi"), (self.mac.dati, altrove)):
            vera = scambiata.rename(scambiata.with_name("vera"))
            scambiata.symlink_to(meta)
            with self.subTest(scambiata.name), self.assertRaisesRegex(pi.Fermo, "non è una cartella vera"):
                self.metti(["12"], [])
            self.assertEqual(list((altrove / "chiavi").iterdir()), [])
            scambiata.unlink()
            vera.rename(scambiata)

    def test_un_foglio_messo_li_apposta_non_porta_altrove(self):
        self.azione("installa")
        (self.casa / "Downloads/x.finta").write_text("chiave finta", encoding="utf-8")
        bersaglio = self.radice / "bersaglio"
        bersaglio.write_text("mio", encoding="utf-8")
        for nome in (".portiere.txt.nuovo", "portiere.txt"):
            (self.mac.dati / "chiavi" / nome).symlink_to(bersaglio)
        self.metti(["12"], ["", ""])
        self.assertEqual(bersaglio.read_text(encoding="utf-8"), "mio")
        self.assertEqual((self.mac.dati / "chiavi/portiere.txt").read_text(encoding="utf-8"), "12\n")

    def test_chiavi_dalla_riga(self):
        self.azione("installa")
        with mock.patch.object(pi, "chiavi", return_value="fatto") as messe:
            self.assertEqual(self.azione("chiavi"), "fatto")
        messe.assert_called_once_with(self.mac, self.casa / "Downloads")


class Riga(Scena):
    def lancia(self, *parole, **scelte):
        fuori, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(errori):
            return pi.main(list(parole), **scelte), fuori.getvalue() + errori.getvalue()

    def test_solo_sul_mac_e_con_sudo(self):
        self.assertEqual(self.lancia("stato", sistema="linux"), (1, "NON FATTO: il portiere si installa solo sul Mac\n"))
        with mock.patch.object(os, "geteuid", return_value=501):
            self.assertEqual(self.lancia("stato", sistema="darwin"), (1, "NON FATTO: serve sudo\n"))

    def test_un_comando(self):
        with mock.patch.dict(os.environ, {"SUDO_UID": str(os.getuid() or 501)}), mock.patch.object(pi, "_casa_di", return_value=self.casa):
            codice, detto = self.lancia("stato", sistema="darwin", mac=self.mac)
        self.assertEqual(codice, 0)
        self.assertIn("MANCA", detto)

    def test_casa_di(self):
        with mock.patch("pwd.getpwuid", return_value=mock.Mock(pw_dir="/Users/u")) as elenco:  # nel recinto l'utente 0 può non esserci
            self.assertEqual(pi._casa_di("501"), Path("/Users/u"))
        elenco.assert_called_once_with(501)

    def test_elenchi_e_corri(self):
        with mock.patch.object(giri_da_oracle, "fagotto_del_mac", return_value={"casa": CASA_MAC}):
            self.assertEqual(self.lancia("elenchi"), (0, json.dumps({"casa": CASA_MAC}) + "\n"))
        with mock.patch.object(pi, "corri", return_value=5) as corso:
            self.assertEqual(self.lancia("corri", "giro")[0], 5)
        corso.assert_called_once_with(["giro"])

    def test_dal_terminale(self):
        with mock.patch.object(sys, "argv", ["x", "stato"]), mock.patch.object(sys, "platform", "linux"), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_path(str(RADICE / "tools/portiere_installa.py"), run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)


class Librerie(unittest.TestCase):
    def test_ogni_libreria_ha_la_sua_impronta(self):
        foglio = pi.librerie((RADICE / "requirements-ci.txt").read_text(encoding="utf-8"))
        self.assertEqual(foglio.count("=="), len(pi.LIBRERIE))
        self.assertNotIn("#", foglio)
        with self.assertRaisesRegex(pi.Fermo, "manca l'impronta di certifi"):
            pi.librerie("cffi==1 \\\n    --hash=sha256:00\n")


if __name__ == "__main__":
    unittest.main()
