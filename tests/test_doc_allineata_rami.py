"""Rami di doc_allineata non coperti dagli altri test: riferimenti rotti, pagina moduli, elenco scritto."""
import tempfile
import unittest
from pathlib import Path

from tools import doc_allineata as da


def radice_finta() -> Path:
    r = Path(tempfile.mkdtemp())
    (r / "tools" / "hooks").mkdir(parents=True)
    (r / "docs" / "architettura").mkdir(parents=True)
    return r


class TestDocAllineataRami(unittest.TestCase):
    def test_documento_di_radice_letto_e_riferimenti_rotti(self):
        r = radice_finta()
        (r / "tools" / "uno.py").write_text('"""Fa uno."""\n')
        (r / "README.md").write_text("`tools/uno.py`")
        (r / "docs" / "guida.md").write_text("`tools/non_esiste.py` e `tools/uno.py` e `tools/<x>.py`")
        (r / "docs" / "proposta-x.md").write_text("`tools/ipotetico.py`")
        self.assertEqual(da.riferimenti_rotti(r), ["tools/non_esiste.py (in docs/guida.md)"])
        avviso = da.controlla(r)
        self.assertIn("non esistono più", avviso)
        self.assertNotIn("senza una riga", avviso)

    def test_avviso_con_moduli_non_citati_e_rotti(self):
        r = radice_finta()
        (r / "tools" / "solo.py").write_text("")
        (r / "docs" / "g.md").write_text("`tools/fantasma.py`")
        avviso = da.controlla(r)
        self.assertIn("senza una riga", avviso)
        self.assertIn("non esistono più", avviso)

    def test_blocco_moduli_principali_e_usato_da(self):
        r = radice_finta()
        (r / "tools" / "memory.py").write_text(
            '"""Memoria del progetto.\n\nAltro."""\n\n\ndef salva():\n    """Salva tutto.\n    ok"""\n\n\n'
            'def _privata():\n    pass\n\n\nclass Cosa:\n    pass\n')
        (r / "tools" / "research.py").write_text("x = 1\n")
        (r / "tools" / "altro.py").write_text("from tools import memory\n")
        (r / "orchestrator.py").write_text("from tools.memory import salva\n")
        blocco = da.blocco_moduli_principali(r)
        self.assertIn("### `tools/memory.py`", blocco)
        self.assertIn("**Scopo**: Memoria del progetto.", blocco)
        self.assertIn("| `salva` | funzione | Salva tutto. |", blocco)
        self.assertIn("| `Cosa` | classe |", blocco)
        self.assertNotIn("_privata", blocco)
        self.assertIn("`altro.py`", blocco)
        self.assertIn("`orchestrator.py`", blocco)
        self.assertIn("(manca la descrizione nel file)", blocco)
        self.assertIn("nessun altro file", blocco)
        self.assertEqual(da.usato_da(r, "memory"), ["orchestrator.py", "altro.py"])

    def test_riscrivi_pagina_moduli(self):
        r = radice_finta()
        self.assertFalse(da.riscrivi_pagina_moduli(r))  # pagina mancante
        pagina = r / da.PAGINA_MODULI
        pagina.write_text("senza segnaposto")
        self.assertFalse(da.riscrivi_pagina_moduli(r))
        (r / "tools" / "memory.py").write_text('"""Memoria."""\n')
        pagina.write_text(f"testa\n{da.INIZIO}\nvecchio\n{da.FINE}\ncoda\n")
        self.assertTrue(da.riscrivi_pagina_moduli(r))
        nuovo = pagina.read_text()
        self.assertTrue(nuovo.startswith("testa\n"))
        self.assertTrue(nuovo.endswith("coda\n"))
        self.assertNotIn("vecchio", nuovo)
        self.assertIn("Memoria.", nuovo)

    def test_scopo_con_file_rotto_o_senza_docstring(self):
        r = radice_finta()
        rotto = r / "rotto.py"
        rotto.write_text("def (:\n")
        self.assertEqual(da.scopo(rotto), "(manca la descrizione nel file)")
        vuoto = r / "vuoto.py"
        vuoto.write_text('"""   """\n')
        self.assertEqual(da.scopo(vuoto), "(manca la descrizione nel file)")
        buono = r / "buono.py"
        buono.write_text('"""Fa | cose."""\n')
        self.assertEqual(da.scopo(buono), "Fa / cose.")

    def test_main_scrivi_e_uso_errato(self):
        r = radice_finta()
        (r / "tools" / "memory.py").write_text('"""Memoria."""\n')
        (r / da.PAGINA_MODULI).write_text(f"{da.INIZIO}\n{da.FINE}\n")
        self.assertEqual(da.main(["x", "--scrivi"], r), 0)
        self.assertIn("`tools/memory.py`", (r / da.ELENCO).read_text())
        self.assertEqual(da.main(["x", "--boh"], r), 2)

    def test_main_scrivi_senza_pagina_moduli(self):
        r = radice_finta()
        (r / "tools" / "uno.py").write_text("")
        self.assertEqual(da.main(["x", "--scrivi"], r), 0)
        self.assertTrue((r / da.ELENCO).is_file())

    def test_main_allineata_cancella_il_file_vecchio(self):
        r = radice_finta()
        vecchio = r / "runs" / "doc-non-allineata.txt"
        vecchio.parent.mkdir()
        vecchio.write_text("vecchio")
        self.assertEqual(da.main(["x"], r), 0)
        self.assertFalse(vecchio.exists())

    def test_main_non_riesce_a_scrivere_il_file(self):
        r = radice_finta()
        (r / "tools" / "solo.py").write_text("")
        (r / "runs").write_text("sono un file, non una cartella")
        self.assertEqual(da.main(["x"], r), 0)


if __name__ == "__main__":
    unittest.main()
