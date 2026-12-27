"""S22: i sostituti per le prove già chiuse nel recinto (tests/nel_recinto.py): il segno, il `ps` finto, la rete di tubi."""
import contextlib
import errno
import os
import socket
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tests import nel_recinto
from tests.nel_recinto import Filo, PresaFinta


class Riconoscere(unittest.TestCase):
    def test_solo_la_provvisoria_e_la_casa_del_recinto(self):
        provvisoria = "/case/Ai/runs/.provvisorie/recinto-ab12"
        self.assertTrue(nel_recinto.dentro_il_recinto({"TMPDIR": provvisoria, "HOME": provvisoria + "/casa"}))
        for ambiente in ({}, {"TMPDIR": provvisoria}, {"TMPDIR": provvisoria, "HOME": "/case"},
                         {"TMPDIR": "/tmp", "HOME": "/tmp/casa"}):
            with self.subTest(ambiente=ambiente):
                self.assertFalse(nel_recinto.dentro_il_recinto(ambiente))

    def test_vietata_e_solo_quello_che_non_riesce(self):
        self.assertTrue(nel_recinto._vietata(mock.Mock(side_effect=PermissionError("vietato"))))
        self.assertTrue(nel_recinto._vietata(mock.Mock(side_effect=subprocess.TimeoutExpired("ps", 1))))
        self.assertFalse(nel_recinto._vietata(mock.Mock()))
        self.assertTrue(nel_recinto._vietata(nel_recinto._cartella))

    def test_le_domande_guardano_la_cosa_giusta(self):
        with mock.patch.object(nel_recinto.subprocess, "run") as corri:
            nel_recinto._ps()
            with mock.patch("tools.recinto.PROGRAMMA_LINUX", "/non/esiste"):
                with mock.patch("tools.recinto.PROGRAMMA_MAC", __file__):
                    nel_recinto._recinto()
                with mock.patch("tools.recinto.PROGRAMMA_MAC", "/non/esiste"):
                    nel_recinto._recinto()  # senza recinto sul computer non c'è niente da vietare
        self.assertEqual([c.args[0][0] for c in corri.call_args_list], ["ps", __file__])
        # O05: su Linux il recinto è vietato quando `bwrap` c'è ma non riesce a chiudere una stanza (dentro un'altra)
        with mock.patch("tools.recinto.PROGRAMMA_MAC", "/non/esiste"), mock.patch("tools.recinto.PROGRAMMA_LINUX", __file__):
            with mock.patch("tools.recinto._manca_su_linux", return_value=None):
                self.assertFalse(nel_recinto._vietata(nel_recinto._recinto))
            with mock.patch("tools.recinto._manca_su_linux", return_value="il sistema non lo lascia partire"):
                self.assertTrue(nel_recinto._vietata(nel_recinto._recinto))
        with mock.patch.object(nel_recinto, "_socket_vero") as presa:
            nel_recinto._server()
        presa.return_value.__enter__.return_value.bind.assert_called_once_with(("127.0.0.1", 0))


    def test_gli_utenti_che_il_sistema_non_dice(self):
        with mock.patch.object(nel_recinto.pwd, "getpwnam", side_effect=KeyError("root")):
            self.assertTrue(nel_recinto._vietata(nel_recinto._utenti))
        with mock.patch.object(nel_recinto.pwd, "getpwnam"):
            self.assertFalse(nel_recinto._vietata(nel_recinto._utenti))

    def test_i_file_delle_chiavi_si_provano_uno_per_uno(self):
        self.assertEqual(nel_recinto._vietata(nel_recinto._chiavi), "chiavi" in nel_recinto.VIETATE)
        letti = []

        def leggi(percorso, **_opzioni):
            letti.append(percorso.name)
            if percorso.suffix == ".key":
                raise PermissionError(errno.EPERM, "Operation not permitted")

        with mock.patch.object(Path, "read_text", leggi):
            self.assertTrue(nel_recinto._vietata(nel_recinto._chiavi))
        self.assertEqual(letti, [".env", "finta.key"])


class Segno(unittest.TestCase):
    def esito(self, cosa, vietate):
        class Prova(unittest.TestCase):
            @nel_recinto.serve_fuori_dal_recinto(cosa, vietate)
            def test_a(self):
                """Gira davvero solo dove la cosa si può fare."""

        risultato = unittest.TestResult()
        Prova("test_a").run(risultato)
        return risultato

    def test_dove_e_vietata_si_salta_col_motivo_e_altrove_gira(self):
        self.assertEqual(self.esito("ps", {"ps"}).skipped[0][1], "serve fuori dal recinto: ps")
        self.assertEqual(self.esito("ps", {"server"}).skipped, [])
        self.assertEqual(self.esito("ps", frozenset()).testsRun, 1)

    def test_il_segno_deciso_mentre_gira_guarda_i_nomi(self):
        for nome in (".env", "sotto/.env", ".env.locale", "conf/prod.env", "a.PEM", "x/viva.key", "firma.p12"):
            with self.subTest(nome=nome), self.assertRaisesRegex(unittest.SkipTest, "^serve fuori dal recinto: chiavi$"):
                nel_recinto.salta_con_una_chiave("file.txt", nome, vietate={"chiavi"})
        try:
            nel_recinto.salta_con_una_chiave("file.txt", "prova.env.txt", "chiave-finta", "id_rsa", vietate={"chiavi"})
            nel_recinto.salta_con_una_chiave(".env", vietate={"ps"})
        except unittest.SkipTest:  # lasciato passare, salterebbe questa prova invece di farla rossa
            self.fail("il segno salta anche quando non deve")

    def test_una_cosa_sconosciuta_si_vede_subito(self):
        with self.assertRaisesRegex(ValueError, "cosa sconosciuta: psx"):
            nel_recinto.serve_fuori_dal_recinto("psx")


class Prepara(unittest.TestCase):
    def test_senza_divieti_non_cambia_niente(self):
        prima, ambiente = socket.socket, {"PATH": "/bin"}
        nel_recinto.prepara(frozenset(), ambiente)
        self.assertIs(socket.socket, prima)
        self.assertEqual(ambiente, {"PATH": "/bin"})

    def test_ps_finto_davanti_rete_finta_e_provvisoria_fuori_da_git(self):
        with tempfile.TemporaryDirectory() as provvisoria, mock.patch.object(socket, "socket", socket.socket):
            ambiente = {"PATH": "/usr/bin:/bin", "TMPDIR": provvisoria}
            nel_recinto.prepara({"ps", "server"}, ambiente)
            self.assertIs(socket.socket, PresaFinta)
            elenco = subprocess.run(["sh", "-c", "ps -ax"], env=ambiente, capture_output=True, text=True, check=True)
            self.assertEqual(elenco.stdout, "")
            ramo = subprocess.run(["git", "-C", provvisoria, "rev-parse", "--show-toplevel"], capture_output=True,
                                  text=True, check=False)
            self.assertNotEqual(ramo.returncode, 0)

    def test_git_non_sale_dalla_copia_misurata_alla_casa(self):
        # La casa qui è un progetto che git non riesce a leggere, come nel recinto vero. Due posti, due confini diversi.
        with tempfile.TemporaryDirectory() as casa:
            (Path(casa) / ".git").write_text("non si legge\n", encoding="utf-8")
            copia, provvisoria = Path(casa) / "copie" / "copia", Path(casa) / "provvisoria"
            ambiente = {"PATH": os.environ["PATH"], "TMPDIR": str(provvisoria)}
            posti = (copia, provvisoria / "prova")
            for posto in posti:
                posto.mkdir(parents=True)

            def impronte():
                return [subprocess.run(["git", "hash-object", "--stdin"], input=b"x", cwd=posto, env=ambiente,
                                       capture_output=True, check=False).returncode for posto in posti]

            self.assertEqual(impronte(), [128, 128])
            with contextlib.chdir(copia):
                nel_recinto.prepara({"chiavi"}, ambiente)
            self.assertEqual(impronte(), [0, 0])


class _Eco(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - il nome lo vuole http.server
        self._rispondi(self.path.encode())

    def do_POST(self):  # noqa: N802
        self._rispondi(self.rfile.read(int(self.headers["Content-Length"])))

    def _rispondi(self, corpo):
        self.send_response(200)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *_):
        """Le prove non scrivono righe del server."""


class Rete(unittest.TestCase):
    def setUp(self):
        toppa = mock.patch.object(socket, "socket", PresaFinta)
        toppa.start()
        self.addCleanup(toppa.stop)

    def test_un_server_vero_risponde_dentro_i_tubi(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Eco)
        filo = threading.Thread(target=server.serve_forever, daemon=True)
        filo.start()
        indirizzo = f"http://127.0.0.1:{server.server_address[1]}"
        apri = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        try:
            with apri(f"{indirizzo}/ciao", timeout=30) as risposta:
                self.assertEqual(risposta.read(), b"/ciao")
            grande = b"x" * 300_000  # più di quanto sta in un tubo: chi scrive aspetta chi legge
            with apri(f"{indirizzo}/", data=grande, timeout=30) as risposta:
                self.assertEqual(risposta.read(), grande)
        finally:
            server.shutdown()
            server.server_close()
            filo.join()
        with self.assertRaises(ConnectionRefusedError):  # spento il server, non risponde più nessuno
            Filo().connect(server.server_address)

    def test_fuori_da_questo_computer_e_vietato(self):
        for gesto in ("connect", "bind"):
            with self.subTest(gesto=gesto), self.assertRaises(PermissionError):
                getattr(Filo(), gesto)(("192.0.2.1", 80))

    def test_la_stessa_porta_due_volte_no(self):
        with Filo() as primo, Filo() as secondo:
            primo.bind(("127.0.0.1", 0))
            primo.listen()
            with self.assertRaises(OSError) as errore:
                secondo.bind(primo.getsockname())
        self.assertEqual(errore.exception.errno, errno.EADDRINUSE)

    def test_due_capi_si_parlano_e_si_chiudono(self):
        with Filo() as server, Filo() as cliente:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", 0))
            server.listen()
            self.assertGreaterEqual(server.fileno(), 0)
            cliente.connect(server.getsockname())
            suo, chi = server.accept()
            self.assertEqual((chi, cliente.getpeername()), (cliente.getsockname(), server.getsockname()))
            self.assertEqual(cliente.send(b"ciao"), 4)
            self.assertEqual(suo.recv(10), b"ciao")
            cliente.settimeout(0.01)
            self.assertEqual(cliente.gettimeout(), 0.01)
            with self.assertRaises(TimeoutError):
                cliente.recv(1)
            with self.assertRaisesRegex(ValueError, "rete finta"):
                cliente.makefile("w")
            suo.close()
            self.assertEqual(suo.fileno(), -1)
            cliente.sendall(b"x")  # come nella rete vera: chi parla se ne accorge solo la volta dopo
            with self.assertRaises(BrokenPipeError):
                cliente.sendall(b"x")

    def test_le_altre_prese_restano_vere(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as presa:
            self.assertIsInstance(presa, PresaFinta)
            self.assertGreaterEqual(presa.fileno(), 0)
            self.assertNotIsInstance(presa, Filo)


if __name__ == "__main__":
    unittest.main()
