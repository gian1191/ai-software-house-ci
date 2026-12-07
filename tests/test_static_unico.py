"""U02: tutti i pezzi della pagina dell'ufficio arrivano in un pacco solo (/static/tutto.js).

Sul telefono, 15 richieste separate potevano perdersi a metà: la pagina partiva a pezzi.
Con un pacco solo o arriva tutto, o non arriva niente e si riprova tutto.
"""
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from tools import static_unico, visual_office

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"
PEZZI = ("diagnosi.js riconnetti.js diagnosi_tempi.js traduttore.js fumetto.js office.js "
         "rilancia_pulsante.js rilancia_scheda.js sala_pagine.js claude_sala.js claude_striscia.js "
         "fila_casa.js revisore_scheda.js app_pr_aperte.js app_archivio.js").split()


class Unisci(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cartella = Path(self.tmp.name)
        (self.cartella / "a.js").write_text("var a = 1;", encoding="utf-8")
        (self.cartella / "b.js").write_text("var b = 'è';  // niente punto e virgola alla fine", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_mette_i_file_nell_ordine_dato_separati(self):
        dati = static_unico.unisci(self.cartella, ["b.js", "a.js"])
        self.assertEqual(dati, "var b = 'è';  // niente punto e virgola alla fine\n;\nvar a = 1;".encode("utf-8"))

    def test_rifiuta_nomi_che_escono_dalla_cartella(self):
        for nome in ("../segreto.js", "..", "sotto/a.js", "/etc/passwd", "a\\..\\b.js", "", ".nascosto.js"):
            with self.subTest(nome=nome):
                with self.assertRaises(ValueError):
                    static_unico.unisci(self.cartella, ["a.js", nome])

    def test_file_mancante_e_un_errore(self):
        with self.assertRaises(FileNotFoundError):
            static_unico.unisci(self.cartella, ["a.js", "non-c-e.js"])

    def test_link_simbolico_rifiutato(self):
        fuori = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False)
        fuori.write("segreto")
        fuori.close()
        self.addCleanup(Path(fuori.name).unlink)
        (self.cartella / "link.js").symlink_to(fuori.name)
        with self.assertRaises(ValueError):
            static_unico.unisci(self.cartella, ["link.js"])

    def test_impronta_corta_e_stabile(self):
        uno = static_unico.impronta(b"ciao")
        self.assertEqual(uno, static_unico.impronta(b"ciao"))
        self.assertNotEqual(uno, static_unico.impronta(b"ciao!"))
        self.assertRegex(uno, r"^[0-9a-f]{16}$")

    def test_i_15_pezzi_veri_nell_ordine(self):
        dati = static_unico.unisci(OFFICE, PEZZI).decode("utf-8")
        posizioni = []
        for nome in PEZZI:
            contenuto = (OFFICE / nome).read_text(encoding="utf-8")
            posizione = dati.find(contenuto)
            self.assertGreaterEqual(posizione, 0, f"manca {nome} nel pacco")
            posizioni.append(posizione)
        self.assertEqual(posizioni, sorted(posizioni))


class PaginaUsaIlPacco(unittest.TestCase):
    def setUp(self):
        self.html = (OFFICE / "index.html").read_text(encoding="utf-8")

    def test_un_solo_script_con_i_15_pezzi(self):
        tag = re.findall(r"<script\b[^>]*\bsrc=\"([^\"]+)\"", self.html)
        self.assertEqual(len(tag), 1, tag)
        self.assertTrue(tag[0].startswith("/static/tutto.js?p="))
        self.assertEqual(tag[0].removeprefix("/static/tutto.js?p=").split(","), PEZZI)
        pezzi = re.search(r'data-pezzi="([^"]+)"', self.html).group(1).split()
        self.assertEqual(pezzi, PEZZI)


class Rotta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.runs = Path(cls.tmp.name)
        cls.server = visual_office.serve(port=0, runs_dir=cls.runs, watch=False)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, percorso, intestazioni=None):
        richiesta = urllib.request.Request(self.base + percorso, headers=intestazioni or {})
        try:
            with urllib.request.urlopen(richiesta, timeout=5) as risposta:
                return risposta.status, risposta.read(), dict(risposta.headers)
        except urllib.error.HTTPError as err:
            with err:
                return err.code, err.read(), dict(err.headers)

    def test_pacco_intero_poi_304_con_lo_stesso_etag(self):
        percorso = "/static/tutto.js?p=" + ",".join(PEZZI)
        stato, corpo, intestazioni = self.get(percorso)
        self.assertEqual(stato, 200)
        self.assertEqual(corpo, static_unico.unisci(OFFICE, PEZZI))
        self.assertTrue(intestazioni["Content-Type"].startswith("text/javascript"))
        self.assertEqual(intestazioni["X-Content-Type-Options"], "nosniff")
        etag = intestazioni["ETag"]
        self.assertEqual(etag, f'"{static_unico.impronta(corpo)}"')
        stato, corpo, intestazioni = self.get(percorso, {"If-None-Match": etag})
        self.assertEqual(stato, 304)
        self.assertEqual(corpo, b"")
        self.assertEqual(intestazioni["ETag"], etag)
        # Un telefono con una copia vecchia riceve il pacco nuovo.
        stato, corpo, _ = self.get(percorso, {"If-None-Match": '"vecchia"'})
        self.assertEqual(stato, 200)
        self.assertTrue(corpo)

    def test_nomi_cattivi_rifiutati(self):
        for p in ("..%2Findex.html", "office.js,../../.env", "sotto%2Fa.js", "non-c-e.js", "index.html", ""):
            with self.subTest(p=p):
                stato, corpo, _ = self.get("/static/tutto.js?p=" + p)
                self.assertEqual(stato, 404)
                self.assertNotIn(b"function", corpo)


class PaccoNelBrowser(unittest.TestCase):
    """Il pacco è un unico programma JavaScript valido (node lo legge senza errori)."""

    @unittest.skipUnless(shutil.which("node"), "serve node")
    def test_node_legge_il_pacco(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "tutto.js"
            file.write_bytes(static_unico.unisci(OFFICE, PEZZI))
            esito = subprocess.run(["node", "--check", str(file)], capture_output=True, text=True, timeout=60)
        self.assertEqual(esito.returncode, 0, esito.stderr)


if __name__ == "__main__":
    unittest.main()
