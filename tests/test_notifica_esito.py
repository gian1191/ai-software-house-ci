import importlib.util
import runpy
import unittest
from pathlib import Path
from unittest import mock

from tools import notifica_esito, notifica_mac, promuovi

VERO = Path.home() / ".house-notify" / "telegram_notifica.py"


class NotificaEsitoTest(unittest.TestCase):
    def test_manda_una_notifica_che_va_anche_a_telegram(self):
        chiamate = []
        notifica_esito.manda("Casa: promozione", "promosso in main: abc12345", lambda c, **o: chiamate.append(c))
        self.assertEqual(len(chiamate), 1)
        self.assertEqual(notifica_mac.titolo_e_testo(chiamate[0]),
                         ("Riuscito: promozione", "promosso in main: abc12345\\nTu: niente"))

    def test_un_errore_non_blocca(self):
        self.assertIs(notifica_esito.manda("t", "x", mock.Mock(side_effect=OSError)), False)

    def test_dice_se_l_avviso_e_partito(self):
        self.assertIs(notifica_esito.manda("t", "x", mock.Mock(return_value=None)), True)
        self.assertIs(notifica_esito.manda("t", "x"), False)  # dentro le prove non parte nulla, e lo dice

    def test_dentro_le_prove_non_parte_nulla(self):
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=True), \
                mock.patch("subprocess.run") as corri, mock.patch.object(notifica_mac, "_VERI", (corri,)):
            notifica_esito.manda("t", "x")
        corri.assert_not_called()

    def test_promuovi_avvisa_riuscita_e_fallita_una_volta(self):
        with mock.patch.object(promuovi, "_promuovi", return_value="promosso in main: abc12345 (1 file)"), \
                mock.patch.object(promuovi, "avvisa") as avvisa:
            promuovi.promuovi(pubblica=True)
        avvisa.assert_called_once()
        with mock.patch.object(promuovi, "_promuovi", side_effect=RuntimeError("rete")), \
                mock.patch.object(promuovi, "avvisa") as avvisa, self.assertRaises(RuntimeError):
            promuovi.promuovi(pubblica=True)
        self.assertIn("rete", avvisa.call_args.args[0])

    def test_niente_da_promuovere_e_senza_pubblica_non_avvisano(self):
        with mock.patch.object(promuovi, "_promuovi", return_value="main è già uguale a sviluppo"), \
                mock.patch.object(promuovi, "avvisa") as avvisa:
            promuovi.promuovi(pubblica=True)
        with mock.patch.object(promuovi, "_promuovi", return_value="promosso in main: abc12345 (1 file)"), \
                mock.patch.object(promuovi, "avvisa") as avvisa2:
            promuovi.promuovi(pubblica=False)
        avvisa.assert_not_called()
        avvisa2.assert_not_called()

    def test_riga_di_comando(self):
        with mock.patch.object(notifica_esito, "manda") as manda, mock.patch("builtins.print"):
            self.assertEqual(notifica_esito.main(["Titolo", "Testo"]), 0)
            self.assertEqual(notifica_esito.main(["solo"]), 2)
        manda.assert_called_once_with("Titolo", "Testo")
        with mock.patch("sys.argv", ["x", "T", "x"]), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.notifica_esito", run_name="__main__")  # dentro le prove non parte nulla
        self.assertEqual(uscita.exception.code, 0)

    def test_avvisa_di_promuovi_passa_da_promozione_avviso_e_non_solleva(self):
        with mock.patch("tools.promozione_avviso.manda") as manda:
            promuovi.avvisa("promosso in main: abc12345 (1 file)", ["x"])
        manda.assert_called_once_with("promosso in main: abc12345 (1 file)", ["x"])
        with mock.patch("tools.promozione_avviso.manda", side_effect=RuntimeError):
            promuovi.avvisa("e", [])

    @unittest.skipUnless(VERO.exists(), "script Telegram non installato")
    def test_filtro_telegram_tratta_gli_esiti_come_importanti(self):
        spec = importlib.util.spec_from_file_location("tg", VERO)
        tg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tg)
        self.assertIn("In main", tg.classifica("Casa: promozione", "promosso in main: abc12345"))
        for testo in ("Promozione non riuscita: x", "promozione NON fatta, main resta com'è: y",
                      "Land t NON pubblicato: test falliti"):
            self.assertIn("Fallito", tg.classifica("Casa", testo) or "", testo)
        self.assertIsNotNone(tg.classifica("Casa: land sviluppo", "Land t pubblicato su sviluppo: abc1234"))
        self.assertNotEqual(tg.chiave("Casa: land sviluppo", "pubblicato abc1234"),
                            tg.chiave("Casa: land sviluppo", "pubblicato def5678"))


if __name__ == "__main__":
    unittest.main()
