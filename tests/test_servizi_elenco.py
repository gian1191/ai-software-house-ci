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
    def lancia(self, *argomenti: str) -> tuple[int, str, str]:
        uscita, errori = io.StringIO(), io.StringIO()
        with mock.patch.object(sistema, "cartella_registri", return_value=REGISTRI), \
                contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(errori):
            codice = servizi_elenco.main(list(argomenti))
        return codice, uscita.getvalue(), errori.getvalue()

    def cartella(self) -> Path:
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        return Path(temporanea.name) / "dove"

    def test_scrive_per_launchd(self):
        dove = self.cartella()
        codice, uscita, _ = self.lancia("scrivi", "launchd", str(CASA), str(dove))
        self.assertEqual(codice, 0)
        nomi = [s.nome for s in servizi_elenco.SERVIZI]
        self.assertEqual(uscita.splitlines(), [f"{n}\t{dove / (n + '.plist')}" for n in nomi])
        self.assertEqual(sorted(p.name for p in dove.iterdir()), sorted(f"{n}.plist" for n in nomi))
        self.assertEqual(plistlib.loads((dove / f"{nomi[0]}.plist").read_bytes()), mac(UFFICIO))

    def test_scrive_per_systemd(self):
        dove = self.cartella()
        codice, uscita, _ = self.lancia("scrivi", "systemd", str(CASA), str(dove))
        self.assertEqual(codice, 0)
        accesi = ["ai-software-house-office.service", "ai-software-house-unioni-automatiche.timer",
                  "ai-software-house-pulizia.timer"]
        self.assertEqual(uscita.splitlines(), [f"{n}\t{dove / n}" for n in accesi])
        self.assertEqual(len(list(dove.iterdir())), 5)

    def test_richiesta_sbagliata(self):
        for argomenti in ((), ("scrivi", "cron", "a", "b"), ("leggi", "launchd", "a", "b")):
            codice, uscita, errori = self.lancia(*argomenti)
            self.assertEqual((codice, uscita), (2, ""))
            self.assertIn("Uso:", errori)

    def test_avvio_come_programma(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["servizi_elenco"]), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.servizi_elenco", None)
            runpy.run_module("tools.servizi_elenco", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
