"""revisore_revisiona (errori di Claude e firma), doc_costanti e hook documentazione."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import doc_costanti, revisore_revisiona as rr
from tools.hooks import documentazione


class Revisiona(unittest.TestCase):
    def esegui(self, chiama, diff=("c1", "diff"), vuoti=False, **patch):
        with mock.patch.object(rr, "diff_del_ramo", return_value=diff), \
                mock.patch.object(rr.pr_solo_vuoti, "solo_file_vuoti", return_value=vuoti), \
                mock.patch.object(rr.revisore_testo, "messaggi", return_value=[]):
            return rr.revisiona("/r", "t", "q", chiama=chiama, raccogli=lambda *a: {})

    def test_nessuna_differenza(self):
        self.assertEqual(self.esegui(None, diff=("c1", "")), (False, "nessuna differenza da rivedere"))

    def test_claude_non_risponde_subito_o_al_secondo_tentativo(self):
        def giù(*_):
            raise RuntimeError("no")
        self.assertIn("non risponde", self.esegui(giù)[1])
        chiamate = [ "senza verdetto" ]

        def prima_ok_poi_giù(*_):
            if chiamate:
                return chiamate.pop()
            raise RuntimeError("no")
        self.assertIn("non risponde", self.esegui(prima_ok_poi_giù)[1])

    def test_nessun_verdetto_neanche_dopo_il_promemoria(self):
        self.assertIn("non ha dato un verdetto", self.esegui(lambda *_: "chiacchiere")[1])

    def test_senza_chiave_di_firma(self):
        with mock.patch.object(rr, "ha_verdetto", return_value=True), \
                mock.patch.object(rr.revisore_testo, "leggi_verdetto", return_value={"approvato": True, "feedback": "ok"}), \
                mock.patch.object(rr.revisore_controlli, "tutto_ok", return_value=False), \
                mock.patch.object(rr.revisione_firma, "leggi_chiave", return_value=None):
            self.assertEqual(self.esegui(lambda *_: "x"), (False, "Impossibile ottenere la chiave di firma"))


class DocCostanti(unittest.TestCase):
    def test_valore_non_letterale_e_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "m.py").write_text("A = [x for x in range(3)]\nB = 4\n")
            self.assertIsNone(doc_costanti.valore(radice, "m.py", "A"))
            self.assertEqual(doc_costanti.valore(radice, "m.py", "B"), 4)
            with mock.patch("sys.stdout", new_callable=io.StringIO) as uscita, \
                    mock.patch.object(doc_costanti, "TABELLA", (("m.py", "A", "d.md"),)), \
                    mock.patch.object(doc_costanti.disallineati, "__defaults__", ((("m.py", "A", "d.md"),),)):
                self.assertEqual(doc_costanti.main([], radice), 1)
            self.assertIn("non trovo il valore", uscita.getvalue())
            with mock.patch.object(doc_costanti, "disallineati", return_value=[]):
                self.assertEqual(doc_costanti.main([], radice), 0)


class HookDocumentazione(unittest.TestCase):
    def test_comando_estraneo_e_comando_con_file_cambiati(self):
        self.assertIsNone(documentazione.da_evento({"tool_input": {"command": "ls"}, "cwd": "."}))
        evento = {"tool_input": {"command": "tools/session_sync.sh land tema"}, "cwd": "."}
        with mock.patch.object(documentazione.comune, "campo", return_value="tools/session_sync.sh land tema"), \
                mock.patch.object(documentazione.comune, "riferimento", return_value="origin/main"), \
                mock.patch.object(documentazione.comune, "git", return_value="tools/x.py\ndocs/a.md"):
            azione, motivo = documentazione.da_evento(evento)
        self.assertEqual(azione, "blocca")
        self.assertIn("documentazione tecnica", motivo)


if __name__ == "__main__":
    unittest.main()
