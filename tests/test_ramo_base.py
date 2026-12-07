import os
import unittest
from unittest import mock

from tools import ramo_base, unione_pr


class RamoBaseTest(unittest.TestCase):
    def test_predefinito_main(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(ramo_base, "_da_file", return_value=""):
            os.environ.pop("RAMO_BASE", None)
            self.assertEqual(ramo_base.ramo_base(), "main")
            self.assertEqual(ramo_base.riferimento(), "origin/main")

    def test_interruttore_su_file(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(ramo_base, "_da_file", return_value="sviluppo"):
            os.environ.pop("RAMO_BASE", None)
            self.assertEqual(ramo_base.riferimento(), "origin/sviluppo")

    def test_sviluppo(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            self.assertEqual(ramo_base.riferimento(), "origin/sviluppo")

    def test_nome_non_valido(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "a b;rm"}):
            with self.assertRaises(ValueError):
                ramo_base.ramo_base()

    def test_ricetta_unione_segue_il_ramo(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            passi = unione_pr.passi_pr(7, "claude/x", "/r", "ok")
        testo = str(passi)
        self.assertIn("origin/sviluppo", testo)
        self.assertIn("Unita in sviluppo", testo)
        self.assertNotIn("origin/main", testo)

    def test_pr_dal_ramo_base_non_si_unisce(self):
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            with self.assertRaises(ValueError):
                unione_pr.passi_pr(7, "sviluppo", "/r", "ok")


if __name__ == "__main__":
    unittest.main()
