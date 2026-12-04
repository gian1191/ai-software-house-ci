"""Developer: blocchi già pronti nell'ordine, richieste di lettura del codice, file che l'ordine vieta di toccare."""
import io
from contextlib import redirect_stdout

from tests.test_orchestrator_developer_rami import EDIT, Base

BLOCCHI = "Cambia così:\n" + EDIT


class BlocchiDellOrdineTest(Base):
    def test_i_blocchi_dell_ordine_si_applicano_senza_chiedere_al_modello(self):
        with redirect_stdout(io.StringIO()) as uscita:
            update, chiamate, testo = self.sviluppa([], task=BLOCCHI)
        self.assertEqual(chiamate, [])
        self.assertEqual(testo, "due\n")
        self.assertIn("applico senza chiedere al modello", uscita.getvalue())
        self.assertEqual(update["head_sha"], "abc123")


class RichiesteDiLetturaTest(Base):
    def test_il_developer_chiede_altre_righe_poi_risponde(self):
        with redirect_stdout(io.StringIO()) as uscita:
            update, chiamate, testo = self.sviluppa(["LEGGI: a.txt righe 1-1", EDIT])
        self.assertEqual(len(chiamate), 2)
        ultimo = "\n".join(m["content"] for m in chiamate[1] if isinstance(m.get("content"), str))
        self.assertIn("Righe richieste:", ultimo)
        self.assertIn("chiede di leggere altro codice (1 richieste)", uscita.getvalue())
        self.assertEqual(testo, "due\n")


class SoloFileNuoviTest(Base):
    TASK = "crea SOLO tools/nuovo.py. Non modificare altri file."

    def test_blocchi_su_file_esistenti_tornano_indietro(self):
        with redirect_stdout(io.StringIO()) as uscita:
            update, _, testo = self.sviluppa([EDIT], task=self.TASK)
        self.assertEqual(testo, "uno\n")  # a.txt esiste già e l'ordine vieta di toccarlo
        self.assertIn("L'ordine vieta di toccare: a.txt", uscita.getvalue())


if __name__ == "__main__":
    import unittest
    unittest.main()
