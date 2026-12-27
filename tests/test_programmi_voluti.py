"""O20: i programmi voluti sui due computer. Nessun programma vero viene chiamato."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import programmi_voluti as pv

VERSIONI = {"Node.js": (("node", "--version"), "24.24.0"), "gh (GitHub)": (("gh", "--version"), "2.108.0")}


def risponde(**uscite):
    """Un `esegui` finto: a ogni programma la sua uscita; chi non è nell'elenco non c'è."""
    def esegui(comando, **_):
        chiave = "_".join(comando[:3]).replace("-", "").replace("__", "_") if comando[0] == "brew" else Path(comando[0]).name
        if chiave not in uscite:
            raise FileNotFoundError(comando[0])
        return SimpleNamespace(returncode=0, stdout=uscite[chiave])
    return esegui


class Vecchi(unittest.TestCase):
    def test_un_programma_piu_vecchio_dell_elenco_lo_dice(self):
        righe = pv.vecchi(risponde(node="v24.18.0\n", gh="gh version 2.108.0 (2026-12-01)\n"), VERSIONI)
        self.assertEqual(righe, ["Node.js è vecchio: qui c'è 24.18.0, serve almeno 24.24.0"])

    def test_il_numero_si_trova_in_mezzo_alle_parole(self):
        for testo, atteso in (("gh 2 version 2.108.0 (2026-12-16)", (2, 108, 0)), ("fine. v24.24.0.", (24, 24, 0)), ("1..2", ()), ("", ())):
            self.assertEqual(pv._numeri(testo), atteso, testo)

    def test_uguale_o_piu_nuovo_va_bene_e_i_numeri_non_sono_parole(self):
        self.assertEqual(pv.vecchi(risponde(node="v24.100.1", gh="gh version 3.0.0"), VERSIONI), [])

    def test_chi_manca_o_non_risponde_non_conta(self):
        self.assertEqual(pv.vecchi(risponde(node="boh"), VERSIONI), [])
        rotto = lambda *_a, **_k: SimpleNamespace(returncode=1, stdout="v1.0")  # noqa: E731
        self.assertEqual(pv.vecchi(rotto, VERSIONI), [])

    def test_l_elenco_vero_ha_i_quattro_programmi_dell_ordine(self):
        self.assertEqual(sorted(pv.VERSIONI), ["Claude", "Node.js", "Python", "gh (GitHub)"])
        for _, voluta in pv.VERSIONI.values():
            self.assertTrue(pv._numeri(voluta))


class Sconosciuti(unittest.TestCase):
    BREW = {"brew_leaves_installedonrequest": "gh\nnuovo-programma\n", "brew_list_cask": "macfuse\n"}

    def test_sul_mac_dice_i_programmi_mai_studiati(self):
        npm = json.dumps({"dependencies": {"npm": {}, "altro-attrezzo": {}}})
        righe = pv.avvisi("mac", risponde(npm=npm, **self.BREW), lambda: ["a-mano"])
        self.assertEqual(len(righe), 1)
        self.assertIn("a-mano, altro-attrezzo, nuovo-programma.", righe[0])
        self.assertNotIn("macfuse", righe[0])

    def test_su_linux_non_si_chiede(self):
        self.assertEqual(pv.avvisi("linux", risponde(**self.BREW), lambda: ["a-mano"]), [])

    def test_niente_di_nuovo_niente_avviso(self):
        self.assertEqual(pv.avvisi("mac", risponde(npm="non è json"), list), [])
        self.assertEqual(pv._di_npm("[]"), [])

    def test_ogni_programma_conosciuto_ha_un_verdetto_e_un_perche(self):
        for nome, (verdetto, perche) in pv.CONOSCIUTI.items():
            with self.subTest(nome=nome):
                self.assertIn(verdetto, (pv.UGUALE, pv.DIFFERENZA, pv.SOLO_MAC))
                self.assertTrue(perche)


class Librerie(unittest.TestCase):
    def test_a_mano_vuol_dire_fuori_dall_elenco_e_non_portata_da_altre(self):
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella) / "elenco.txt"
            foglio.write_text("# commento\nPrima_Libreria==1 \\\n    --hash=x\nseconda[extra]==2\n", encoding="utf-8")
            installate = {"prima-libreria": {"figlia"}, "seconda": set(), "figlia": set(), "pip": set(),
                          "playwright": {"greenlet"}, "greenlet": set()}
            self.assertEqual(pv.librerie_a_mano(foglio, installate), ["playwright"])
            self.assertEqual(pv.librerie_a_mano(Path(cartella) / "manca.txt", installate), [])

    def test_legge_quelle_vere(self):
        self.assertIsInstance(pv.librerie_a_mano(), list)
        self.assertTrue(pv._installate())


if __name__ == "__main__":
    unittest.main()
