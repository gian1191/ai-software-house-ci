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
TRE = ("ufficio", "unioni", "pulizia")
# chi lavora lo legge tools/allinea_copia.py: qui uno finto e corto, quello vero lo prova tests/test_servizi_elenco.py
CHI_LAVORA = """def chi_lavora(casa):
    foglio = casa / "runs" / "testimone.txt"
    return foglio.read_text(encoding="utf-8") if foglio.exists() else "mac"
"""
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
        (self.casa / "tools" / "allinea_copia.py").write_text(CHI_LAVORA, encoding="utf-8")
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

    def testimone(self, chi: str) -> None:
        if chi:
            (self.casa / "runs").mkdir(exist_ok=True)
            (self.casa / "runs" / "testimone.txt").write_text(chi, encoding="utf-8")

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
        self.a.testimone("linux")
        self.fogli = self.a.home / ".config" / "systemd" / "user"

    def test_installa(self):
        esito = self.a.fai("installa", *TRE)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual([r for r in self.a.di("systemctl") if " is-active " not in r],
                         ["systemctl --user daemon-reload", *(f"systemctl --user enable --now {n}" for n in ACCESI)])
        self.assertEqual(self.a.di("loginctl"), ["loginctl enable-linger utente"])
        self.assertEqual(sorted(p.name for p in self.fogli.iterdir()), sorted(TUTTI))
        self.assertEqual(self.a.di("launchctl"), [])  # solo-mac: ok (comando finto)

    def test_senza_linger_lo_dice_e_il_resto_va(self):
        esito = self.a.fai("installa", *TRE, rotto="enable-linger")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("loginctl enable-linger utente", esito.stderr)
        self.assertIn("a mano", esito.stderr)
        self.assertNotIn("Fatto", esito.stdout)  # O06b
        self.assertIn("Servizi accesi, ma", esito.stdout)

    def test_un_servizio_che_non_si_accende(self):
        esito = self.a.fai("installa", *TRE, rotto="office")
        self.assertEqual(esito.returncode, 1)
        self.assertIn(f"Non sono riuscito ad accendere {ACCESI[0]}", esito.stderr)
        self.assertEqual(len([r for r in self.a.di("systemctl") if " enable " in r]), 3)

    def test_togli_solo_i_suoi_file(self):
        self.a.fai("installa", *TRE)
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


class QualiServizi(unittest.TestCase):
    """O48: si sceglie per nome quali servizi accendere. Il foglio vero decide, launchctl e systemctl sono finti."""

    def accesi(self, a: Progetto) -> list[str]:
        return [r for r in a.di("launchctl") + a.di("systemctl") if " bootstrap " in r or " enable " in r]  # solo-mac: ok (finti)

    def test_uno_solo_su_oracle_e_dice_come_stanno_tutti(self):
        a = Progetto(self, "systemd")
        a.finto("systemctl", '[[ "$*" != *is-active* || "$*" == *office* ]]')
        esito = a.fai("installa", "ufficio")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(self.accesi(a), [f"systemctl --user enable --now {ACCESI[0]}"])
        self.assertEqual([p.name for p in (a.home / ".config" / "systemd" / "user").iterdir()], [ACCESI[0]])
        self.assertIn("stato ufficio", esito.stdout)
        self.assertEqual(esito.stdout.splitlines()[-3:], [f"{ACCESI[0]}: acceso", f"{ACCESI[1]}: spento", f"{ACCESI[2]}: spento"])

    def test_uno_solo_sul_mac(self):
        for nome, etichetta in zip(("ufficio", "unioni", "pulizia"), NOMI_MAC):
            with self.subTest(nome):
                a = Progetto(self, "launchd")
                self.assertEqual(a.fai("installa", nome).returncode, 0)
                self.assertEqual(len(self.accesi(a)), 1)
                self.assertIn(f"{etichetta}.plist", self.accesi(a)[0])

    def test_sul_mac_senza_scelta_non_cambia_niente(self):
        a = Progetto(self, "launchd")
        esito = a.fai("installa")
        self.assertEqual(len(self.accesi(a)), 3)
        self.assertNotIn("Adesso sul computer", esito.stdout)
        self.assertEqual(len(esito.stdout.splitlines()), 1)

    def test_su_oracle_senza_scelta_non_accende_niente(self):
        for chi in ("", "linux"):  # nemmeno quando il testimone è suo
            for argomenti in (("installa",), ("installa", "casa")):
                with self.subTest(chi=chi, argomenti=argomenti):
                    a = Progetto(self, "systemd")
                    a.testimone(chi)
                    esito = a.fai(*argomenti)
                    self.assertEqual(esito.returncode, 1)
                    self.assertIn("devi dire tu quali servizi", esito.stderr)
                    self.assertNotIn("preparare i file", esito.stderr)
                    self.assertEqual(a.di("systemctl") + a.di("loginctl"), [])
                    self.assertFalse((a.home / ".config").exists())

    def test_su_oracle_pulizia_e_unioni_si_rifiutano_finche_lavora_il_mac(self):
        for chi in ("", "mac", "boh"):
            for scelta in (("pulizia",), ("unioni",), ("ufficio", "pulizia"), ("unioni", "ufficio")):
                with self.subTest(chi=chi, scelta=scelta):
                    a = Progetto(self, "systemd")
                    a.testimone(chi)
                    esito = a.fai("installa", *scelta)
                    self.assertEqual(esito.returncode, 1)
                    self.assertIn("la casa lavora sul Mac", esito.stderr)
                    self.assertEqual(a.di("systemctl"), [])  # nemmeno l'ufficio: o tutta la scelta o niente
                    self.assertFalse((a.home / ".config").exists())

    def test_su_oracle_con_il_testimone_si_accendono_per_nome(self):
        a = Progetto(self, "systemd")
        a.testimone("linux")
        self.assertEqual(a.fai("installa", "pulizia", "unioni", "pulizia").returncode, 0)
        self.assertEqual(self.accesi(a), [f"systemctl --user enable --now {n}" for n in ACCESI[1:]])

    def test_un_nome_sbagliato_ferma_tutto(self):
        for gestore in ("launchd", "systemd"):
            for parole in (("uffici",), ("ufficio", "pulizie"), ("ufficio", "giri"), ("casa", "ufficio"), ("clone", "ufficio"), ("ufficio", "")):
                with self.subTest(gestore=gestore, parole=parole):
                    a = Progetto(self, gestore)
                    esito = a.fai("installa", *parole)
                    self.assertEqual(esito.returncode, 2)
                    self.assertIn("ufficio pulizia unioni", esito.stderr)
                    self.assertEqual(self.accesi(a), [])

    def test_spegnerne_uno_non_tocca_gli_altri(self):
        for gestore, posto, file in (("launchd", "Library/LaunchAgents", {f"{n}.plist" for n in NOMI_MAC}),  # solo-mac: ok (cartella finta)
                                     ("systemd", ".config/systemd/user", set(TUTTI))):
            with self.subTest(gestore):
                a = Progetto(self, gestore)
                a.testimone("linux")
                a.fai("installa", *TRE)
                a.testimone("mac")  # spegnere si può sempre, anche quando accendere è vietato
                prima = len(a.registro().splitlines())
                esito = a.fai("togli", "pulizia")
                self.assertEqual(esito.returncode, 0, esito.stderr)
                rimasti = {p.name for p in (a.home / posto).iterdir()}
                self.assertEqual(rimasti, {f for f in file if "pulizia" not in f})
                spenti = [r for r in a.registro().splitlines()[prima:] if "bootout" in r or " disable " in r]
                self.assertEqual(len(spenti), 1)
                self.assertIn("pulizia", spenti[0])

    def test_stato_di_uno_solo(self):
        a = Progetto(self, "systemd")
        esito = a.fai("stato", "ufficio", rotto="pulizia")
        self.assertEqual((esito.returncode, esito.stdout), (0, f"{ACCESI[0]}: acceso\n"))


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
                a.testimone("linux")
                shutil.rmtree(a.casa / ".venv")
                esito = a.fai("installa", *TRE)
                self.assertEqual(esito.returncode, 1)
                self.assertNotIn("Fatto", esito.stdout)
                self.assertIn(".venv", esito.stderr)

    def test_installa_dopo_un_comando_fallito(self):
        for gestore, rotto in (("launchd", "pulizia.plist"), ("systemd", "office"), ("systemd", "daemon-reload")):
            with self.subTest(gestore=gestore, rotto=rotto):
                a = Progetto(self, gestore)
                a.testimone("linux")
                esito = a.fai("installa", *TRE, rotto=rotto)
                self.assertEqual(esito.returncode, 1)
                self.assertNotIn("Fatto", esito.stdout)
                self.assertIn("Non tutto è andato a buon fine", esito.stderr)

    def test_togli_dopo_un_comando_fallito(self):
        for gestore, rotto in (("launchd", "unioni"), ("systemd", "disable"), ("systemd", "daemon-reload")):
            with self.subTest(gestore=gestore, rotto=rotto):
                a = Progetto(self, gestore)
                a.testimone("linux")
                a.fai("installa", *TRE)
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
        a.fai("installa", "ufficio")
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
        esito = a.fai("installa", "ufficio")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("preparare i file", esito.stderr)
        a.sportello.write_text("raise SystemExit(1)\n", encoding="utf-8")
        esito = a.fai("installa", "ufficio")
        self.assertEqual(esito.returncode, 1)
        self.assertIn("Non riesco a chiedere", esito.stderr)
        self.assertEqual(a.di("systemctl"), [])


if __name__ == "__main__":
    unittest.main()
