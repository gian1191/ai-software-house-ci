"""O06: «questo computer è pronto?». Sistema, comandi, ambiente e cartelle sono finti."""
import contextlib
import io
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import programmi_voluti, render_check, pronto_per, servizi_elenco, sistema

SEGRETO = "valore-segretissimo-12345"
AMBIENTE = {nome: SEGRETO for nome in pronto_per.CHIAVI}
TELEGRAM = {nome: SEGRETO for nome in pronto_per.CHIAVI_LINUX}
IPHONE = "Avviso: L'iPhone finto non esiste su questo computer: le prove sul telefono si fanno nel browser"


def tutto(_comando: str) -> bool:
    return True


def senza(*mancano: str):
    return lambda comando: comando not in mancano


class Mancanti(unittest.TestCase):
    def test_nomi_delle_chiavi(self):
        self.assertEqual(pronto_per.CHIAVI, ("FREELLMAPI_BASE_URL", "FREELLMAPI_API_KEY", "DATABASE_URL",
                                             "SONAR_HOST_URL", "SONAR_ORGANIZATION", "SONAR_TOKEN"))
        self.assertEqual(pronto_per.CHIAVI_LINUX, ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))

    def test_nomi_dei_file(self):
        # il file del progetto, e quello che i servizi di Linux leggono davvero (scritto in tools/servizi_elenco)
        self.assertEqual(pronto_per.FILE_CHIAVI, ".env")
        self.assertEqual(pronto_per.AMBIENTE_LINUX, Path(".config/ai-software-house/ambiente.env"))
        self.assertEqual(servizi_elenco.AMBIENTE_LINUX, f"-%h/{pronto_per.AMBIENTE_LINUX.as_posix()}")

    def test_tutto_presente_sul_mac(self):
        self.assertEqual(pronto_per.mancanti("mac", tutto, AMBIENTE), [])

    def test_tutto_presente_su_linux_resta_solo_l_avviso(self):
        self.assertEqual(pronto_per.mancanti("linux", tutto, AMBIENTE | TELEGRAM), [IPHONE])

    def test_programmi_di_linux(self):
        for comando, parola in (("git", "git"), ("gh", "GitHub"), ("node", "Node"), ("tailscale", "Tailscale"),
                                ("bwrap", "recinto"), ("systemctl", "servizi")):
            with self.subTest(comando=comando):
                righe = pronto_per.mancanti("linux", senza(comando), AMBIENTE | TELEGRAM)
                self.assertEqual(len(righe), 2)
                self.assertIn(parola, righe[0])

    def test_programmi_del_mac(self):
        for comando, parola in (("sandbox-exec", "recinto"), ("launchctl", "servizi"), ("gh", "brew install gh")):  # solo-mac: ok (nomi finti)
            with self.subTest(comando=comando):
                righe = pronto_per.mancanti("mac", senza(comando), AMBIENTE)
                self.assertEqual(len(righe), 1)
                self.assertIn(parola, righe[0])
        # sul Mac il comando di Tailscale può mancare anche con l'app accesa: è un avviso, non una mancanza
        righe = pronto_per.mancanti("mac", senza("tailscale"), AMBIENTE)
        self.assertEqual(len(righe), 1)
        self.assertTrue(righe[0].startswith("Avviso:"))
        uscita = io.StringIO()
        with tempfile.TemporaryDirectory() as vuota:
            (Path(vuota) / ".venv" / "bin").mkdir(parents=True)
            (Path(vuota) / ".venv" / "bin" / "python").touch()
            self.assertEqual(pronto_per.main("mac", senza("tailscale"), AMBIENTE, Path(vuota), Path(vuota), uscita), 0)
        self.assertEqual(uscita.getvalue().splitlines(), ["Questo computer è pronto", righe[0]])
        # i programmi dell'altro computer non si chiedono
        self.assertEqual(pronto_per.mancanti("mac", senza("bwrap", "systemctl"), AMBIENTE), [])

    def test_chiave_assente_o_vuota(self):
        righe = pronto_per.mancanti("mac", tutto, AMBIENTE | {"SONAR_TOKEN": "", "DATABASE_URL": "   "})
        self.assertEqual([r.split()[3].rstrip(":") for r in righe], ["DATABASE_URL", "SONAR_TOKEN"])
        righe = pronto_per.mancanti("linux", tutto, AMBIENTE)
        self.assertEqual(len(righe), 3)
        self.assertIn("TELEGRAM_BOT_TOKEN", righe[0])
        self.assertNotIn(SEGRETO, "".join(righe))

    def test_altro_sistema(self):
        righe = pronto_per.mancanti("altro", tutto, AMBIENTE)
        self.assertEqual(len(righe), 1)
        self.assertIn("né un Mac né un Linux", righe[0])


class Principale(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa, self.utente = Path(cartella.name) / "casa", Path(cartella.name) / "utente"
        (self.casa / ".venv" / "bin").mkdir(parents=True)
        (self.casa / ".venv" / "bin" / "python").touch()
        # Il recinto del Mac non lascia leggere i file con un nome da chiavi (`.env`, `qualcosa.env`), nemmeno quelli
        # finti di una prova: qui i due file hanno un nome qualunque. I nomi veri li guarda `test_nomi_dei_file`.
        for nome, finto in (("FILE_CHIAVI", "chiavi-del-progetto.txt"),
                            ("AMBIENTE_LINUX", Path("config-finta") / "chiavi-dei-servizi.txt")):
            cambio = mock.patch.object(pronto_per, nome, finto)
            cambio.start()
            self.addCleanup(cambio.stop)
        self.progetto = self.casa / pronto_per.FILE_CHIAVI
        self.linux = self.utente / pronto_per.AMBIENTE_LINUX
        self.linux.parent.mkdir(parents=True)

    def lancia(self, nome: str, ambiente: dict | None = None, ha=tutto, versione=(3, 14)) -> tuple[int, str]:
        uscita = io.StringIO()
        codice = pronto_per.main(nome, ha, ambiente or {}, self.casa, self.utente, uscita,
                                versione=versione)
        self.assertNotIn(SEGRETO, uscita.getvalue())
        return codice, uscita.getvalue()

    def env(self, file: Path, nomi, extra: str = "") -> None:
        file.write_text("".join(f"{n}={SEGRETO}\n" for n in nomi) + extra, encoding="utf-8")

    def test_su_linux_legge_i_due_file_ed_esce_zero_con_il_solo_avviso(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        self.env(self.linux, pronto_per.CHIAVI_LINUX)
        self.assertEqual(self.lancia("linux"), (0, f"Questo computer è pronto\n{IPHONE}\n"))

    def test_su_linux_telegram_conta_solo_nel_file_dei_servizi(self):
        # nel Terminale o nel .env del progetto i servizi non le vedono: dire «pronto» sarebbe falso
        self.env(self.progetto, pronto_per.CHIAVI + pronto_per.CHIAVI_LINUX)
        for ambiente in ({}, TELEGRAM):
            with self.subTest(ambiente=sorted(ambiente)):
                codice, testo = self.lancia("linux", ambiente)
                self.assertEqual(codice, 1)
                self.assertNotIn("è pronto", testo)
                mancano = [riga for riga in testo.splitlines() if pronto_per.AMBIENTE_LINUX.name in riga]
                self.assertEqual([riga.split()[3] for riga in mancano], list(pronto_per.CHIAVI_LINUX))
        self.env(self.linux, pronto_per.CHIAVI_LINUX[:1])
        codice, testo = self.lancia("linux", TELEGRAM)
        self.assertEqual(codice, 1)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", testo)
        self.assertIn("TELEGRAM_CHAT_ID", testo)
        self.env(self.linux, pronto_per.CHIAVI_LINUX)
        self.assertEqual(self.lancia("linux"), (0, f"Questo computer è pronto\n{IPHONE}\n"))

    def test_senza_la_cartella_venv_non_e_pronto(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        (self.casa / ".venv" / "bin" / "python").unlink()
        for nome in ("mac", "linux"):
            with self.subTest(sistema=nome):
                self.env(self.linux, pronto_per.CHIAVI_LINUX)
                codice, testo = self.lancia(nome)
                self.assertEqual(codice, 1)
                self.assertNotIn("è pronto", testo)
                self.assertIn(".venv", testo.splitlines()[0])

    def test_sul_mac_il_file_di_linux_non_conta(self):
        self.env(self.linux, pronto_per.CHIAVI)
        codice, testo = self.lancia("mac")
        self.assertEqual(codice, 1)
        self.assertEqual(len(testo.splitlines()), len(pronto_per.CHIAVI))
        self.env(self.progetto, pronto_per.CHIAVI)
        self.assertEqual(self.lancia("mac"), (0, "Questo computer è pronto\n"))

    def test_forme_del_file_e_valori_vuoti(self):
        self.env(self.progetto, pronto_per.CHIAVI[3:], "# commento\nsenza uguale\n\n"
                 f"export FREELLMAPI_BASE_URL='{SEGRETO}'\nFREELLMAPI_API_KEY=\"\"\nDATABASE_URL= # da scrivere\n")
        codice, testo = self.lancia("mac")
        self.assertEqual(codice, 1)
        self.assertEqual(len(testo.splitlines()), 2)
        self.assertIn("FREELLMAPI_API_KEY", testo)
        self.assertIn("DATABASE_URL", testo)

    def test_su_linux_una_riga_con_export_nel_file_dei_servizi_non_vale(self):  # O06b: systemd la butta via
        self.env(self.progetto, pronto_per.CHIAVI)
        self.env(self.linux, pronto_per.CHIAVI_LINUX[1:], f"export TELEGRAM_BOT_TOKEN={SEGRETO}\n")
        codice, testo = self.lancia("linux", TELEGRAM)
        self.assertEqual(codice, 1)
        self.assertNotIn("è pronto", testo)
        self.assertIn("senza «export»", testo)
        self.assertIn("la riga di TELEGRAM_BOT_TOKEN", testo)
        self.assertIn("Manca la chiave TELEGRAM_BOT_TOKEN", testo)

    def test_su_linux_export_non_vale_anche_se_la_chiave_c_e_gia_altrove(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        self.env(self.linux, pronto_per.CHIAVI_LINUX, f"export DATABASE_URL={SEGRETO}\n  export\tSONAR_TOKEN={SEGRETO}\n")
        codice, testo = self.lancia("linux")
        self.assertEqual(codice, 1)
        self.assertIn("la riga di DATABASE_URL", testo)
        self.assertIn("la riga di SONAR_TOKEN", testo)

    def test_un_nome_strano_dopo_export_non_si_ripete(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        self.env(self.linux, pronto_per.CHIAVI_LINUX, f"export {SEGRETO} altro=1\n")
        codice, testo = self.lancia("linux")
        self.assertEqual(codice, 1)
        self.assertIn("senza «export»", testo)

    def test_su_linux_le_altre_chiavi_valgono_anche_solo_nel_file_dei_servizi(self):
        self.env(self.linux, pronto_per.CHIAVI + pronto_per.CHIAVI_LINUX)
        self.assertEqual(self.lancia("linux"), (0, f"Questo computer è pronto\n{IPHONE}\n"))

    def test_python_vecchio_che_fa_girare_la_lista(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        codice, testo = self.lancia("mac", versione=(3, 12))
        self.assertEqual(codice, 1)
        self.assertNotIn("è pronto", testo)
        self.assertIn("Python 3.12", testo)
        self.assertIn("brew install python@3.14", testo)

    def test_python_vecchio_dentro_venv(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        self.env(self.linux, pronto_per.CHIAVI_LINUX)
        for riga in ("version = 3.12.3\n", "version_info = 3.12.3\n"):
            with self.subTest(riga):
                (self.casa / ".venv" / "pyvenv.cfg").write_text(f"home = /usr/bin\n{riga}", encoding="utf-8")
                codice, testo = self.lancia("linux", versione=(3, 14))
                self.assertEqual(codice, 1)
                self.assertIn(".venv è fatta con Python 3.12", testo)
                self.assertIn("uv venv --python 3.14", testo)
        (self.casa / ".venv" / "pyvenv.cfg").write_text("version_info = 3.14.6\n", encoding="utf-8")
        self.assertEqual(self.lancia("linux", versione=(3, 14))[0], 0)

    def test_venv_di_cui_non_si_capisce_la_versione(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        (self.casa / ".venv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
        codice, testo = self.lancia("mac")
        self.assertEqual(codice, 1)
        self.assertIn("con quale Python", testo)

    def test_su_un_altro_sistema_non_parla_di_python(self):
        codice, testo = self.lancia("altro", versione=(3, 12))
        self.assertEqual(codice, 1)
        self.assertNotIn("Python", testo)

    def test_il_foglio_di_venv_che_non_si_legge(self):
        foglio = self.casa / ".venv" / "pyvenv.cfg"
        foglio.touch()
        vero = Path.read_text

        def leggi(percorso, *argomenti, **parole):
            if percorso == foglio:
                raise PermissionError(SEGRETO)
            return vero(percorso, *argomenti, **parole)

        self.env(self.progetto, pronto_per.CHIAVI)
        with mock.patch.object(Path, "read_text", leggi):
            codice, testo = self.lancia("mac")
        self.assertEqual(codice, 1)
        self.assertIn("con quale Python", testo)

    def test_l_ambiente_del_processo_vale_anche_se_nel_file_e_vuota(self):
        self.env(self.progetto, (), "SONAR_TOKEN=\n")
        self.assertEqual(self.lancia("mac", AMBIENTE)[0], 0)

    def test_con_mancanze_vere_esce_uno_senza_dire_pronto(self):
        codice, testo = self.lancia("linux", AMBIENTE | TELEGRAM, senza("bwrap"))
        self.assertEqual(codice, 1)
        self.assertNotIn("è pronto", testo)
        self.assertIn("recinto", testo.splitlines()[0])
        self.assertIn(IPHONE, testo)

    def test_un_file_che_non_si_legge_si_dice_senza_mostrare_niente(self):
        self.env(self.progetto, pronto_per.CHIAVI)
        with mock.patch.object(Path, "read_text", side_effect=PermissionError(SEGRETO)):
            codice, testo = self.lancia("mac", AMBIENTE)
        self.assertEqual(codice, 1)
        self.assertIn(f"Non riesco a leggere {self.progetto}", testo)

    def test_avvio_come_programma(self):
        uscita = io.StringIO()
        with mock.patch.object(sistema, "nome", return_value="mac"), mock.patch.object(sistema, "ha", return_value=True), \
                mock.patch.object(Path, "is_file", return_value=False), mock.patch.object(Path, "exists", return_value=True), \
                mock.patch.dict(os.environ, AMBIENTE, clear=True), \
                mock.patch.object(programmi_voluti, "avvisi", return_value=["Node.js è vecchio"]), \
                mock.patch.object(render_check, "c_e_un_browser", return_value=True), \
                mock.patch.dict(sys.modules), contextlib.redirect_stdout(uscita), \
                self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.pronto_per", None)
            runpy.run_module("tools.pronto_per", run_name="__main__")
        self.assertEqual((fine.exception.code, uscita.getvalue()), (0, "Questo computer è pronto\nAvviso: Node.js è vecchio\n"))


if __name__ == "__main__":
    unittest.main()
