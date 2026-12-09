"""Scelta delle prove per land e promozione (tools/prove_senza_suite.py): mai la suite intera."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import prove_senza_suite as ps


class Scegli(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.wt = Path(cartella.name)
        for nome in ("tools/alfa.py", "tools/solo.py", "tools/avvia.sh", "elenco.txt", "x.plist", "tools/__init__.py"):
            self.scrivi(nome, "")
        self.scrivi("tests/test_alfa.py", "from tools import alfa\n")
        self.scrivi("tests/test_script.py", 'S = "tools/avvia.sh"\n')
        self.scrivi("tests/test_regola.py", "# prova-di-regola\n")

    def scrivi(self, nome, testo):
        file = self.wt / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo)

    def test_ogni_file_porta_le_sue_prove_e_i_controlli_rapidi(self):
        s = ps.scegli(self.wt, ["tools/alfa.py", "tools/avvia.sh", "tools/__init__.py", "n.md"])
        self.assertEqual(s.moduli, ["test_alfa", "test_regola", "test_script"])
        self.assertEqual((s.bloccanti, s.senza_prove, s.motivo_blocco()), ([], [], None))

    def test_pacchetto_non_vuoto_e_nome_senza_estensione(self):
        self.scrivi("alfa/__init__.py", "X = 1\n")
        self.scrivi("com.casa.fila.plist", "")
        self.scrivi("tests/test_servizio.py", 'ETICHETTA = "com.casa.fila"\n')
        s = ps.scegli(self.wt, ["alfa/__init__.py", "com.casa.fila.plist"])
        self.assertEqual(s.moduli, ["test_alfa", "test_regola", "test_servizio"])
        self.assertEqual((s.bloccanti, s.senza_prove), ([], []))

    def test_file_non_python_senza_prove_si_segnala_soltanto(self):
        s = ps.scegli(self.wt, ["elenco.txt", "x.plist", "tools/tolto.py"])
        self.assertEqual(s.moduli, ["test_regola"])
        self.assertEqual(s.senza_prove, ["elenco.txt", "x.plist", "tools/tolto.py"])
        self.assertIsNone(s.motivo_blocco())
        self.assertIn("Senza prove", "\n".join(s.righe()))

    def test_python_senza_prove_ferma_e_lo_dice(self):
        s = ps.scegli(self.wt, ["tools/solo.py", "tools/alfa.py"])
        self.assertEqual(s.bloccanti, ["tools/solo.py"])
        self.assertIn("tools/solo.py", s.motivo_blocco())
        self.assertTrue(s.righe()[-1].startswith("ATTENZIONE"))

    def test_oltre_il_limite_parte_solo_una_parte(self):
        for i in range(ps.MASSIMO + 5):
            self.scrivi(f"tests/test_m{i:03}.py", "from tools import alfa\n")
        s = ps.scegli(self.wt, ["tools/alfa.py", "tools/avvia.sh", "tests/test_alfa.py"])
        self.assertEqual(len(s.moduli), ps.MASSIMO + 1)  # più il controllo rapido
        self.assertTrue({"test_alfa", "test_script", "test_regola"} <= set(s.moduli))
        self.assertGreater(s.tagliate, 0)
        self.assertIn("lasciate al progetto pubblico", "\n".join(s.righe()))


class ProveDeiVicini(unittest.TestCase):
    """Se cambia un pezzo, partono anche le prove dei moduli che lo importano."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.wt = Path(cartella.name)
        self.scrivi("tools/__init__.py", "")
        self.scrivi("tools/base.py", "X = 1\n")
        self.scrivi("tools/usa_base.py", "from tools import base\n")
        self.scrivi("tools/usa_punto.py", "import tools.base as b\n")
        self.scrivi("tools/usa_da.py", "from tools.base import X\n")
        self.scrivi("tools/estraneo.py", "BASE = 'tools.base'\n")
        self.scrivi("tools/rotto.py", "def (:\n")
        self.scrivi("tools/hooks/comune.py", "")
        self.scrivi("tools/hooks/aggancio.py", "import comune\n")
        self.scrivi("tests/test_base.py", "from tools import base\n")
        for nome in ("usa_base", "usa_punto", "usa_da", "estraneo", "aggancio"):
            self.scrivi(f"tests/test_{nome}.py", f"from tools import {nome}\n")

    def scrivi(self, nome, testo):
        file = self.wt / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo)

    def test_chi_importa_il_file(self):
        self.assertEqual(ps.importatori(self.wt, "tools/base.py"),
                         ["tools/usa_base.py", "tools/usa_da.py", "tools/usa_punto.py"])
        self.assertEqual(ps.importatori(self.wt, "tools/hooks/comune.py"), ["tools/hooks/aggancio.py"])
        self.assertEqual(ps.importatori(self.wt, "tools/avvia.sh"), [])

    def test_partono_anche_le_prove_di_chi_lo_usa(self):
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(s.moduli, ["test_base", "test_usa_base", "test_usa_da", "test_usa_punto"])
        self.assertEqual(s.dai_vicini, ["test_usa_base", "test_usa_da", "test_usa_punto"])
        self.assertIn("Prove di chi lo usa (3)", "\n".join(s.righe()))

    def test_le_prove_dirette_hanno_la_precedenza(self):
        for i in range(ps.MASSIMO + 5):
            self.scrivi(f"tests/test_m{i:03}.py", "from tools import base\n")
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(len(s.moduli), ps.MASSIMO)
        self.assertEqual(s.dai_vicini, [])
        self.assertEqual(s.tagliate, 9)  # 6 dirette e 3 dei vicini lasciate a GitHub

    def test_init_e_main_che_importano_non_contano_come_vicini(self):
        self.scrivi("tools/__init__.py", "from tools import base\n")
        self.scrivi("tools/__main__.py", "import tools.base\n")
        self.scrivi("tests/test_qualunque.py", "from tools import estraneo  # tools, __main__\n")
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertNotIn("test_qualunque", s.moduli)
        self.assertEqual(s.dai_vicini, ["test_usa_base", "test_usa_da", "test_usa_punto"])

    def test_prima_la_prova_che_porta_il_nome_del_vicino(self):
        # Tante prove nominano per caso un vicino molto citato: la prova col suo nome passa davanti, a giro.
        for i in range(ps.MASSIMO):
            self.scrivi(f"tests/test_a{i:03}.py", "import tools.usa_da  # usa_base usa_punto\n")
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(len(s.moduli), ps.MASSIMO)
        self.assertTrue({"test_usa_base", "test_usa_da", "test_usa_punto"} <= set(s.dai_vicini))

    def test_un_file_che_non_si_legge_viene_saltato(self):
        (self.wt / "tools" / "rotto_link.py").symlink_to("/non/esiste")
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(s.dai_vicini, ["test_usa_base", "test_usa_da", "test_usa_punto"])
        self.assertEqual(s.illeggibili, ["tools/rotto_link.py"])
        self.assertIn("File saltati perché non si leggono: tools/rotto_link.py", "\n".join(s.righe()))

    def test_un_file_senza_prove_dirette_ferma_lo_stesso(self):
        self.scrivi("tools/solo.py", "")
        self.scrivi("tools/usa_solo.py", "from tools import solo\n")
        self.scrivi("tests/test_usa_solo.py", "from tools import usa_solo\n")
        s = ps.scegli(self.wt, ["tools/solo.py"])
        self.assertEqual(s.bloccanti, ["tools/solo.py"])
        self.assertEqual(s.dai_vicini, ["test_usa_solo"])


class PezziCentrali(unittest.TestCase):
    """Per i pezzi usati da tanti: la scelta mette davanti le prove che li usano davvero (ordine C42)."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.wt = Path(cartella.name)
        self.scrivi("tests/test_regola.py", "# prova-di-regola\n")

    def scrivi(self, nome, testo=""):
        file = self.wt / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo)

    def test_un_vicino_senza_prova_propria_porta_prima_chi_lo_importa(self):
        self.scrivi("tools/base.py", "X = 1\n")
        self.scrivi("tests/test_base.py", "from tools import base\n")
        self.scrivi("tools/vicino.py", "from tools import base\n")  # nessuna prova col suo nome
        for i in range(80):
            self.scrivi(f"tests/test_a{i:03}.py", "# cita vicino, ma non lo importa\n")
        for i in range(3):
            self.scrivi(f"tests/test_z{i}.py", "from tools import vicino\n")  # in fondo all'ordine alfabetico
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(s.dai_vicini[:3], ["test_z0", "test_z1", "test_z2"])
        self.assertEqual(s.dai_vicini[3:6], ["test_a000", "test_a001", "test_a002"])  # poi l'alfabeto
        self.assertEqual(len(s.dai_vicini), ps.MASSIMO - len(s.dirette))

    def test_fra_le_dirette_chi_importa_il_file_passa_davanti(self):
        self.scrivi("tools/base.py", "X = 1\n")
        for i in range(ps.MASSIMO + 10):
            self.scrivi(f"tests/test_a{i:03}.py", "# parla di base\n")
        self.scrivi("tests/test_zeta.py", "from tools import base\n")
        s = ps.scegli(self.wt, ["tools/base.py"])
        self.assertEqual(s.dirette[0], "test_zeta")
        self.assertEqual(len(s.dirette), ps.MASSIMO)

    def test_se_cambia_init_contano_i_moduli_che_importa_non_il_nome_della_cartella(self):
        self.scrivi("tools/__init__.py", "from tools import uno, due\n")
        self.scrivi("tools/uno.py")
        self.scrivi("tools/due.py")
        self.scrivi("tests/test_uno.py", "from tools import uno\n")
        self.scrivi("tests/test_due.py", "from tools import due\n")
        for i in range(100):
            self.scrivi(f"tests/test_t{i:03}.py", "# prove degli attrezzi: tools\n")
        s = ps.scegli(self.wt, ["tools/__init__.py"])
        self.assertEqual(s.dirette, ["test_due", "test_uno"])
        self.assertTrue({"test_uno", "test_due", "test_regola"} <= set(s.moduli))
        self.assertNotIn("test_t000", s.moduli)
        self.assertEqual(s.bloccanti, [])
        self.assertLessEqual(len(set(s.moduli) - {"test_regola"}), ps.MASSIMO)

    def test_tetto_in_tutto_e_rapporto_con_i_tre_numeri(self):
        self.scrivi("tools/__init__.py", "from tools import alfa\n")
        self.scrivi("tools/alfa.py")
        for i in range(ps.MASSIMO + 40):
            self.scrivi(f"tests/test_m{i:03}.py", "from tools import alfa\n")
        for i in range(30):
            self.scrivi(f"tools/usa_alfa{i}.py", "from tools import alfa\n")
            self.scrivi(f"tests/test_usa_alfa{i}.py", f"from tools import usa_alfa{i}\n")
        s = ps.scegli(self.wt, ["tools/alfa.py", "tools/__init__.py"])
        scelte = set(s.moduli) - {"test_regola"}
        self.assertLessEqual(len(scelte), ps.MASSIMO)
        self.assertEqual(len(s.dirette) + len(s.dai_vicini), len(scelte))
        self.assertGreater(s.tagliate, 0)
        riga = [r for r in s.righe() if r.startswith("Prove scelte:")]
        self.assertEqual(len(riga), 1)
        self.assertIn(f"{len(s.dirette)} dirette, {len(s.dai_vicini)} dei vicini, "
                      f"{s.tagliate} lasciate al progetto pubblico", riga[0])

    def test_init_tolto_non_ha_moduli_importati(self):
        self.assertEqual(ps._prove_dei_moduli_importati(self.wt, "tools/__init__.py", "tests", {}), [])

    def test_init_che_importa_cose_fuori_dal_progetto_o_se_stesso_le_salta(self):
        self.scrivi("tools/__init__.py", "import os\nfrom tools import uno\nimport tools\n")
        self.scrivi("tools/uno.py")
        self.scrivi("tests/test_uno.py", "from tools import uno\n")
        testi = {"test_uno": "from tools import uno\n"}
        self.assertEqual(ps._prove_dei_moduli_importati(self.wt, "tools/__init__.py", "tests", testi), [["test_uno"]])

    def test_un_sottopacchetto_importato_non_porta_prove_col_nome_della_cartella(self):
        self.scrivi("tools/__init__.py", "from tools import sotto\n")
        self.scrivi("tools/sotto/__init__.py", "X = 1\n")
        testi = {"test_sotto": "# sotto\n"}
        self.assertEqual(ps._prove_dei_moduli_importati(self.wt, "tools/__init__.py", "tests", testi), [])

    def test_pacchetto_senza_moduli_importati_torna_al_nome(self):
        self.scrivi("pezzo/__init__.py", "X = 1\n")
        self.scrivi("tests/test_pezzo.py", "import pezzo\n")
        s = ps.scegli(self.wt, ["pezzo/__init__.py"])
        self.assertIn("test_pezzo", s.moduli)


class NienteCodiceNienteVicini(unittest.TestCase):
    def test_solo_documenti_prove_e_init_vuoti_non_cercano_vicini(self):
        with tempfile.TemporaryDirectory() as cartella:
            wt = Path(cartella)
            (wt / "tools").mkdir()
            (wt / "tools" / "__init__.py").write_text("")
            with mock.patch.object(ps, "_indice_import") as indice:
                vicine = ps._prove_dei_vicini(wt, ["n.md", "tests/test_a.py", "tools/__init__.py"], "tests", {}, [])
        self.assertEqual(vicine, [])
        indice.assert_not_called()


if __name__ == "__main__":
    unittest.main()
