# prova-di-regola
"""O04b: tools/servizi_installa.sh con comandi finti (launchctl, systemctl, loginctl, git): niente tocca il computer.

Lo script gira in un progetto finto, con il foglio vero dei servizi e uno sportello (tools/sistema.py) finto che
risponde il gestore che serve alla prova. Così non serve nessun interruttore di prova nel codice vero.
"""
import shutil
import sys
import unittest

from tests.test_shell_prove import Ambiente

SCRIPT = "tools/servizi_installa.sh"
NOMI_MAC = ("com.ai-software-house.office", "com.ai-software-house.unioni-automatiche", "com.ai-software-house.pulizia")
ACCESI = ("ai-software-house-office.service", "ai-software-house-unioni-automatiche.timer",
          "ai-software-house-pulizia.timer")
TUTTI = (*ACCESI, "ai-software-house-unioni-automatiche.service", "ai-software-house-pulizia.service")
SPORTELLO = """import sys
from pathlib import Path


def cartella_registri():
    cartella = Path.home() / "registri"
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


if __name__ == "__main__":
    print({{"gestore": "{gestore}", "registri": str(cartella_registri())}}[sys.argv[1]])
"""


class Progetto(Ambiente):
    def __init__(self, test: unittest.TestCase, gestore: str):
        super().__init__(test)
        self.script = self.copia(SCRIPT)
        self.copia("tools/servizi_elenco.py")
        self.copia("tools/percorso_sicuro.py")
        self.casa = self.script.parent.parent
        self.venv()
        (self.casa / "tools" / "__init__.py").write_text("", encoding="utf-8")
        self.sportello = self.casa / "tools" / "sistema.py"
        self.sportello.write_text(SPORTELLO.format(gestore=gestore), encoding="utf-8")
        self.finto("python3", f'exec "{sys.executable}" "$@"')
        self.finto("git", "exit 128")
        self.finto("id", 'if [ "$1" = -un ]; then echo utente; else echo 501; fi')
        # ROTTO=parola: il comando finto che la riceve fallisce
        for nome in ("launchctl", "systemctl", "loginctl"):
            self.finto(nome, 'if [ -n "$ROTTO" ] && [[ "$*" == *$ROTTO* ]]; then exit 3; fi')

    def venv(self) -> None:
        """La cartella .venv della casa finta, con un python che passa la chiamata a quello vero."""
        python = self.casa / ".venv" / "bin" / "python"
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/bin/bash\necho "venv $*" >> "{self.chiamate}"\nexec "{sys.executable}" "$@"\n',
                          encoding="utf-8")
        python.chmod(0o755)

    def fai(self, *argomenti: str, rotto: str = ""):
        return self.lancia(self.script, *argomenti, extra={"ROTTO": rotto})

    def di(self, comando: str) -> list[str]:
        return [riga for riga in self.registro().splitlines() if riga.startswith(comando + " ")]


class SulMac(unittest.TestCase):
    def setUp(self):
        self.a = Progetto(self, "launchd")
        # il foglio dei servizi dice i percorsi veri: sul Mac la cartella provvisoria sta dietro un rimando
        self.fogli = self.a.home.resolve() / "Library" / "LaunchAgents"  # solo-mac: ok (cartella finta)
        self.file = [self.fogli / f"{n}.plist" for n in NOMI_MAC]

    def test_installa(self):
        esito = self.a.fai("installa")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        for nome, file in zip(NOMI_MAC, self.file):
            self.assertIn(f"launchctl bootout gui/501/{nome}", self.a.registro())  # solo-mac: ok (comando finto)
            self.assertIn(f"launchctl bootstrap gui/501 {file}", self.a.registro())  # solo-mac: ok (comando finto)
            self.assertIn(str(self.a.casa), file.read_text(encoding="utf-8"))
        self.assertIn(str(self.a.home / "registri"), esito.stdout)
        self.assertEqual(self.a.di("systemctl"), [])

    def test_installa_dice_se_uno_non_si_accende(self):
        esito = self.a.fai("installa", rotto="pulizia.plist")
        self.assertEqual(esito.returncode, 1)
        self.assertIn(f"Non sono riuscito ad accendere {NOMI_MAC[2]}", esito.stderr)
        # il guasto di uno non ferma gli altri, e un «bootout» che fallisce non conta
        self.assertEqual(len([r for r in self.a.di("launchctl") if " bootstrap " in r]), 3)  # solo-mac: ok (finto)
        self.assertEqual(Progetto(self, "launchd").fai("installa", rotto="bootout").returncode, 0)

    def test_togli_solo_i_suoi_tre_file(self):
        self.a.fai("installa")
        altro = self.fogli / "com.altro.plist"
        altro.write_text("x", encoding="utf-8")
        esito = self.a.fai("togli")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual([p.name for p in self.fogli.iterdir()], ["com.altro.plist"])
        for nome in NOMI_MAC:
            self.assertIn(f"bootout gui/501/{nome}", self.a.registro())

    def test_stato(self):
        esito = self.a.fai("stato")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(esito.stdout.splitlines(), [f"{n}: acceso" for n in NOMI_MAC])
        self.assertIn(f"launchctl print gui/501/{NOMI_MAC[0]}", self.a.registro())  # solo-mac: ok (comando finto)
        self.assertFalse(self.fogli.exists())
        esito = self.a.fai("stato", rotto="unioni")
        self.assertEqual(esito.returncode, 1)
        self.assertEqual(esito.stdout.splitlines()[1], f"{NOMI_MAC[1]}: spento")


class SuLinux(unittest.TestCase):
    def setUp(self):
        self.a = Progetto(self, "systemd")
        self.fogli = self.a.home / ".config" / "systemd" / "user"

    def test_installa(self):
        esito = self.a.fai("installa")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(self.a.di("systemctl"),
                         ["systemctl --user daemon-reload", *(f"systemctl --user enable --now {n}" for n in ACCESI)])
        self.assertEqual(self.a.di("loginctl"), ["loginctl enable-linger utente"])
        self.assertEqual(sorted(p.name for p in self.fogli.iterdir()), sorted(TUTTI))
        self.assertEqual(self.a.di("launchctl"), [])  # solo-mac: ok (comando finto)

    def test_senza_linger_lo_dice_e_il_resto_va(self):
        esito = self.a.fai("installa", rotto="enable-linger")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("loginctl enable-linger utente", esito.stderr)
        self.assertIn("a mano", esito.stderr)
        self.assertNotIn("Fatto", esito.stdout)  # O06b
        self.assertIn("Servizi accesi, ma", esito.stdout)

    def test_un_servizio_che_non_si_accende(self):
        esito = self.a.fai("installa", rotto="office")
        self.assertEqual(esito.returncode, 1)
        self.assertIn(f"Non sono riuscito ad accendere {ACCESI[0]}", esito.stderr)
        self.assertEqual(len([r for r in self.a.di("systemctl") if " enable " in r]), 3)

    def test_togli_solo_i_suoi_file(self):
        self.a.fai("installa")
        (self.fogli / "altro.service").write_text("x", encoding="utf-8")
        esito = self.a.fai("togli")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual([p.name for p in self.fogli.iterdir()], ["altro.service"])
        for nome in ACCESI:
            self.assertIn(f"systemctl --user disable --now {nome}", self.a.registro())
        self.assertEqual(self.a.di("systemctl")[-1], "systemctl --user daemon-reload")

    def test_stato(self):
        esito = self.a.fai("stato")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(esito.stdout.splitlines(), [f"{n}: acceso" for n in ACCESI])
        self.assertIn(f"systemctl --user is-active {ACCESI[1]}", self.a.registro())
        esito = self.a.fai("stato", rotto="pulizia")
        self.assertEqual(esito.returncode, 1)
        self.assertEqual(esito.stdout.splitlines()[2], f"{ACCESI[2]}: spento")


class SoloIlClone(unittest.TestCase):
    """O20: su Oracle si accende solo chi tiene aggiornata la copia; i tre servizi della casa restano spenti."""

    def test_installa_stato_e_togli(self):
        a = Progetto(self, "systemd")
        esito = a.fai("installa", "clone")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("stato clone", esito.stdout)
        accendi = [r for r in a.di("systemctl") if " enable " in r]
        self.assertEqual(accendi, ["systemctl --user enable --now ai-software-house-allinea.timer"])
        self.assertEqual(a.fai("stato", "clone").stdout, "ai-software-house-allinea.timer: acceso\n")
        self.assertEqual(a.fai("togli", "clone").returncode, 0)
        self.assertEqual(list((a.home / ".config" / "systemd" / "user").iterdir()), [])

    def test_i_giri_da_soli_solo_su_oracle(self):  # O24
        a = Progetto(self, "systemd")
        esito = a.fai("installa", "giri")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual([r for r in a.di("systemctl") if " enable " in r], ["systemctl --user enable --now ai-software-house-giri.timer"])
        self.assertEqual(a.fai("stato", "giri").stdout, "ai-software-house-giri.timer: acceso\n")
        self.assertIn("non si fanno due volte", Progetto(self, "launchd").fai("installa", "giri").stderr)

    def test_la_prova_di_unione_da_sola_solo_su_oracle(self):  # O26
        a = Progetto(self, "systemd")
        esito = a.fai("installa", "prove")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual([r for r in a.di("systemctl") if " enable " in r], ["systemctl --user enable --now ai-software-house-prove.timer"])
        b = Progetto(self, "launchd")
        self.assertIn("solo la macchina Oracle", b.fai("installa", "prove").stderr)
        self.assertEqual(b.di("launchctl"), [])  # solo-mac: ok (comando finto)

    def test_la_checklist_si_accende_sul_mac_e_su_linux(self):  # O35
        a = Progetto(self, "systemd")
        self.assertEqual(a.fai("installa", "checklist").returncode, 0)
        self.assertEqual([r for r in a.di("systemctl") if " enable " in r], ["systemctl --user enable --now ai-software-house-checklist.timer"])
        b = Progetto(self, "launchd")
        self.assertEqual(b.fai("installa", "checklist").returncode, 0)
        accesi = [r for r in b.di("launchctl") if " bootstrap " in r]  # solo-mac: ok (comando finto)
        self.assertEqual(len(accesi), 1)
        self.assertIn("com.ai-software-house.checklist.plist", accesi[0])

    def test_le_sessioni_si_accendono_solo_sul_mac(self):  # O36
        a = Progetto(self, "launchd")
        self.assertEqual(a.fai("installa", "sessioni").returncode, 0)
        accesi = [r for r in a.di("launchctl") if " bootstrap " in r]  # solo-mac: ok (comando finto)
        self.assertEqual(len(accesi), 1)
        self.assertIn("com.ai-software-house.sessioni.plist", accesi[0])
        b = Progetto(self, "systemd")
        esito = b.fai("installa", "sessioni")
        self.assertNotEqual(esito.returncode, 0)
        self.assertIn("arriva col trasloco", esito.stderr.lower())
        self.assertEqual(b.di("systemctl"), [])

    def test_il_pezzo_dei_giri_del_mac_solo_sul_mac(self):  # O27
        a = Progetto(self, "launchd")
        self.assertEqual(a.fai("installa", "giri-mac").returncode, 0)
        accesi = [r for r in a.di("launchctl") if " bootstrap " in r]  # solo-mac: ok (comando finto)
        self.assertEqual(len(accesi), 1)
        self.assertIn("com.ai-software-house.giri-mac.plist", accesi[0])
        self.assertEqual(a.fai("stato", "giri-mac").stdout, "com.ai-software-house.giri-mac: acceso\n")
        b = Progetto(self, "systemd")
        self.assertIn("solo il Mac", b.fai("installa", "giri-mac").stderr)
        self.assertEqual(b.di("systemctl"), [])

    def test_sul_mac_non_serve_e_una_parola_sbagliata_si_dice(self):
        a = Progetto(self, "launchd")
        self.assertIn("Sul Mac non serve", a.fai("installa", "clone").stderr)
        self.assertEqual(a.di("launchctl"), [])  # solo-mac: ok (comando finto)
        esito = a.fai("installa", "tutto")
        self.assertEqual(esito.returncode, 2)
        self.assertIn("[clone | giri | giri-mac | prove | checklist | sessioni | unisci]", esito.stderr)


class NienteFattoSeNonEVero(unittest.TestCase):
    """O06b: senza .venv, o dopo un comando fallito, non si scrive «Fatto» né «Servizi tolti»."""

    def test_installa_senza_venv(self):
        for gestore in ("launchd", "systemd"):
            with self.subTest(gestore):
                a = Progetto(self, gestore)
                shutil.rmtree(a.casa / ".venv")
                esito = a.fai("installa")
                self.assertEqual(esito.returncode, 1)
                self.assertNotIn("Fatto", esito.stdout)
                self.assertIn(".venv", esito.stderr)

    def test_installa_dopo_un_comando_fallito(self):
        for gestore, rotto in (("launchd", "pulizia.plist"), ("systemd", "office"), ("systemd", "daemon-reload")):
            with self.subTest(gestore=gestore, rotto=rotto):
                esito = Progetto(self, gestore).fai("installa", rotto=rotto)
                self.assertEqual(esito.returncode, 1)
                self.assertNotIn("Fatto", esito.stdout)
                self.assertIn("Non tutto è andato a buon fine", esito.stderr)

    def test_togli_dopo_un_comando_fallito(self):
        for gestore, rotto in (("launchd", "unioni"), ("systemd", "disable"), ("systemd", "daemon-reload")):
            with self.subTest(gestore=gestore, rotto=rotto):
                a = Progetto(self, gestore)
                a.fai("installa")
                if gestore == "launchd":
                    # un servizio già spento non è un errore: lo è quello che resta acceso
                    a.finto("launchctl", 'if [[ "$*" == *$ROTTO* && "$1" == bootout ]]; then exit 3; fi')
                esito = a.fai("togli", rotto=rotto)
                self.assertEqual(esito.returncode, 1)
                self.assertNotIn("Servizi tolti", esito.stdout)
                self.assertIn(rotto if rotto != "disable" else "office", esito.stderr)

    def test_togli_un_servizio_gia_spento_non_e_un_errore(self):
        a = Progetto(self, "launchd")
        a.finto("launchctl", 'exit 3')  # non era acceso: «bootout» e «print» rispondono no
        esito = a.fai("togli")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Servizi tolti.", esito.stdout)


class QualeCasaEQuandoSiFerma(unittest.TestCase):
    def test_da_una_cartella_di_lavoro_installa_la_casa_vera(self):
        a = Progetto(self, "systemd")
        a.finto("git", 'echo "/la/casa/vera/.git"')
        a.fai("installa")
        testo = (a.home / ".config" / "systemd" / "user" / ACCESI[0]).read_text(encoding="utf-8")
        self.assertIn("WorkingDirectory=/la/casa/vera\n", testo)

    def test_usa_il_python_della_casa_se_c_e(self):
        a = Progetto(self, "systemd")
        self.assertEqual(a.fai("stato").returncode, 0)
        self.assertEqual(a.di("python3"), [])
        self.assertTrue(a.di("venv"))

    def test_nessun_gestore(self):
        a = Progetto(self, "nessuno")
        for comando in ("installa", "togli", "stato"):
            esito = a.fai(comando)
            self.assertEqual(esito.returncode, 1)
            self.assertIn("tenga accesi i servizi", esito.stderr)
            self.assertIn("systemd", esito.stderr)
        self.assertEqual(a.di("systemctl") + a.di("launchctl"), [])  # solo-mac: ok (comando finto)
        self.assertFalse((a.home / ".config").exists())

    def test_comando_sconosciuto(self):
        a = Progetto(self, "systemd")
        for argomenti in ((), ("accendi",)):
            esito = a.fai(*argomenti)
            self.assertEqual(esito.returncode, 2)
            self.assertIn("installa | togli | stato", esito.stderr)

    def test_se_lo_sportello_o_il_foglio_si_rompono_lo_dice(self):
        a = Progetto(self, "systemd")
        (a.casa / "tools" / "servizi_elenco.py").write_text("raise SystemExit(1)\n", encoding="utf-8")
        esito = a.fai("installa")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("preparare i file", esito.stderr)
        a.sportello.write_text("raise SystemExit(1)\n", encoding="utf-8")
        esito = a.fai("installa")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("Non riesco a chiedere", esito.stderr)
        self.assertEqual(a.di("systemctl"), [])


if __name__ == "__main__":
    unittest.main()
