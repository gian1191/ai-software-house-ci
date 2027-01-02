"""O20: la copia su Oracle segue main da sola. Depositi finti in una cartella provvisoria, avvisi e programmi finti."""
import contextlib
import io
import json
import os
import runpy
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import allinea_copia as ac
from tools import servizi_elenco, sistema

ORA = 1_800_000_000.0
FINTA = "ghp" + "_" + "a1B2" * 9  # la forma di una chiave di GitHub, composta qui: non è una chiave


def git(cartella: Path, *argomenti: str) -> str:
    comando = ["git", "-c", "user.name=u", "-c", "user.email=u@example.com", "-c", "init.defaultBranch=main", *argomenti]
    return subprocess.run(comando, cwd=cartella, check=True, capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        radice = Path(temporanea.name).resolve()
        self.origine, self.casa, self.registri = radice / "origine", radice / "casa", radice / "registri"
        self.origine.mkdir()
        self.registri.mkdir()
        git(self.origine, "init", "-q")
        self.pubblica("requirements.txt", "uno==1\n")
        git(radice, "clone", "-q", str(self.origine), str(self.casa))
        self.mandati: list[str] = []
        self.pip: list[list[str]] = []
        self.pip_riesce = True
        self.accesi: set[str] = set()

    def pubblica(self, nome: str, testo: str) -> str:
        (self.origine / nome).write_text(testo, encoding="utf-8")
        git(self.origine, "add", "-A")
        git(self.origine, "commit", "-qm", f"cambia {nome}")
        return git(self.origine, "rev-parse", "HEAD")

    def esegui(self, comando, **_):
        if "pip" in comando:
            self.pip.append(comando)
            return SimpleNamespace(returncode=0 if self.pip_riesce else 1, stdout="")
        if comando[0] == "systemctl":
            return SimpleNamespace(returncode=0 if comando[-1] in self.accesi else 3, stdout="")
        raise FileNotFoundError(comando[0])

    def invia(self, _titolo, testo):
        self.mandati.append(testo)
        return True

    def giro(self, adesso: float = ORA, n8n: bool = False) -> list[str]:
        return ac.giro(self.casa, self.registri, self.esegui, adesso, "systemd", self.invia, lambda: n8n)

    def dov_e(self) -> str:
        return git(self.casa, "rev-parse", "HEAD")

    def stato(self) -> dict:
        return json.loads((self.registri / ac.STATO).read_text(encoding="utf-8"))


class CasaFerma(Base):
    """O45: con «Ferma tutto» il codice non si muove, ma le chiavi si cercano lo stesso."""

    def test_non_prende_niente_e_controlla_lo_stesso(self):
        prima = self.dov_e()
        nuova = self.pubblica("a.txt", "a\n")
        (self.casa / "runs").mkdir(exist_ok=True)
        interruttore = self.casa / "runs" / "ferma-tutto.txt"
        interruttore.write_text("spento\n", encoding="utf-8")
        with mock.patch.object(ac, "chiavi_in_casa", return_value=(["x.env"], {})):
            rosse = self.giro()
        self.assertEqual((self.dov_e(), len(rosse)), (prima, 1))
        self.assertIn("senza chiavi", rosse[0])
        interruttore.write_text("acceso\n", encoding="utf-8")
        self.giro()
        self.assertEqual(self.dov_e(), nuova)


class Codice(Base):
    def test_copia_pulita_e_main_avanti_la_copia_avanza(self):
        nuova = self.pubblica("a.txt", "a\n")
        self.assertEqual(self.giro(), [])
        self.assertEqual(self.dov_e(), nuova)
        self.assertEqual((self.stato()["testa"], self.stato()["allineato"]), (nuova, ORA))
        self.assertEqual(self.mandati, [])

    def test_vale_anche_sul_ramo_della_cartella_condivisa(self):
        git(self.casa, "switch", "-qc", "cartella-condivisa")
        nuova = self.pubblica("a.txt", "a\n")
        self.assertEqual(self.giro(), [])
        self.assertEqual(self.dov_e(), nuova)

    def test_va_solo_in_avanti_anche_se_git_e_regolato_per_fare_unioni(self):
        git(self.casa, "config", "merge.ff", "false")
        nuova = self.pubblica("a.txt", "a\n")
        with mock.patch.object(ac.workspace, "lancia_git", wraps=ac.workspace.lancia_git) as lancia:
            self.assertEqual(self.giro(), [])
        self.assertEqual(self.dov_e(), nuova)
        unioni = [chiamata.args[1:] for chiamata in lancia.call_args_list if "merge" in chiamata.args]
        self.assertEqual(unioni, [("merge", "--ff-only", "--quiet", nuova)])  # proprio quella controllata (O53)

    def test_copia_sporca_resta_com_e_e_parte_un_avviso(self):
        prima = self.dov_e()
        self.pubblica("a.txt", "a\n")
        (self.casa / "requirements.txt").write_text("mio\n", encoding="utf-8")
        self.assertIn("modifiche non salvate", self.giro()[0])
        self.assertEqual(self.dov_e(), prima)
        self.assertEqual((self.casa / "requirements.txt").read_text(encoding="utf-8"), "mio\n")
        self.giro(ORA + 600)
        self.assertEqual(len(self.mandati), 1)  # una volta sola
        self.assertEqual(self.stato()["dal"], ORA)
        self.assertNotIn("allineato", self.stato())

    def test_storia_riscritta_resta_com_e_e_parte_un_avviso(self):
        self.pubblica("a.txt", "a\n")
        self.giro()
        prima = self.dov_e()
        git(self.origine, "commit", "-q", "--amend", "-m", "riscritto")
        self.assertIn("la storia di main", self.giro()[0])
        self.assertEqual(self.dov_e(), prima)
        self.assertEqual(len(self.mandati), 1)

    def test_su_un_altro_ramo_non_si_tocca(self):
        git(self.casa, "switch", "-qc", "prova")
        prima = self.dov_e()
        self.pubblica("a.txt", "a\n")
        self.assertIn("«prova»", self.giro()[0])
        self.assertEqual(self.dov_e(), prima)

    def test_un_file_non_salvato_al_posto_di_uno_nuovo_non_si_perde(self):
        self.pubblica("a.txt", "di main\n")
        (self.casa / "a.txt").write_text("mio\n", encoding="utf-8")
        self.assertIn("andare avanti", self.giro()[0])
        self.assertEqual((self.casa / "a.txt").read_text(encoding="utf-8"), "mio\n")

    def test_la_rete_giu_si_dice_solo_dopo_un_ora(self):
        self.origine.rename(self.origine.with_name("via"))
        self.assertIn("GitHub", self.giro()[0])
        self.assertEqual(self.mandati, [])
        self.giro(ORA + 3601)
        self.assertEqual(len(self.mandati), 1)
        self.origine.with_name("via").rename(self.origine)
        self.assertEqual(self.giro(ORA + 3700), [])
        self.assertIsNone(self.stato()["dal"])

    def test_git_che_non_risponde(self):
        with mock.patch.object(ac.workspace, "lancia_git", side_effect=subprocess.TimeoutExpired("git", 1)):
            self.assertIn("git non risponde", self.giro()[0])


class Librerie(Base):
    def test_si_rifanno_solo_quando_l_elenco_cambia(self):
        self.giro()
        self.giro()
        self.assertEqual(len(self.pip), 1)
        self.pubblica("a.txt", "a\n")
        self.giro()
        self.assertEqual(len(self.pip), 1)
        self.pubblica("requirements.txt", "uno==2\n")
        self.giro()
        self.assertEqual(len(self.pip), 2)
        self.assertEqual(self.pip[1][0], str(self.casa / ".venv" / "bin" / "python"))
        self.assertEqual(self.pip[1][-1], str(self.casa / "requirements.txt"))

    def test_se_non_riesce_riprova_al_giro_dopo(self):
        self.pip_riesce = False
        self.assertIn("librerie", self.giro()[0])
        self.pip_riesce = True
        self.assertEqual(self.giro(), [])
        self.assertEqual(len(self.pip), 2)

    def test_senza_pip_o_senza_elenco(self):
        with self.assertRaises(ac.Fermo):
            ac.aggiorna_librerie(self.casa, None, mock.Mock(side_effect=OSError))
        self.assertEqual(ac.aggiorna_librerie(self.registri, "", self.esegui), "")


class Dorme(Base):
    def test_un_servizio_della_casa_acceso_e_rosso(self):
        self.accesi = {"ai-software-house-pulizia.timer"}
        righe = self.giro(n8n=True)
        self.assertEqual(self.stato()["accesi"], ["ai-software-house-pulizia.timer", "n8n"])
        self.assertIn("deve dormire", righe[0])
        self.assertEqual(self.mandati, righe)

    def test_il_servizio_che_allinea_non_conta(self):
        self.accesi = {"ai-software-house-allinea.timer"}
        self.assertEqual(self.giro(), [])

    def test_senza_systemd_non_si_chiede(self):
        self.assertEqual(ac.accesi("nessuno", self.esegui, lambda: False), [])
        self.assertEqual(ac.accesi("systemd", mock.Mock(side_effect=OSError), lambda: False), [])

    def test_con_il_testimone_qui_la_casa_puo_stare_accesa(self):
        (self.casa / "runs").mkdir()
        (self.casa / "runs" / ac.TESTIMONE).write_text("linux\n", encoding="utf-8")
        self.accesi = {"ai-software-house-pulizia.timer"}
        self.assertEqual(self.giro(), [])
        (self.casa / "runs" / ac.TESTIMONE).write_text("boh", encoding="utf-8")
        self.assertEqual(ac.chi_lavora(self.casa), "mac")

    def test_n8n_si_riconosce_dalla_porta(self):
        with mock.patch.object(socket, "create_connection") as collega:
            self.assertTrue(ac._n8n_risponde())
        self.assertEqual(collega.call_args.args, (("127.0.0.1", 5678),))
        with mock.patch.object(socket, "create_connection", side_effect=OSError):
            self.assertFalse(ac._n8n_risponde())


class SenzaChiavi(Base):
    def file(self, nome: str, testo: str) -> Path:
        file = self.casa / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")
        return file

    def test_un_nome_o_un_contenuto_da_chiave_e_rosso_senza_mostrarla(self):
        self.file("runs/giro/registro.log", f"ecco {FINTA}\n")
        self.file("runs/giro/pulito.log", "niente\n")
        self.file("runs/copia.pem", "x")
        righe = self.giro()
        self.assertEqual(self.stato()["chiavi"], ["runs/copia.pem", "runs/giro/registro.log"])
        self.assertIn("senza chiavi", righe[0])
        self.assertNotIn(FINTA, "".join(righe + self.mandati))
        self.assertNotIn(FINTA, (self.registri / ac.STATO).read_text(encoding="utf-8"))

    def test_un_file_gia_guardato_non_si_rilegge(self):
        self.file("runs/a.log", "niente\n")
        sporco = self.file("runs/b.log", FINTA)
        self.giro()
        with mock.patch.object(ac, "_con_una_chiave", return_value=False) as guarda:
            self.giro()
        self.assertEqual([chiamata.args[1] for chiamata in guarda.call_args_list], ["runs/b.log"])
        sporco.write_text("pulito", encoding="utf-8")
        self.assertEqual(self.giro(), [])

    def test_una_finta_gia_vista_da_titolare_non_conta(self):
        self.file("runs/a.log", FINTA)
        self.file(f"runs/{ac.VISTI}", f"{ac.cerca_chiavi.impronta(FINTA)} token-github 2026-12-27\n\n")
        self.assertEqual(self.giro(), [])

    def test_il_codice_del_progetto_si_guarda_solo_dal_nome(self):
        self.file("tests/finta.py", FINTA)
        self.file("work/tema/chiave.key", "x")
        (self.casa / "runs").mkdir()
        os.symlink(self.casa / "tests" / "finta.py", self.casa / "runs" / "rimando")
        self.giro()
        self.assertEqual(self.stato()["chiavi"], ["work/tema/chiave.key"])

    def test_un_file_che_non_si_legge_o_sparisce_non_rompe_il_giro(self):
        self.file("runs/a.log", "a")
        with mock.patch.object(Path, "read_bytes", side_effect=OSError):
            self.assertFalse(ac._con_una_chiave(self.casa / "runs/a.log", "runs/a.log", set()))
        with mock.patch.object(Path, "lstat", side_effect=OSError):
            self.assertEqual(ac.chiavi_in_casa(self.casa), ([], {}))


class Avvisi(Base):
    def test_un_programma_vecchio_si_dice_una_volta(self):
        with mock.patch.object(ac.programmi_voluti, "vecchi", return_value=["Node.js è vecchio"]):
            self.assertEqual(self.giro(), [])
            self.giro()
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("Non lo aggiorno da solo", self.mandati[0])

    def test_l_allarme_dei_giri_pubblici_arriva_allo_stato_che_legge_il_mac(self):
        frase = "un estraneo ha scritto nella copia pubblica"
        rosse = ac.giro(self.casa, self.registri, self.esegui, ORA, "systemd", self.invia, lambda: False, lambda: frase)
        self.assertEqual(rosse, [f"Giri pubblici: {frase}."])
        self.assertIn(frase, self.stato()["programmi"])
        self.assertEqual(self.mandati, rosse)
        self.assertEqual(self.giro(), [])  # passato l'allarme lo stato torna pulito
        self.assertNotIn(frase, self.stato()["programmi"])

    def test_l_allarme_chiede_a_chi_manda_i_giri(self):
        from tools import giri_da_oracle as gdo
        self.assertIsNone(ac._allarme_dell_aiutante())  # dentro le prove non parla con GitHub
        with mock.patch.object(ac.notifica_mac, "sotto_prova", return_value=False):
            for risposta, atteso in (("guaio", "guaio"), (None, None), (gdo.ReteMuta("muta"), None), (gdo.NonPronto("rotto"), "rotto")):
                finta = mock.Mock(side_effect=risposta) if isinstance(risposta, Exception) else mock.Mock(return_value=risposta)
                with self.subTest(risposta=risposta), mock.patch.object(gdo, "sorveglia", finta):
                    self.assertEqual(ac._allarme_dell_aiutante(), atteso)

    def test_di_base_l_avviso_va_dove_il_computer_puo(self):
        with mock.patch.object(ac.notifica_mac, "manda_ovunque", return_value="nessuno") as manda:
            self.assertFalse(ac.avvisa("c", "testo", self.registri))
            manda.return_value = "telegram"
            self.assertTrue(ac.avvisa("c", "testo", self.registri))

    def test_un_foglio_rovinato_vale_vuoto(self):
        for testo in ("{", "[1]"):
            (self.registri / ac.STATO).write_text(testo, encoding="utf-8")
            self.assertEqual(ac.leggi_json(self.registri / ac.STATO), {})

    def test_dalla_riga_di_comando(self):
        for righe, codice, testo in (([], 0, "allineata a main"), (["Rosso."], 1, "Rosso.")):
            uscita = io.StringIO()
            with mock.patch.object(ac, "giro", return_value=righe), contextlib.redirect_stdout(uscita):
                self.assertEqual(ac.main(), codice)
            self.assertIn(testo, uscita.getvalue())

    def test_avvio_come_programma(self):
        """Il modulo vero, ma git, la rete e la cartella della casa sono finti: non tocca e non legge il progetto."""
        uscita = io.StringIO()
        with mock.patch.object(ac.workspace, "lancia_git", side_effect=OSError), \
                mock.patch.object(sistema, "cartella_registri", return_value=self.registri), \
                mock.patch.object(sistema, "gestore_servizi", return_value="nessuno"), \
                mock.patch.object(socket, "create_connection", side_effect=OSError), \
                mock.patch.object(ac.programmi_voluti, "vecchi", return_value=[]), mock.patch.object(os, "walk", return_value=[]), \
                mock.patch.object(ac.notifica_esito, "manda_una_volta", return_value=True), \
                mock.patch.dict(sys.modules), contextlib.redirect_stdout(uscita), self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.allinea_copia")
            runpy.run_module("tools.allinea_copia", run_name="__main__")
        self.assertEqual(fine.exception.code, 1)
        self.assertIn("git non risponde", uscita.getvalue())

    def test_la_testa_di_main_conosciuta(self):
        self.assertEqual(ac.testa_di_main(self.casa), self.dov_e())


class Servizio(unittest.TestCase):
    def test_il_servizio_del_clone_e_a_parte(self):
        self.assertNotIn(servizi_elenco.ALLINEA, servizi_elenco.SERVIZI)
        file = servizi_elenco.testo_systemd(servizi_elenco.ALLINEA, Path("/casa"), Path("/r"))
        self.assertIn("OnUnitActiveSec=10min", file["ai-software-house-allinea.timer"])
        self.assertIn('"/casa/.venv/bin/python" "-m" "tools.allinea_copia"', file["ai-software-house-allinea.service"])
        self.assertIn(f'PATH={Path.home()}/.local/bin:', file["ai-software-house-allinea.service"])

    def test_scrivi_e_nomi_solo_quello(self):
        with tempfile.TemporaryDirectory() as temporanea, mock.patch.object(Path, "home", return_value=Path(temporanea).resolve()), \
                mock.patch.object(sistema, "cartella_registri", return_value=Path("/r")):
            uscita = io.StringIO()
            with contextlib.redirect_stdout(uscita):
                self.assertEqual(servizi_elenco.main(["scrivi", "systemd", "/casa", "clone"]), 0)
                self.assertEqual(servizi_elenco.main(["nomi", "systemd", "clone"]), 0)
            cartella = Path(temporanea).resolve() / ".config/systemd/user"
            self.assertEqual(sorted(f.name for f in cartella.iterdir()),
                             ["ai-software-house-allinea.service", "ai-software-house-allinea.timer"])
            self.assertEqual(len(set(uscita.getvalue().splitlines())), 1)


if __name__ == "__main__":
    unittest.main()
