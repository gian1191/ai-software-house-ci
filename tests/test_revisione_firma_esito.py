"""La firma del Revisore copre anche il verdetto: un «no» non diventa «sì» cambiando una parola nel file (B02)."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.revisione_firma import firma, scrivi, verifica

CHIAVE = b"k" * 32


class FirmaCopreEsito(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self._cartella.cleanup)
        self.radice = self._cartella.name
        self.file = Path(self.radice) / "runs" / "revisioni" / "tema.json"

    def _scrivi(self, esito):
        scrivi(self.radice, "tema", "c1", "i1", esito, CHIAVE)

    def _cambia(self, cambio):
        dati = json.loads(self.file.read_text(encoding="utf-8"))
        cambio(dati)
        self.file.write_text(json.dumps(dati), encoding="utf-8")

    def _verifica(self, tema="tema"):
        return verifica(self.radice, tema, "c1", "i1", CHIAVE)

    def test_approvata_e_intatta_passa(self):
        self._scrivi({"approvato": True, "feedback": "bene"})
        self.assertEqual(self._verifica(), (True, ""))
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8"))["versione"], 2)

    def test_bocciata_cambiata_in_approvata_a_mano_e_rifiutata(self):
        self._scrivi({"approvato": False, "feedback": "no"})
        self._cambia(lambda d: d["esito"].update(approvato=True))
        self.assertEqual(self._verifica(), (False, "la firma non coincide: il file è stato manomesso"))

    def test_altro_campo_dell_esito_cambiato_e_rifiutato(self):
        self._scrivi({"approvato": True, "feedback": "bene"})
        self._cambia(lambda d: d["esito"].update(feedback="altro"))
        self.assertFalse(self._verifica()[0])
        self.assertIn("manomesso", self._verifica()[1])

    def test_campo_aggiunto_all_esito_e_rifiutato(self):
        self._scrivi({"approvato": True})
        self._cambia(lambda d: d["esito"].update(nota="in più"))
        self.assertIn("manomesso", self._verifica()[1])

    def test_ordine_delle_chiavi_non_conta(self):
        self._scrivi({"approvato": True, "a": 1, "z": 2})
        self._cambia(lambda d: d.update(esito={"z": 2, "a": 1, "approvato": True}))
        self.assertEqual(self._verifica(), (True, ""))

    def test_tema_del_file_diverso_da_quello_chiesto_e_rifiutato(self):
        scrivi(self.radice, "altro", "c1", "i1", {"approvato": True}, CHIAVE)
        (Path(self.radice) / "runs" / "revisioni" / "altro.json").rename(self.file)
        ok, motivo = self._verifica()
        self.assertFalse(ok)
        self.assertIn("'altro'", motivo)

    def test_esito_testo_o_lista_e_file_rotto(self):
        for esito in ("approvato", ["approvato"], None, 1):
            with self.subTest(esito=esito):
                self._scrivi({"approvato": True})
                self._cambia(lambda d, e=esito: d.update(esito=e))
                self.assertEqual(self._verifica(), (False, "il file della revisione è rotto"))

    def test_campi_non_testo_sono_file_rotto(self):
        for campo in ("tema", "commit", "impronta", "firma"):
            with self.subTest(campo=campo):
                self._scrivi({"approvato": True})
                self._cambia(lambda d, c=campo: d.update({c: ["x"]}))
                self.assertEqual(self._verifica(), (False, "il file della revisione è rotto"))

    def test_firma_con_lettere_accentate_e_manomessa_senza_eccezioni(self):
        self._scrivi({"approvato": True})
        self._cambia(lambda d: d.update(firma="è" * 64))
        self.assertIn("manomesso", self._verifica()[1])

    def test_file_fatto_per_far_cadere_la_verifica_e_rotto(self):
        """Carattere spezzato o annidamento enorme: la verifica dice no, non solleva (il guardiano lascerebbe passare)."""
        cartella = self.file.parent
        cartella.mkdir(parents=True, exist_ok=True)
        base = '{"versione":2,"tema":"tema","commit":"c1","impronta":"i1","firma":"00","esito":%s}'
        for esito in ('{"approvato":true,"f":"\\ud800"}', "[" * 100000 + "]" * 100000,
                      '{"approvato":true,"f":' + "[" * 100000 + "]" * 100000 + "}"):
            with self.subTest(esito=esito[:30]):
                self.file.write_text(base % esito, encoding="utf-8")
                self.assertEqual(self._verifica(), (False, "il file della revisione è rotto"))
        for campo in ("tema", "commit", "impronta", "firma"):
            with self.subTest(campo=campo):
                dati = {"versione": 2, "tema": "tema", "commit": "c1", "impronta": "i1", "firma": "00",
                        "esito": {"approvato": True}}
                dati[campo] = "\ud800"
                self.file.write_text(json.dumps(dati), encoding="utf-8")
                self.assertEqual(self._verifica(), (False, "il file della revisione è rotto"))

    def test_file_senza_versione_o_versione_1_firma_vecchia(self):
        for cambio in (lambda d: d.pop("versione"), lambda d: d.update(versione=1)):
            with self.subTest():
                self._scrivi({"approvato": True})
                self._cambia(cambio)
                self.assertEqual(self._verifica(),
                                 (False, "revisione fatta con la firma vecchia: rilancia il Revisore"))

    def test_firma_vecchia_senza_esito_non_vale_piu(self):
        """Un file scritto prima di B02 (versione 1, firma senza esito) è rifiutato anche se gli si mette versione 2."""
        self._scrivi({"approvato": True})
        import hashlib
        import hmac
        vecchia = hmac.new(CHIAVE, b"tema\nc1\ni1", hashlib.sha256).hexdigest()
        self._cambia(lambda d: d.update(firma=vecchia))
        self.assertIn("manomesso", self._verifica()[1])

    def test_approvato_deve_essere_proprio_vero(self):
        """Solo `true` approva: un «sì» scritto come testo o un campo mancante è una bocciatura."""
        for esito in ({"approvato": "sì"}, {"approvato": 1}, {}):
            with self.subTest(esito=esito):
                self._scrivi(esito)
                self.assertEqual(self._verifica(), (False, "il Revisore ha bocciato: correggi e rilancia"))

    def test_firma_cambia_con_l_esito(self):
        self.assertNotEqual(firma(CHIAVE, "t", "c", "i", {"approvato": False}),
                            firma(CHIAVE, "t", "c", "i", {"approvato": True}))
        self.assertEqual(firma(CHIAVE, "t", "c", "i", {"a": 1, "b": 2}),
                         firma(CHIAVE, "t", "c", "i", {"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
