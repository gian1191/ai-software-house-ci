"""Memoria a lungo termine con una collezione Chroma finta: nessun server e nessun modello da scaricare."""
import sys
import types
import unittest
from unittest import mock

from tools import memory as mem

CFG = {"enabled": True, "url": "http://localhost:8000", "k": 2}


class Collezione:
    """Raccoglie le chiamate; le risposte si impostano nei campi."""

    def __init__(self):
        self.chiamate = []
        self.query_risposta = {}
        self.get_risposta = {}
        self.errore = None

    def _vai(self, nome, **kw):
        self.chiamate.append((nome, kw))
        if self.errore:
            raise self.errore

    def upsert(self, **kw):
        self._vai("upsert", **kw)

    def query(self, **kw):
        self._vai("query", **kw)
        return self.query_risposta

    def get(self, **kw):
        self._vai("get", **kw)
        return self.get_risposta

    def update(self, **kw):
        self._vai("update", **kw)

    def add(self, **kw):
        self._vai("add", **kw)


def con(collezione):
    return mock.patch.object(mem, "_get_collection", return_value=collezione)


class TestConnessione(unittest.TestCase):
    def setUp(self):
        self.salvato = (dict(mem._collections), mem._disabled)
        mem._collections.clear()
        mem._disabled = False

    def tearDown(self):
        mem._collections.clear()
        mem._collections.update(self.salvato[0])
        mem._disabled = self.salvato[1]

    def test_si_collega_a_chroma_e_riusa_la_collezione(self):
        coll = object()
        client = mock.Mock()
        client.get_or_create_collection.return_value = coll
        chromadb = types.ModuleType("chromadb")
        chromadb.HttpClient = mock.Mock(return_value=client)
        utils = types.ModuleType("chromadb.utils")
        emb = types.ModuleType("chromadb.utils.embedding_functions")
        emb.DefaultEmbeddingFunction = mock.Mock()
        utils.embedding_functions = emb
        chromadb.utils = utils
        moduli = {"chromadb": chromadb, "chromadb.utils": utils, "chromadb.utils.embedding_functions": emb}
        with mock.patch.dict(sys.modules, moduli):
            self.assertIs(mem._get_collection("http://esempio:9000"), coll)
            self.assertIs(mem._get_collection("http://esempio:9000"), coll)
        chromadb.HttpClient.assert_called_once_with(host="esempio", port=9000)

    def test_se_chroma_non_risponde_la_memoria_si_spegne(self):
        chromadb = types.ModuleType("chromadb")
        chromadb.HttpClient = mock.Mock(side_effect=ConnectionError("giù"))
        utils = types.ModuleType("chromadb.utils")
        emb = types.ModuleType("chromadb.utils.embedding_functions")
        utils.embedding_functions = emb
        moduli = {"chromadb": chromadb, "chromadb.utils": utils, "chromadb.utils.embedding_functions": emb}
        with mock.patch.dict(sys.modules, moduli), self.assertLogs("memory", "WARNING"):
            self.assertIsNone(mem._get_collection("http://x"))
        self.assertTrue(mem._disabled)
        self.assertIsNone(mem._get_collection("http://x"))  # spenta: non riprova


class TestRiassunti(unittest.TestCase):
    def test_riassunto_completo(self):
        testo = mem.session_summary({"task": "T", "approved": True, "cycle": 2, "selection": {"files": ["a.py", "b.py"]},
                                     "feedback": "f" * 700, "visual_report": "v" * 500, "pr_url": "http://pr"})
        self.assertIn("Esito: approvato dopo 2 cicli", testo)
        self.assertIn("File usati: a.py, b.py", testo)
        self.assertIn("Ultimo feedback: " + "f" * 600, testo)
        self.assertNotIn("f" * 601, testo)
        self.assertIn("Test visivi: " + "v" * 400, testo)
        self.assertIn("PR: http://pr", testo)

    def test_riassunto_minimo(self):
        testo = mem.session_summary({})
        self.assertIn("non approvato", testo)
        self.assertIn("nessuno", testo)

    def test_remember_spento_o_senza_sessione(self):
        self.assertFalse(mem.remember({"enabled": False}, "p", {"session": "s"}))
        self.assertFalse(mem.remember(CFG, "p", {}))

    def test_remember_senza_collezione(self):
        with con(None):
            self.assertFalse(mem.remember(CFG, "p", {"session": "s"}))

    def test_remember_salva(self):
        c = Collezione()
        with con(c):
            self.assertTrue(mem.remember(CFG, "p", {"session": "s", "approved": 1}))
        nome, kw = c.chiamate[0]
        self.assertEqual((nome, kw["ids"], kw["metadatas"]), ("upsert", ["s"], [{"project": "p", "approved": True}]))

    def test_remember_con_errore(self):
        c = Collezione()
        c.errore = RuntimeError("no")
        with con(c), self.assertLogs("memory", "WARNING"):
            self.assertFalse(mem.remember(CFG, "p", {"session": "s"}))


class TestRicerche(unittest.TestCase):
    def test_recall_spento_e_senza_collezione(self):
        self.assertEqual(mem.recall({"enabled": False}, "p", "q"), [])
        with con(None):
            self.assertEqual(mem.recall(CFG, "p", "q"), [])

    def test_recall_esclude_la_sessione_corrente_e_taglia_a_k(self):
        c = Collezione()
        c.query_risposta = {"ids": [["s1", "s2", "s3"]], "documents": [["uno", "due", "tre"]]}
        with con(c):
            self.assertEqual(mem.recall(CFG, "p", "q", exclude="s1"), ["due", "tre"])

    def test_recall_con_errore(self):
        c = Collezione()
        c.errore = RuntimeError("no")
        with con(c), self.assertLogs("memory", "WARNING"):
            self.assertEqual(mem.recall(CFG, "p", "q"), [])

    def test_testo_della_lezione(self):
        self.assertEqual(mem.lesson_text({"quando": "A", "lezione": "fai B"}), "Quando A: fai B")

    def test_lessons_spente_o_senza_collezione(self):
        self.assertEqual(mem.lessons({"enabled": False}, "p", "q"), [])
        self.assertEqual(mem.lessons({**CFG, "lessons": False}, "p", "q"), [])
        with con(None):
            self.assertEqual(mem.lessons(CFG, "p", "q"), [])

    def test_lessons_con_e_senza_metadati(self):
        c = Collezione()
        c.query_risposta = {"ids": [["a", "b"]], "documents": [["da", "db"]], "metadatas": [[{"confidenza": 0.8}, None]]}
        with con(c):
            self.assertEqual(mem.lessons(CFG, "p", "q"), [{"id": "a", "text": "da", "confidenza": 0.8},
                                                          {"id": "b", "text": "db", "confidenza": None}])
        c.query_risposta = {"ids": [["a"]], "documents": [["da"]]}
        with con(c):
            self.assertEqual(mem.lessons(CFG, "p", "q"), [{"id": "a", "text": "da", "confidenza": None}])

    def test_lessons_con_errore(self):
        c = Collezione()
        c.errore = RuntimeError("no")
        with con(c), self.assertLogs("memory", "WARNING"):
            self.assertEqual(mem.lessons(CFG, "p", "q"), [])

    def test_strong_lessons_spente_o_senza_collezione(self):
        self.assertEqual(mem.strong_lessons({"enabled": False}, ["p"]), [])
        with con(None):
            self.assertEqual(mem.strong_lessons(CFG, ["p"]), [])

    def test_strong_lessons_ordina_e_limita(self):
        c = Collezione()
        c.get_risposta = {"ids": ["a", "b", "c", "d"], "documents": ["A", "B", "C", "D"],
                          "metadatas": [{"confidenza": 0.7, "visti": 2}, {"confidenza": 0.9, "visti": 1},
                                        {"confidenza": 0.7, "visti": 5}, None]}
        with con(c):
            ids = [r["id"] for r in mem.strong_lessons(CFG, ["p"], limit=3)]
        self.assertEqual(ids, ["b", "c", "a"])

    def test_strong_lessons_con_errore(self):
        c = Collezione()
        c.errore = RuntimeError("no")
        with con(c), self.assertLogs("memory", "WARNING"):
            self.assertEqual(mem.strong_lessons(CFG, ["p"]), [])


class TestSalvaLezione(unittest.TestCase):
    LEZ = {"quando": "A", "lezione": "fai B"}

    def vicina(self, distanza=0.1, confidenza=0.5):
        c = Collezione()
        c.query_risposta = {"ids": [["lez-1"]], "distances": [[distanza]],
                            "metadatas": [[{"confidenza": confidenza, "visti": 2}]]}
        return c

    def test_spenta_o_senza_collezione(self):
        self.assertIsNone(mem.save_lesson({"enabled": False}, "p", self.LEZ, "s"))
        with con(None):
            self.assertIsNone(mem.save_lesson(CFG, "p", self.LEZ, "s"))

    def test_nuova_se_nessuna_e_vicina(self):
        c = Collezione()
        c.query_risposta = {"ids": [[]], "distances": [[]]}
        with con(c):
            self.assertEqual(mem.save_lesson(CFG, "p", self.LEZ, "s"), "nuova")
        nome, kw = c.chiamate[-1]
        self.assertEqual(nome, "add")
        self.assertTrue(kw["ids"][0].startswith("lez-"))
        self.assertEqual(kw["metadatas"][0]["confidenza"], 0.5)

    def test_lontana_resta_nuova(self):
        with con(self.vicina(distanza=0.9)):
            self.assertEqual(mem.save_lesson(CFG, "p", self.LEZ, "s"), "nuova")

    def test_esistente_senza_rafforzare(self):
        c = self.vicina()
        with con(c):
            self.assertEqual(mem.save_lesson(CFG, "p", self.LEZ, "s", reinforce=False), "esistente")
        self.assertEqual([n for n, _ in c.chiamate], ["query"])

    def test_rafforzata(self):
        c = self.vicina(confidenza=0.5)
        with con(c):
            self.assertEqual(mem.save_lesson(CFG, "p", self.LEZ, "s2"), "rafforzata")
        meta = c.chiamate[-1][1]["metadatas"][0]
        self.assertEqual((meta["confidenza"], meta["visti"], meta["ultima_sessione"]), (0.6, 3, "s2"))

    def test_rafforzata_ha_un_tetto_a_0_9(self):
        c = self.vicina(confidenza=0.9)
        with con(c):
            mem.save_lesson(CFG, "p", self.LEZ, "s")
        self.assertEqual(c.chiamate[-1][1]["metadatas"][0]["confidenza"], 0.9)

    def test_smentita_scende(self):
        c = self.vicina(confidenza=0.5)
        with con(c):
            self.assertEqual(mem.save_lesson(CFG, "p", self.LEZ, "s", given=["lez-1"]), "smentita")
        self.assertEqual(c.chiamate[-1][1]["metadatas"][0]["confidenza"], 0.4)

    def test_errore_nel_salvataggio(self):
        c = Collezione()
        c.errore = RuntimeError("no")
        with con(c), self.assertLogs("memory", "WARNING"):
            self.assertIsNone(mem.save_lesson(CFG, "p", self.LEZ, "s"))


if __name__ == "__main__":
    unittest.main()
