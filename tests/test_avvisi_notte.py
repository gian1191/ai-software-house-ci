"""C68: l'avviso notturno «prove sulle prove» arriva dal canale giusto, in tre righe, solo quando serve."""
import contextlib
import datetime
import io
import json
import plistlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import mutazioni_critici as mc
from tools import notifica_cliccabile as nc
from tools import telegram_testi

COMANDO = ["osascript", "-e", 'display notification "ciao" with title "Casa"']
IERI, OGGI = datetime.date(2026, 12, 7), datetime.date(2026, 12, 8)
PROVA_JS = "tests.test_copertura_js.TestCoperturaJs.test_le_prove_javascript_passano"
CODICE = "def grande(a):\n    return a > 1\n"
PROVA = "import unittest\nfrom tools import calcolo\n\n\nclass T(unittest.TestCase):\n"
PROVA_VERDE = PROVA + "    def test_a(self):\n        self.assertTrue(calcolo.grande(2))\n        self.assertFalse(calcolo.grande(1))\n"
PROVA_ROSSA = PROVA + "    def test_a(self):\n        self.assertTrue(calcolo.grande(0))\n"
PROVA_LENTA = "import time\n" + PROVA + "    def test_a(self):\n        time.sleep(5)\n"


def esito(scoperte=0, vive=(), testi=(), righe_scoperte=None, prove=1, base_rossa=False):
    dati = {"provate": scoperte + len(vive), "scoperte": scoperte, "prove": prove, "base_rossa": base_rossa,
            "vive": [f"tools/a.py:{r}: «or» → «and»" for r in vive], "testi_vivi": list(testi)}
    if righe_scoperte is not None:
        dati["righe_scoperte"] = list(righe_scoperte)
    return dati


class CanaleTest(unittest.TestCase):
    def test_con_il_percorso_corto_trova_il_programma_nei_posti_fissi(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"PATH": "/usr/bin:/bin"}), \
                mock.patch("shutil.which", return_value=None):
            finto = Path(d) / "homebrew" / "terminal-notifier"
            finto.parent.mkdir()
            finto.write_text("#!/bin/sh\n", encoding="utf-8")
            finto.chmod(0o755)
            non_eseguibile = Path(d) / "altro"
            non_eseguibile.write_text("", encoding="utf-8")
            fissi = (str(Path(d) / "manca"), str(non_eseguibile), str(finto))
            comando = nc.sostituisci(COMANDO, Path(d) / "note", fissi=fissi)
            self.assertEqual(comando[0], str(finto))
            self.assertIsNone(nc.sostituisci(COMANDO, Path(d) / "note", fissi=fissi[:2]))

    def test_i_posti_fissi_sono_quelli_di_homebrew(self):
        self.assertEqual(nc.PERCORSI_FISSI, ("/opt/homebrew/bin/terminal-notifier", "/usr/local/bin/terminal-notifier"))

    def test_il_lavoro_notturno_ha_il_percorso_lungo(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(subprocess, "run"):
            percorso = mc.installa(Path(d) / "r", Path(d) / "casa")
            dati = plistlib.loads(percorso.read_bytes())
        self.assertEqual(dati["EnvironmentVariables"]["PATH"], "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")


class RimetteIlLavoroTest(unittest.TestCase):
    """Il Mac tiene in memoria il lavoro già caricato: se non lo si toglie prima, resta la versione vecchia."""

    def test_prima_toglie_il_lavoro_vecchio_poi_lo_rimette(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(subprocess, "run") as finto, \
                mock.patch.object(mc.os, "getuid", return_value=501):
            percorso = mc.installa(Path(d) / "r", Path(d) / "casa")
        comandi = [c.args[0] for c in finto.call_args_list]
        self.assertEqual(comandi, [["launchctl", "bootout", f"gui/501/{mc.ETICHETTA}"],
                                   ["launchctl", "bootstrap", "gui/501", str(percorso)]])
        # togliere un lavoro che non c'è non è un errore; non riuscire a rimetterlo sì
        self.assertEqual([c.kwargs["check"] for c in finto.call_args_list], [False, True])

    def test_se_il_mac_non_lo_carica_non_dice_installato(self):
        def lancia(comando, **_):
            if comando[1] == "bootstrap":
                raise subprocess.CalledProcessError(5, comando)
            return mock.DEFAULT

        scritto = io.StringIO()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(subprocess, "run", side_effect=lancia), \
                mock.patch.object(Path, "home", return_value=Path(d)), contextlib.redirect_stdout(scritto):
            self.assertEqual(mc.main(["--installa"]), 1)
        self.assertTrue(scritto.getvalue().startswith("NON installato"))
        self.assertNotIn("Installato:", scritto.getvalue())


class AvvisoTest(unittest.TestCase):
    def avvisi(self, risultato):
        with mock.patch.object(mc.notifica_esito, "manda") as manda:
            mc.avvisa(risultato)
        return manda.call_args_list

    def righe(self, risultato):
        (chiamata,) = self.avvisi(risultato)
        titolo, resto = telegram_testi.semplifica(*chiamata.args)
        self.assertFalse(telegram_testi.e_di_prova(titolo))
        return [titolo, *resto.split("\n")]

    def test_un_pezzo(self):
        righe = self.righe({"deboli": ["tools/ramo_base.py"], "moduli": {"tools/ramo_base.py": esito(vive=(18, 18, 18))}})
        self.assertEqual(righe, ["Prove da rinforzare: ramo_base",
                                 "Perché: stanotte ho cambiato apposta 1 riga e le prove non se ne sono accorte",
                                 "Tu: niente, l'elenco è in runs/mutazioni-critici.json"])

    def test_due_pezzi(self):
        righe = self.righe({"deboli": ["tools/ramo_base.py", "tools/promuovi.py"],
                            "moduli": {"tools/ramo_base.py": esito(vive=(18,)), "tools/promuovi.py": esito(vive=(33, 89))}})
        self.assertEqual(righe[0], "Prove da rinforzare: ramo_base, promuovi")
        self.assertIn("3 righe", righe[1])

    def test_prove_mancanti(self):
        uno = self.righe({"deboli": ["tools/a.py"], "moduli": {"tools/a.py": esito(prove=0)}})
        self.assertEqual(uno[1], "Perché: per quel pezzo le prove mancano")
        due = self.righe({"deboli": ["tools/a.py", "tools/b.py"], "moduli": {}})
        self.assertEqual(due[1], "Perché: per quei pezzi le prove mancano")

    def test_le_prove_che_non_passano_gia_prima_hanno_il_loro_avviso(self):
        rossa = esito(base_rossa=True) | {"base_motivo": "rosse", "base_prove": [PROVA_JS, "tests.t.T.test_b"]}
        righe = self.righe({"deboli": ["tools/land_checks.py"], "moduli": {"tools/land_checks.py": rossa}})
        self.assertEqual(righe, ["Le prove di land_checks non passano di notte: test_le_prove_javascript_passano",
                                 "Perché: stanotte erano rosse già prima dei miei cambi",
                                 "Tu: niente, l'elenco è in runs/mutazioni-critici.json"])

    def test_le_prove_lente_lo_dicono(self):
        lenta = esito(base_rossa=True) | {"base_motivo": "lente", "base_prove": []}
        righe = self.righe({"deboli": ["tools/a.py", "tools/b.py"], "moduli": {"tools/a.py": lenta, "tools/b.py": lenta}})
        self.assertEqual(righe[:2], ["Le prove di a, b non passano di notte", "Perché: stanotte ci hanno messo troppo tempo"])

    def test_un_rapporto_senza_il_motivo_parla_di_prove_rosse(self):
        righe = self.righe({"deboli": ["tools/a.py"], "moduli": {"tools/a.py": esito(base_rossa=True)}})
        self.assertEqual(righe[:2], ["Le prove di a non passano di notte", "Perché: stanotte erano rosse già prima dei miei cambi"])

    def test_due_guai_diversi_due_avvisi(self):
        rossa = esito(base_rossa=True) | {"base_motivo": "rosse", "base_prove": [PROVA_JS]}
        chiamate = self.avvisi({"deboli": ["tools/a.py", "tools/b.py"],
                                "moduli": {"tools/a.py": rossa, "tools/b.py": esito(vive=(3,))}})
        primi = [c.args[1].split("\n")[0] for c in chiamate]
        self.assertEqual(primi, ["Le prove di a non passano di notte: test_le_prove_javascript_passano",
                                 "Prove da rinforzare: b"])

    def test_niente_di_debole_niente_avviso(self):
        self.assertEqual(self.avvisi({"deboli": [], "moduli": {}}), [])


class RegolaTest(unittest.TestCase):
    def test_tre_cambi_sulla_stessa_riga_contano_uno(self):
        stessa = esito(scoperte=3, vive=(18, 18, 18))
        self.assertFalse(mc.sotto_soglia(stessa))  # 3 righe scoperte su 4
        self.assertTrue(mc.sotto_soglia(esito(scoperte=3, vive=(18, 19, 20))))

    def test_anche_le_righe_scoperte_contano_una_volta(self):
        self.assertTrue(mc.sotto_soglia(esito(scoperte=4, vive=(1, 2), righe_scoperte=(5, 5, 5, 5))))
        self.assertFalse(mc.sotto_soglia(esito(scoperte=2, vive=(1,), righe_scoperte=(5, 6))))

    def test_una_notte_sola_no_due_notti_si(self):
        basso = esito(vive=(1,), testi=("1: a or b",))
        altro = esito(vive=(2,), testi=("2: c or d",))
        self.assertFalse(mc.debole(basso, None))
        self.assertFalse(mc.debole(basso, esito(scoperte=5)))
        self.assertTrue(mc.debole(basso, altro))

    def test_la_stessa_riga_due_notti(self):
        buono = esito(scoperte=9, vive=(1,), testi=("1: a or b",))
        self.assertTrue(mc.debole(buono, buono))
        self.assertFalse(mc.debole(buono, esito(scoperte=9, vive=(2,), testi=("2: c",))))

    def test_le_opzioni_dei_comandi_non_si_scelgono(self):
        codice = ('def f(muto=False):\n    è = run(x, check=False, capture_output=True, text=True, timeout=a or 5)\n'
                  '    run(x, cwd=c or d, check=ok == 1)\n    check = True\n')
        trovati = [(m.riga, m.prima) for m in mc.punti(codice, "m.py")]
        self.assertEqual(trovati, [(1, "False"), (3, "or"), (4, "True")])

    def test_codice_che_non_si_legge_non_ha_opzioni_da_saltare(self):
        self.assertEqual([m.prima for m in mc.punti("x = = a == b\n", "m.py")], ["=="])

    def test_il_rapporto_dell_8_dicembre_non_accusa_ramo_base(self):
        notte = {"provate": 7, "scoperte": 3, "prove": 20, "base_rossa": False,
                 "vive": ["tools/ramo_base.py:18: «True» → «False»", "tools/ramo_base.py:53: «False» → «True»",
                          "tools/ramo_base.py:18: «False» → «True»", "tools/ramo_base.py:18: «or» → «and»"]}
        self.assertFalse(mc.sotto_soglia(notte))
        self.assertFalse(mc.debole(notte, notte))  # il rapporto vecchio non ha il testo delle righe


class DueNottiTest(unittest.TestCase):
    def giro(self, rapporto, giorno, oggi):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(mc, "prova_modulo", return_value=oggi):
            radice = Path(d) / "r"
            (radice / "tools").mkdir(parents=True)
            (radice / "tools" / "a.py").write_text("x = 1\n", encoding="utf-8")
            return mc.giro(radice, giorno, ("tools/a.py",), rapporto)

    def test_il_rapporto_ricorda_la_notte_prima(self):
        basso = esito(vive=(1,), testi=("1: x",))
        with tempfile.TemporaryDirectory() as d:
            rapporto = Path(d) / "r.json"
            self.assertEqual(self.giro(rapporto, IERI, basso)["deboli"], [])
            self.assertEqual(self.giro(rapporto, OGGI, basso)["deboli"], ["tools/a.py"])
            # rilanciato lo stesso giorno: si confronta ancora con ieri, non con sé stesso
            secondo = self.giro(rapporto, OGGI, basso)
            self.assertEqual(secondo["deboli"], ["tools/a.py"])
            self.assertEqual(json.loads(rapporto.read_text(encoding="utf-8"))["prima"], {"tools/a.py": basso})
            self.assertNotIn("prima", secondo["prima"])

    def test_lo_stesso_giorno_non_fa_due_notti(self):
        with tempfile.TemporaryDirectory() as d:
            rapporto = Path(d) / "r.json"
            self.giro(rapporto, OGGI, esito(vive=(1,)))
            self.assertEqual(self.giro(rapporto, OGGI, esito(vive=(1,)))["deboli"], [])

    def test_un_rapporto_vecchio_o_rotto_non_conta(self):
        with tempfile.TemporaryDirectory() as d:
            rapporto = Path(d) / "r.json"
            for testo in ("{rotto", "[]", json.dumps({"giorno": "2026-12-01", "moduli": {"tools/a.py": esito(vive=(1,))}})):
                rapporto.write_text(testo, encoding="utf-8")
                self.assertEqual(self.giro(rapporto, OGGI, esito(vive=(1,)))["deboli"], [])


def setUpModule():
    # K46: le prove della notte girano nel recinto; dove manca (Linux, fino a O05) lascia passare il comando
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


class BaseRossaTest(unittest.TestCase):
    """C68 (aggiunta del 10/12): se le prove di un pezzo non passano già prima dei cambi, il rapporto dice perché."""

    def esito(self, prova, **kw):
        with tempfile.TemporaryDirectory() as d:
            radice = Path(d) / "r"
            (radice / "tools").mkdir(parents=True)
            (radice / "tests").mkdir()
            (radice / "tools" / "calcolo.py").write_text(CODICE, encoding="utf-8")
            (radice / "tests" / "test_calcolo.py").write_text(prova, encoding="utf-8")
            return mc.prova_modulo(radice, "tools/calcolo.py", OGGI, 4, **kw)

    def test_una_prova_che_fallisce(self):
        e = self.esito(PROVA_ROSSA)
        self.assertTrue(e["base_rossa"])
        self.assertEqual((e["base_motivo"], e["base_prove"]), ("rosse", ["tests.test_calcolo.T.test_a"]))
        self.assertEqual(e["provate"], 0)

    def test_una_prova_che_dura_troppo(self):
        e = self.esito(PROVA_LENTA, limite_base=0.5)
        self.assertTrue(e["base_rossa"])
        self.assertEqual((e["base_motivo"], e["base_prove"]), ("lente", []))

    def test_le_prove_verdi_non_hanno_un_motivo(self):
        e = self.esito(PROVA_VERDE)
        self.assertEqual((e["base_rossa"], e["base_motivo"], e["base_prove"]), (False, "", []))
        self.assertGreater(e["provate"], 0)

    def test_i_nomi_vengono_dalle_righe_di_unittest(self):
        uscita = ("FAIL: test_a (tests.test_x.T.test_a)\nuna riga qualunque\nERROR: test_b (tests.test_x.T.test_b)\n"
                  "FAIL: test_vecchio (tests.test_x.T)\nFAIL: test_a (tests.test_x.T.test_a) (i=1)\n"
                  "  FAIL: rientrata (non.conta)\n")
        self.assertEqual(mc.prove_cadute(uscita),
                         ["tests.test_x.T.test_a", "tests.test_x.T.test_b", "tests.test_x.T.test_vecchio"])

    def test_al_massimo_cinque_nomi(self):
        uscita = "".join(f"ERROR: test_{n} (tests.test_x.T.test_{n})\n" for n in range(8))
        self.assertEqual(mc.prove_cadute(uscita), [f"tests.test_x.T.test_{n}" for n in range(5)])

    def test_il_riassunto_a_schermo_dice_il_motivo(self):
        self.assertEqual(mc.base_in_parole(esito()), "")
        rossa = esito(base_rossa=True) | {"base_motivo": "rosse", "base_prove": [PROVA_JS]}
        self.assertEqual(mc.base_in_parole(rossa), f"  (prove rosse già prima dei cambi: {PROVA_JS})")
        lenta = esito(base_rossa=True) | {"base_motivo": "lente", "base_prove": []}
        self.assertEqual(mc.base_in_parole(lenta), "  (prove lente già prima dei cambi)")
        self.assertEqual(mc.base_in_parole(esito(base_rossa=True)), "  (prove rosse o lente già prima dei cambi)")

    def test_il_percorso_del_lavoro_notturno_trova_anche_node(self):
        self.assertIn("/usr/local/bin", mc.PERCORSO.split(":"))  # sul Mac `node` sta lì


if __name__ == "__main__":
    unittest.main()
