import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

from tools import freno_generatori, limite_claude_giro, notifica_mac, rimetti_non_pronti, visual_office


def principale(nome):
    return {"__main__": SimpleNamespace(__spec__=SimpleNamespace(name=nome) if nome else None)}


class NotificaMacTest(unittest.TestCase):
    def test_riconosce_le_prove(self):
        self.assertTrue(notifica_mac.sotto_prova(principale("unittest.__main__")))
        self.assertFalse(notifica_mac.sotto_prova(principale("tools.freno_generatori")))
        self.assertFalse(notifica_mac.sotto_prova(principale(None)))
        self.assertFalse(notifica_mac.sotto_prova({}))

    def test_nelle_prove_i_mittenti_veri_tacciono(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=True) as prova:
            # se il blocco non scattasse, il comando finto «false» con check=True solleverebbe
            notifica_mac.manda(["false"], check=True)
            freno_generatori.notifica("ciao")
            limite_claude_giro.notifica_mac("ciao")
            rimetti_non_pronti.notifica_mac("ciao")
            visual_office.mac_notify("titolo", "ciao")
        self.assertEqual(prova.call_count, 5)

    def test_fuori_dalle_prove_manda_e_il_finto_passa_sempre(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_VERI", ()), mock.patch.object(subprocess, "run") as corri:
            notifica_mac.manda(["x"], check=False)
        corri.assert_called_once_with(["x"], check=False)
        finto = mock.Mock()
        notifica_mac.manda(["y"], finto)
        finto.assert_called_once_with(["y"])


if __name__ == "__main__":
    unittest.main()
