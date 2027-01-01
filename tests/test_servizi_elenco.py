"""O04a: il foglio unico dei servizi. I valori si confrontano con quello che si legge davvero negli script di oggi."""
import contextlib
import io
import plistlib
import re
import runpy
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import servizi_elenco, sistema

RADICE = Path(__file__).resolve().parent.parent
CASA = Path("/casa/finta")
REGISTRI = Path("/registri/finti")
UFFICIO, UNIONI, PULIZIA = servizi_elenco.SERVIZI
TRE = ("ufficio", "unioni", "pulizia")
ACCESI = ["ai-software-house-office.service", "ai-software-house-unioni-automatiche.timer",
          "ai-software-house-pulizia.timer"]


def oggi(script: str) -> str:
    return (RADICE / "tools" / script).read_text(encoding="utf-8")


def mac(servizio, casa: Path = CASA, registri: Path = REGISTRI) -> dict:
    return plistlib.loads(servizi_elenco.testo_launchd(servizio, casa, registri).encode("utf-8"))


def righe(testo: str, chiave: str) -> list[str]:
    return [riga.partition("=")[2] for riga in testo.splitlines() if riga.startswith(chiave + "=")]


def unita(servizio, casa: Path = CASA, registri: Path = REGISTRI) -> dict[str, str]:
    return servizi_elenco.testo_systemd(servizio, casa, registri)


class Launchd(unittest.TestCase):
    def test_ufficio_come_oggi(self):
        script = oggi("office_service.sh")
        etichetta = re.search(r'LABEL="([^"]+)"', script).group(1)
        riga = next(r for r in script.splitlines() if "tools.visual_office" in r)
        comando = [v.replace("$HOUSE", str(CASA)) for v in re.findall(r"<string>([^<]*)</string>", riga)]
        registro = re.search(r'LOG="\$HOME/.*/([^/"]+)"', script).group(1)
        attesa = int(re.search(r"<key>ThrottleInterval</key><integer>(\d+)</integer>", script).group(1))
        dati = mac(UFFICIO)
        self.assertEqual(etichetta, "com.ai-software-house.office")
        self.assertEqual(dati["Label"], etichetta)
        self.assertEqual(dati["ProgramArguments"], comando)
        self.assertEqual(dati["ThrottleInterval"], attesa)
        self.assertEqual(dati["StandardOutPath"], str(REGISTRI / registro))
        self.assertEqual(dati["StandardErrorPath"], str(REGISTRI / registro))
        self.assertEqual(dati["EnvironmentVariables"], {"PYTHONUNBUFFERED": "1"})
        self.assertEqual(dati["WorkingDirectory"], str(CASA))
        self.assertTrue(dati["RunAtLoad"] and dati["KeepAlive"])
        self.assertNotIn("StartInterval", dati)

    def test_unioni_come_oggi(self):
        script = oggi("unioni-automatiche-installa.sh")
        dati = mac(UNIONI)
        self.assertEqual(dati["Label"], re.search(r"<key>Label</key><string>([^<]+)</string>", script).group(1))
        self.assertEqual(dati["ProgramArguments"], ["/bin/bash", str(CASA / "tools" / "unioni_automatiche.sh")])
        self.assertEqual(dati["StartInterval"], int(re.search(r"<integer>(\d+)</integer>", script).group(1)))
        self.assertEqual(dati["StandardOutPath"], str(REGISTRI / "ai-software-house-unioni.log"))
        self.assertTrue(dati["RunAtLoad"])
        self.assertNotIn("KeepAlive", dati)
        self.assertNotIn("EnvironmentVariables", dati)

    def test_pulizia_come_il_foglio_di_oggi(self):
        foglio = oggi("pulizia_tutta.plist.esempio").replace("__RADICE__", str(CASA))
        attesi = plistlib.loads(foglio.replace("__HOME__/Library/Logs", str(REGISTRI)).encode("utf-8"))  # solo-mac: ok (testo del foglio di oggi)
        self.assertEqual(mac(PULIZIA), attesi)

    def test_percorsi_con_spazi_e_segni(self):
        casa = Path("/Users/utente/uno & due/la casa")
        self.assertEqual(mac(UFFICIO, casa)["WorkingDirectory"], str(casa))


class Systemd(unittest.TestCase):
    def test_ufficio_sempre_acceso(self):
        file = unita(UFFICIO)
        self.assertEqual(list(file), ["ai-software-house-office.service"])
        testo = file["ai-software-house-office.service"]
        self.assertEqual(shlex.split(righe(testo, "ExecStart")[0]), mac(UFFICIO)["ProgramArguments"])
        self.assertEqual(righe(testo, "Restart"), ["always"])
        self.assertEqual(righe(testo, "RestartSec"), ["10"])
        self.assertEqual(righe(testo, "WantedBy"), ["default.target"])
        self.assertEqual(righe(testo, "WorkingDirectory"), [str(CASA)])
        self.assertEqual(righe(testo, "Environment"), ['"PYTHONUNBUFFERED=1"'])
        self.assertEqual(righe(testo, "EnvironmentFile"), ["-%h/.config/ai-software-house/ambiente.env"])
        registro = f"append:{REGISTRI}/ai-software-house-office.log"
        self.assertEqual(righe(testo, "StandardOutput"), [registro])
        self.assertEqual(righe(testo, "StandardError"), [registro])

    def test_a_tempo_con_il_suo_timer(self):
        for servizio, minuti, corto in ((UNIONI, 25, "unioni-automatiche"), (PULIZIA, 10, "pulizia")):
            with self.subTest(corto=corto):
                file = unita(servizio)
                nome = f"ai-software-house-{corto}"
                self.assertEqual(list(file), [f"{nome}.service", f"{nome}.timer"])
                self.assertEqual(righe(file[f"{nome}.service"], "Type"), ["oneshot"])
                self.assertEqual(righe(file[f"{nome}.service"], "Restart"), [])
                self.assertEqual(len(righe(file[f"{nome}.service"], "EnvironmentFile")), 1)
                timer = file[f"{nome}.timer"]
                self.assertEqual(righe(timer, "OnActiveSec"), ["10s"])
                self.assertEqual(righe(timer, "OnUnitActiveSec"), [f"{minuti}min"])
                self.assertEqual(righe(timer, "WantedBy"), ["timers.target"])

    def test_la_pulizia_ha_il_path_di_linux(self):
        testo = unita(PULIZIA)["ai-software-house-pulizia.service"]
        self.assertEqual(righe(testo, "Environment"), ['"PATH=/usr/local/bin:/usr/bin:/bin"'])

    def test_percorsi_con_spazi_percento_e_dollaro(self):
        casa = Path('/home/u/uno due/100% "$casa"')
        testo = unita(UFFICIO, casa, Path("/r e/100%"))["ai-software-house-office.service"]
        # ExecStart toglie le virgolette e legge %% e $$ come un segno solo
        comando = [v.replace("%%", "%").replace("$$", "$") for v in shlex.split(righe(testo, "ExecStart")[0])]
        self.assertEqual(comando[0], f"{casa}/.venv/bin/python")
        # queste righe systemd le legge intere, virgolette comprese: non si mettono
        self.assertEqual(righe(testo, "WorkingDirectory"), ['/home/u/uno due/100%% "$casa"'])
        self.assertEqual(righe(testo, "StandardOutput"), ["append:/r e/100%%/ai-software-house-office.log"])


class Registri(unittest.TestCase):
    def test_senza_cartella_chiede_allo_sportello(self):
        with mock.patch.object(sistema, "cartella_registri", return_value=Path("/dal/sistema")):
            self.assertIn("/dal/sistema/", servizi_elenco.testo_launchd(UFFICIO, CASA))
            self.assertIn("/dal/sistema/", servizi_elenco.testo_systemd(UFFICIO, CASA)["ai-software-house-office.service"])


class RigaDiComando(unittest.TestCase):
    """Dove scrivere non arriva mai da fuori: è il posto del gestore dentro la cartella (finta) dell'utente."""

    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.utente = Path(temporanea.name).resolve() / "utente"
        self.fuori = Path(temporanea.name).resolve() / "fuori"
        for cartella in (self.utente, self.fuori):
            cartella.mkdir()
        # una casa finta in cui il testimone è di Linux: lì i tre servizi si possono accendere, per nome
        self.casa = Path(temporanea.name).resolve() / "casa"
        (self.casa / "runs").mkdir(parents=True)
        self.testimone = self.casa / "runs" / "testimone.txt"
        self.testimone.write_text("linux\n", encoding="utf-8")
        self.posti = {gestore: self.utente / posto for gestore, posto in servizi_elenco.POSTI.items()}

    def lancia(self, *argomenti: str) -> tuple[int, str, str]:
        uscita, errori = io.StringIO(), io.StringIO()
        with mock.patch.object(sistema, "cartella_registri", return_value=REGISTRI), \
                mock.patch.object(Path, "home", return_value=self.utente), \
                contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(errori):
            codice = servizi_elenco.main(list(argomenti))
        return codice, uscita.getvalue(), errori.getvalue()

    def test_i_posti_dei_gestori(self):
        self.assertEqual(servizi_elenco.POSTI, {"launchd": Path("Library/LaunchAgents"),  # solo-mac: ok (posto atteso)
                                                "systemd": Path(".config/systemd/user")})

    def test_scrive_per_launchd(self):
        dove = self.posti["launchd"]
        codice, uscita, _ = self.lancia("scrivi", "launchd", str(CASA))
        self.assertEqual(codice, 0)
        nomi = [s.nome for s in servizi_elenco.SERVIZI]
        self.assertEqual(uscita.splitlines(), [f"{n}\t{dove / (n + '.plist')}" for n in nomi])
        self.assertEqual(sorted(p.name for p in dove.iterdir()), sorted(f"{n}.plist" for n in nomi))
        self.assertEqual(plistlib.loads((dove / f"{nomi[0]}.plist").read_bytes()), mac(UFFICIO))

    def test_scrive_per_systemd(self):
        dove = self.posti["systemd"]
        codice, uscita, _ = self.lancia("scrivi", "systemd", str(self.casa), *TRE)
        self.assertEqual(codice, 0)
        self.assertEqual(uscita.splitlines(), [f"{n}\t{dove / n}" for n in ACCESI])
        self.assertEqual(len(list(dove.iterdir())), 5)

    def test_nomi_dice_gli_stessi_nomi_senza_scrivere(self):
        for gestore in servizi_elenco.POSTI:
            with self.subTest(gestore=gestore):
                codice, soli_nomi, _ = self.lancia("nomi", gestore)
                self.assertEqual(codice, 0)
                self.assertFalse(self.posti[gestore].exists())
                self.assertEqual(self.lancia("scrivi", gestore, str(self.casa), *TRE)[:2], (0, soli_nomi))

    def test_richiesta_sbagliata(self):
        # la forma di prima, con la cartella dove scrivere, non si accetta più
        for argomenti in ((), ("scrivi",), ("scrivi", "cron", "a"), ("leggi", "launchd", "a"), ("scrivi", "launchd"),
                          ("scrivi", "launchd", "a", str(self.fuori)), ("nomi", "cron"), ("nomi", "systemd", "a"),
                          ("scrivi", "systemd", "ufficio"), ("scrivi", "launchd", "a", "ufficio", "giri"), ("nomi", "launchd", "casa")):
            with self.subTest(argomenti=argomenti):
                codice, uscita, errori = self.lancia(*argomenti)
                self.assertEqual((codice, uscita), (2, ""))
                self.assertIn("Uso:", errori)
        self.assertEqual(list(self.fuori.iterdir()), [])

    def test_un_posto_che_porta_fuori_dalla_cartella_dell_utente_si_rifiuta(self):
        # la cartella del gestore è un rimando verso fuori: non si scrive e non si dicono nemmeno i nomi
        self.posti["systemd"].parent.mkdir(parents=True)
        self.posti["systemd"].symlink_to(self.fuori, target_is_directory=True)
        for argomenti in (("scrivi", "systemd", str(self.casa), *TRE), ("nomi", "systemd")):
            with self.subTest(argomenti=argomenti):
                codice, uscita, errori = self.lancia(*argomenti)
                self.assertEqual((codice, uscita), (1, ""))
                self.assertIn("fuori dalla cartella dell'utente", errori)
        self.assertEqual(list(self.fuori.iterdir()), [])

    def test_un_file_che_e_un_rimando_verso_fuori_non_si_scrive_e_non_si_scrive_nessun_altro(self):
        bersaglio = self.fuori / "bersaglio.txt"
        bersaglio.write_text("intatto", encoding="utf-8")
        dove = self.posti["systemd"]
        dove.mkdir(parents=True)
        (dove / ACCESI[-1]).symlink_to(bersaglio)  # l'ultimo: se si scrivesse man mano, i primi sarebbero già scritti
        codice, uscita, errori = self.lancia("scrivi", "systemd", str(self.casa), *TRE)
        self.assertEqual((codice, uscita), (1, ""))
        self.assertIn("fuori dalla cartella dell'utente", errori)
        self.assertEqual(bersaglio.read_text(encoding="utf-8"), "intatto")
        self.assertEqual([p.name for p in dove.iterdir()], [ACCESI[-1]])

    def test_su_linux_senza_scelta_o_con_una_vietata_non_si_scrive(self):  # O48, con il vero chi_lavora
        self.assertEqual(self.lancia("scrivi", "systemd", str(self.casa))[:2], (servizi_elenco.RIFIUTO, ""))
        for scritto in (b"mac", b"", b"\xff\xfe", None):  # un foglio vuoto, rotto o assente non dà permessi
            with self.subTest(scritto=scritto):
                self.testimone.unlink() if scritto is None else self.testimone.write_bytes(scritto)
                codice, uscita, errori = self.lancia("scrivi", "systemd", str(self.casa), "ufficio", "unioni")
                self.assertEqual((codice, uscita), (servizi_elenco.RIFIUTO, ""))
                self.assertIn("unioni, perché adesso la casa lavora sul Mac", errori)
        self.assertFalse(self.posti["systemd"].exists())
        self.assertEqual(self.lancia("scrivi", "systemd", str(self.casa), "ufficio")[0], 0)
        self.assertEqual([p.name for p in self.posti["systemd"].iterdir()], ACCESI[:1])

    def test_scrivi_in_una_cartella_data_dal_codice(self):
        dove = self.utente / "altrove"
        with mock.patch.object(sistema, "cartella_registri", return_value=REGISTRI):
            self.assertEqual(servizi_elenco.scrivi("systemd", CASA, dove), servizi_elenco.nomi("systemd", dove))
        self.assertEqual(len(list(dove.iterdir())), 5)

    def test_avvio_come_programma(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["servizi_elenco"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.servizi_elenco", None)
            runpy.run_module("tools.servizi_elenco", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
