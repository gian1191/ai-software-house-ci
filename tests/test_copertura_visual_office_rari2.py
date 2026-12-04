"""visual_office: rami di errore e di stato ancora scoperti (log, ordini, campagne, schermate)."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import visual_office as vo


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)

    def evento(self, sessione, **kw):
        vo.append_event(self.runs, {"session": sessione, "phase": "say", "node": "Developer_Agent",
                                    "text": "ciao", "ts": time.time(), **kw})


class LogTextTest(Base):
    def test_file_illeggibile_e_righe_rotte(self):
        self.evento("s1")
        ufficio = vo.Office(self.runs)
        ufficio.scan()
        percorso = ufficio.files["s1"]
        with percorso.open("a") as f:
            f.write("riga non json\n")
        self.assertIn("ciao", ufficio.log_text("s1", "txt"))
        with mock.patch.object(Path, "read_text", side_effect=OSError("no")):
            self.assertIsNone(ufficio.log_text("s1"))


class OrdiniTest(Base):
    def test_sessione_morta_chiude_i_passi_in_corso(self):
        self.evento("s1", phase="session_start", task="fai")
        self.evento("s1", phase="end", node="Product_Manager", text="passo uno")
        ufficio = vo.Office(self.runs)
        ufficio.scan()
        with mock.patch.object(ufficio, "summaries", return_value=[{"session": "s1", "status": "interrotta"}]):
            ordini = ufficio.orders("s1")
        self.assertEqual(ordini[-1]["state"], "ko")
        self.assertEqual(ordini[-1]["steps"][0]["state"], "ko")

    def test_ordine_concluso_chiude_i_passi_e_sessione_ferma_li_mette_in_attesa(self):
        self.evento("s1", phase="session_start", task="fai")
        self.evento("s1", phase="end", node="Product_Manager", text="passo uno")
        self.evento("s1", phase="session_end", outcome="approved")
        self.evento("s2", phase="session_start", task="altro")
        self.evento("s2", phase="end", node="Product_Manager", text="passo due")
        ufficio = vo.Office(self.runs)
        ufficio.scan()
        self.assertEqual(ufficio.orders("s1")[-1]["steps"][0]["state"], "ok")
        with mock.patch.object(ufficio, "summaries", return_value=[{"session": "s2", "status": "ferma?"}]):
            self.assertEqual(ufficio.orders("s2")[-1]["steps"][-1]["state"], "wait")


class CampagneTest(Base):
    def test_ordini_respinti_illeggibili_e_in_pausa(self):
        cartella = self.runs / "campagna"
        cartella.mkdir()
        (cartella / "a.txt").write_text("compito a")
        (cartella / "b.txt").write_text("compito b")
        (cartella / "coda-in-pausa.txt").write_text("a")
        ufficio = vo.Office(self.runs)
        ufficio.scan()
        sessioni = [{"session": "x", "status": "non approvata", "task": "compito a", "started": 1}]
        with mock.patch.object(ufficio, "summaries", return_value=sessioni):
            vero = Path.read_text

            def legge(self, *a, **k):
                if self.name == "b.txt":
                    raise OSError("no")
                return vero(self, *a, **k)
            with mock.patch.object(Path, "read_text", legge):
                campagne = ufficio.campagne() if hasattr(ufficio, "campagne") else ufficio.campaigns()
        nomi = [o["name"] for c in campagne for o in c["orders"]]
        self.assertEqual(nomi, ["a"])
        self.assertEqual(campagne[0]["orders"][0]["state"], "ko")
        with mock.patch.object(Path, "read_text", side_effect=OSError("no")):
            ufficio.campaigns()


class SchermateTest(Base):
    def test_sessione_non_valida_e_filtro_per_progetto(self):
        ufficio = vo.Office(self.runs)
        self.assertIsNone(ufficio.latest_screenshot("../fuori"))
        (self.runs / "s9" / "screens").mkdir(parents=True)
        (self.runs / "s9" / "screens" / "a.png").write_bytes(b"x")
        ufficio.project = "p"
        self.assertIsNone(ufficio.latest_screenshot())

    def test_refresh_salta_le_sessioni_chiuse_con_schermata(self):
        ufficio = vo.Office(self.runs)
        ufficio.sessions = {"s1": {"status": "finita"}}
        ufficio.shots = {"s1": "x"}
        ufficio.shots_checked = 0
        with mock.patch.object(ufficio, "screenshot_info") as info:
            ufficio.refresh_shots(every=0)
        info.assert_not_called()


class ServerRariTest(unittest.TestCase):
    porta: int
    @classmethod
    def setUpClass(cls):
        import threading
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        cls.server = vo.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.porta = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def grezza(self, richiesta: bytes) -> bytes:
        import socket
        with socket.create_connection(("127.0.0.1", self.porta), timeout=5) as s:
            s.sendall(richiesta)
            s.shutdown(socket.SHUT_WR)
            dati = b""
            while chunk := s.recv(4096):
                dati += chunk
        return dati

    def test_host_non_valido_si_rifiuta(self):
        risposta = self.grezza(b"GET /api/sessions HTTP/1.1\r\nHost: [::1\r\n\r\n")
        self.assertNotIn(b"200 OK", risposta)

    def test_evento_non_salvato_da_500(self):
        corpo = json.dumps({"phase": "say", "session": "s1"}).encode()
        richiesta = (b"POST /api/event HTTP/1.1\r\nHost: localhost\r\nContent-Length: %d\r\n\r\n" % len(corpo)) + corpo
        with mock.patch.object(vo, "append_event", return_value=False):
            self.assertIn(b"500", self.grezza(richiesta).split(b"\r\n")[0])

    def test_fila_con_sessione(self):
        with mock.patch.object(vo.fila_casa, "con_descrizioni", return_value=[]) as descrizioni:
            risposta = self.grezza(b"GET /api/fila?session=s1 HTTP/1.1\r\nHost: localhost\r\n\r\n")
        descrizioni.assert_called_once()
        self.assertIn(b"200", risposta.split(b"\r\n")[0])


if __name__ == "__main__":
    unittest.main()
