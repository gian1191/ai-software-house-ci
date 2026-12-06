import unittest
from unittest import mock

from tools import notifica_mac

NOTIFICA = ["osascript", "-e", 'display notification "a" with title "b"']


class TitoloETesto(unittest.TestCase):
    def test_forma_con_argomenti(self):
        c = ["osascript", "-e", "on run argv", "-e", "display notification (item 1 of argv)", "-e", "end run", "testo", "Titolo"]
        self.assertEqual(notifica_mac.titolo_e_testo(c), ("Titolo", "testo"))

    def test_forma_con_script(self):
        self.assertEqual(notifica_mac.titolo_e_testo(NOTIFICA), ("b", "a"))

    def test_forma_con_script_senza_virgolette_sul_testo(self):
        c = ["osascript", "-e", 'display notification (item 1 of argv) with title "T"']
        self.assertEqual(notifica_mac.titolo_e_testo(c), ("T", "(item 1 of argv)"))

    def test_script_incompleto(self):
        for script in ('display notification "a"', 'display notification "a" with title "b', 'display notification  with title "b"',
                       'display notification  x with title "b"', 'display notification with title "b"'):
            with self.subTest(script=script):
                self.assertIsNone(notifica_mac.titolo_e_testo(["osascript", "-e", script]))

    def test_testo_lungo_senza_titolo_resta_veloce(self):
        script = 'display notification "' + 'a " ' * 20000
        self.assertIsNone(notifica_mac.titolo_e_testo(["osascript", "-e", script]))

    def test_comando_non_di_notifica(self):
        self.assertIsNone(notifica_mac.titolo_e_testo(["ls", "-l"]))


class VersoTelegram(unittest.TestCase):
    def test_sotto_prova_non_manda_niente(self):
        esegui = mock.Mock()
        notifica_mac.verso_telegram(NOTIFICA, esegui)
        esegui.assert_not_called()

    def test_fuori_prova_chiama_lo_script(self):
        esegui = mock.Mock()
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac.TELEGRAM.__class__, "exists", return_value=True):
            notifica_mac.verso_telegram(NOTIFICA, esegui)
        self.assertEqual(esegui.call_args.args[0][1:], ["invia", "b", "a"])

    def test_errore_dello_script_non_arriva_a_chi_chiama(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac.TELEGRAM.__class__, "exists", return_value=True):
            notifica_mac.verso_telegram(NOTIFICA, mock.Mock(side_effect=OSError))


class MandaGiraATelegram(unittest.TestCase):
    def test_comando_vero_viene_girato(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "verso_telegram") as verso:
            notifica_mac.manda(["true"])
        verso.assert_called_once_with(["true"])

    def test_finto_esegui_non_gira_a_telegram(self):
        with mock.patch.object(notifica_mac, "verso_telegram") as verso:
            notifica_mac.manda(["true"], mock.Mock())
        verso.assert_not_called()


if __name__ == "__main__":
    unittest.main()
