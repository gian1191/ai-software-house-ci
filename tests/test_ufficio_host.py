import http.client
import sys
import tempfile
import threading
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from tools import visual_office  # noqa: E402


class TestUfficioHost(unittest.TestCase):
    def setUp(self):
        self.runs = tempfile.TemporaryDirectory()
        self.server = visual_office.serve(port=0, runs_dir=Path(self.runs.name), watch=False)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.porta = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.runs.cleanup()

    def stato(self, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=5)
        try:
            conn.request("GET", "/api/state", headers={"Host": host} if host else {})
            return conn.getresponse().status
        finally:
            conn.close()

    def test_nome_estraneo_rifiutato(self):
        self.assertEqual(self.stato("evil.example.com"), 403)

    def test_nomi_nostri_accettati(self):
        for host in (None, f"localhost:{self.porta}", "macbook.esempio.ts.net", "192.168.0.20:8765"):
            self.assertEqual(self.stato(host), 200, host)


if __name__ == "__main__":
    unittest.main()
