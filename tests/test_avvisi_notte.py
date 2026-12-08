"""C68: l'avviso notturno «prove sulle prove» arriva dal canale giusto, in tre righe, solo quando serve."""
import datetime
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

    def test_prove_mancanti_o_gia_rosse(self):
        uno = self.righe({"deboli": ["tools/a.py"], "moduli": {"tools/a.py": esito(prove=0)}})
        self.assertEqual(uno[1], "Perché: per quel pezzo le prove mancano o sono già rosse")
        due = self.righe({"deboli": ["tools/a.py", "tools/b.py"], "moduli": {}})
        self.assertEqual(due[1], "Perché: per quei pezzi le prove mancano o sono già rosse")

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


if __name__ == "__main__":
    unittest.main()
