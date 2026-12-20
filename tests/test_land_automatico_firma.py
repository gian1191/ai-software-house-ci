"""G55: anche la pubblicazione automatica chiede la firma del Revisore prima del land, come le altre due strade.

Con l'interruttore della firma acceso (runs/revisione-land.txt dice «acceso») il Revisore della casa rivede il lavoro
subito prima di `session_sync.sh land`: senza la sua firma ci si ferma con una frase chiara, con la firma si pubblica.
Con l'interruttore spento tutto va come prima e il Revisore non viene chiamato.
"""
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from tools import land_automatico as la

WT = Path("/finto/work/tema")


class EsecutoreFinto:
    """Risponde a ogni comando: la prima voce il cui testo è nel comando decide (rc, stdout, stderr). Tiene tutto."""

    def __init__(self, risposte):
        self.risposte = risposte
        self.chiamate = []

    def __call__(self, cmd, **kw):
        testo = " ".join(str(c) for c in cmd)
        self.chiamate.append((testo, kw))
        for chiave, (rc, out, err) in self.risposte:
            if chiave in testo:
                return subprocess.CompletedProcess(cmd, rc, out, err)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def indice(self, pezzo: str) -> list[int]:
        return [i for i, (testo, _) in enumerate(self.chiamate) if pezzo in testo]


VERDE = [("tools.controlli_pubblici", (0, "True\n", "")), ("rev-parse HEAD", (0, "abc123\n", ""))]
BOCCIATO = ("tools.revisore_cli", (1, "Revisione NON approvata: manca una prova\n", ""))


class ConCasaFinta(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name)
        toppa = mock.patch.object(la, "RADICE", self.casa)
        toppa.start()
        self.addCleanup(toppa.stop)

    def interruttore(self, testo: str) -> None:
        (self.casa / "runs").mkdir(exist_ok=True)
        (self.casa / "runs" / "revisione-land.txt").write_text(testo, encoding="utf-8")

    def giro(self, risposte):
        e, avvisi = EsecutoreFinto(risposte), []
        errori = io.StringIO()
        with redirect_stderr(errori):
            esito = la.lavora("t", "sviluppo", WT, e, lambda s: None, lambda *a: avvisi.append(a))
        return esito, e, avvisi, errori.getvalue()


class InterruttoreAcceso(ConCasaFinta):
    def setUp(self):
        super().setUp()
        self.interruttore("acceso\n")

    def test_senza_firma_si_ferma_con_una_frase_chiara(self):
        esito, e, avvisi, errori = self.giro([BOCCIATO, *VERDE])
        self.assertEqual(esito, "land-fallito")
        self.assertEqual(e.indice("tools/session_sync.sh"), [], "senza firma il land non parte")
        self.assertEqual(avvisi, [("land-fallito", la.NON_FIRMATO)])
        self.assertIn("Revisore", la.NON_FIRMATO)
        self.assertIn("manca una prova", errori, "nel registro resta il perché del Revisore")

    def test_con_la_firma_passa(self):
        esito, e, avvisi, _ = self.giro(VERDE)
        self.assertEqual((esito, avvisi), ("fatto", [("fatto", "")]))
        revisore, land = e.indice("tools.revisore_cli"), e.indice("tools/session_sync.sh land t")
        self.assertEqual((len(revisore), len(land)), (1, 1))
        self.assertLess(revisore[0], land[0], "la firma viene prima del land")
        self.assertLess(e.indice("rebase origin/sviluppo")[-1], revisore[0], "si firma il commit già rimesso in cima")

    def test_il_revisore_e_quello_della_casa(self):
        _, e, _, _ = self.giro(VERDE)
        testo, kw = e.chiamate[e.indice("tools.revisore_cli")[0]]
        self.assertTrue(testo.startswith(f"{la.PY} -P -m tools.revisore_cli t --richiesta "), testo)
        self.assertEqual(kw["cwd"], str(self.casa))
        self.assertEqual(kw["env"]["PYTHONPATH"], str(self.casa))
        self.assertNotIn("REVISORE_CHIAVE", kw["env"])

    def test_chiave_portata_da_fuori_non_arriva_al_revisore(self):
        with mock.patch.dict("os.environ", {"REVISORE_CHIAVE": "/altrove/chiave", "PYTHONPATH": "/altrove"}):
            _, e, _, _ = self.giro(VERDE)
        _, kw = e.chiamate[e.indice("tools.revisore_cli")[0]]
        self.assertNotIn("REVISORE_CHIAVE", kw["env"])
        self.assertEqual(kw["env"]["PYTHONPATH"], str(self.casa))

    def test_ogni_giro_rifirma_il_suo_commit(self):
        conflitto = ("tools/session_sync.sh", (1, "", "conflitto vero nel rebase"))
        esito, e, _, _ = self.giro([conflitto, *VERDE])
        self.assertEqual(esito, "land-fallito")
        self.assertEqual(len(e.indice("tools.revisore_cli")), la.GIRI)


class InterruttoreSpento(ConCasaFinta):
    def test_senza_foglio_passa_come_oggi(self):
        esito, e, avvisi, _ = self.giro([BOCCIATO, *VERDE])
        self.assertEqual((esito, avvisi), ("fatto", [("fatto", "")]))
        self.assertEqual(e.indice("tools.revisore_cli"), [])
        self.assertEqual(len(e.indice("tools/session_sync.sh land t")), 1)

    def test_spento_scritto_passa_come_oggi(self):
        self.interruttore("spento\n")
        esito, e, _, _ = self.giro([BOCCIATO, *VERDE])
        self.assertEqual(esito, "fatto")
        self.assertEqual(e.indice("tools.revisore_cli"), [])


class LetturaInterruttore(ConCasaFinta):
    """Letto come session_sync.sh (K95 nota 4): maiuscole e spazi non contano, una parola sconosciuta vale spento."""

    def test_maiuscole_e_spazi_non_contano(self):
        for testo in ("acceso", " ACCESO \n", "Acc eso\r\n", "\tacceso\n\n"):
            with self.subTest(testo=testo):
                self.interruttore(testo)
                self.assertTrue(la.firma_accesa())

    def test_ogni_altra_parola_e_spento(self):
        for testo in ("", "spento", "accesa", "acceso!", "no"):
            with self.subTest(testo=testo):
                self.interruttore(testo)
                self.assertFalse(la.firma_accesa())

    def test_foglio_che_non_si_legge_e_spento(self):
        self.assertFalse(la.firma_accesa())  # non c'è
        (self.casa / "runs" / "revisione-land.txt").mkdir(parents=True)  # c'è, ma è una cartella
        self.assertFalse(la.firma_accesa())


if __name__ == "__main__":
    unittest.main()
