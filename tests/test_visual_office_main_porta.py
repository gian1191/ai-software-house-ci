"""main() dell'ufficio: porta occupata, attesa, avvio e chiusura. Tutto con finti server, nessuna porta vera."""
import errno
import unittest
from unittest import mock

from tools import visual_office


def occupata():
    return OSError(errno.EADDRINUSE, "occupata")


class MainPorta(unittest.TestCase):
    def avvia(self, argv, **patch):
        with mock.patch("sys.argv", ["visual_office", *argv]), \
                mock.patch.object(visual_office, "serve", **patch) as serve, \
                mock.patch.object(visual_office.time, "sleep") as sonno:
            visual_office.main()
        return serve, sonno

    def finto_server(self):
        server = mock.Mock()
        server.office.sessions = {}
        server.office.runs_dir = "runs"
        return server

    def test_porta_occupata_senza_attesa_esce_con_messaggio(self):
        with mock.patch("sys.argv", ["visual_office", "--port", "3999", "--no-notify"]), \
                mock.patch.object(visual_office, "serve", side_effect=occupata()):
            with self.assertRaises(SystemExit) as uscita:
                visual_office.main()
        self.assertIn("3999", str(uscita.exception))

    def test_altro_errore_di_rete_si_propaga(self):
        with mock.patch("sys.argv", ["visual_office", "--no-notify"]), \
                mock.patch.object(visual_office, "serve", side_effect=OSError(errno.EACCES, "negato")):
            with self.assertRaises(OSError):
                visual_office.main()

    def test_con_attesa_riprova_e_poi_serve(self):
        server = self.finto_server()
        server.serve_forever.side_effect = KeyboardInterrupt
        with mock.patch.object(visual_office, "office_answers", return_value=True):
            serve, sonno = self.avvia(["--wait-port", "--no-notify", "--project", "Prova"],
                                      side_effect=[occupata(), occupata(), server])
        self.assertEqual(serve.call_count, 2 + 1)
        sonno.assert_called_with(30)
        server.server_close.assert_called_once()

    def test_senza_notifiche_il_server_parte_senza_notify(self):
        server = self.finto_server()
        server.serve_forever.side_effect = KeyboardInterrupt
        serve, _ = self.avvia(["--no-notify"], return_value=server)
        self.assertIsNone(serve.call_args.kwargs["notify"])


if __name__ == "__main__":
    unittest.main()
