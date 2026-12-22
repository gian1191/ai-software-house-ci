"""Rami rimasti scoperti in dodici strumenti piccoli (ordini, link, mypy, nomi, PR, promozione)."""
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import (blocchi_dell_ordine, coda_pubblicazione, da_spezzare_elenco, json_troncato, link_check, mypy_autofix,
                   nomi_vicini, ordini_fermi, pr_aperte_elenco, pr_rilavorate, promozione_elenco, pulizia_fila,
                   copertura_righe_nuove)


def risposta(codice=0, uscita=""):
    return subprocess.CompletedProcess([], codice, stdout=uscita, stderr="")


class RamiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_blocchi_malformati_non_si_applicano(self):
        self.assertIsNone(blocchi_dell_ordine.risposta_dall_ordine("<<<<<<< SEARCH\nsolo questo", self.dir))

    def test_prova_a_mano_della_coda(self):
        righe = Path(coda_pubblicazione.__file__).read_text().splitlines(keepends=True)
        prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
        visti = []

        def filtra(coda, stato, percorso):
            visti.append(stato(999))  # un numero che il finto non conosce
            return coda, []
        spazio = {"__name__": "__main__", "Path": Path, "filtra_coda": filtra, "esito_giro": lambda righe: "ok"}
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), coda_pubblicazione.__file__, "exec"), spazio)
        self.assertEqual(visti, ["UNKNOWN"])
        self.assertIn("da_pubblicare", uscita.getvalue())

    def test_elenco_da_spezzare_con_righe_senza_nome(self):
        percorso = self.dir / "stato.txt"
        percorso.write_text("\n   \n: riga senza nome\n")
        self.assertEqual(da_spezzare_elenco.da_spezzare(percorso), [])

    def test_json_senza_tagli_possibili(self):
        with mock.patch.object(json_troncato, "MAX_TAGLI", 0):
            self.assertIsNone(json_troncato.ripara_json_troncato('{"a": 1, "b"'))

    def test_link_ripetuto_gia_verificato(self):
        testo = "vedi https://github.com/a/b e ancora https://github.com/a/b."
        self.assertEqual(link_check.mark_unverified(testo, lambda _u: 200), testo)

    def test_mypy_riga_fuori_dal_file(self):
        (self.dir / "a.py").write_text("x = 1\n")
        errore = 'a.py:99: error: Incompatible default for argument "x" (default has type "None", argument has type "int")'
        self.assertEqual(mypy_autofix.correggi(errore, self.dir), [])

    def test_nome_senza_vicini(self):
        (self.dir / "a.py").write_text("import m\nm.zzzz()\n")
        (self.dir / "m.py").write_text("def alfa():\n    pass\n")
        self.assertEqual(nomi_vicini.correggi(["a.py:2: m.zzzz non esiste in m.py:"], self.dir), [])

    def test_ordine_fermo_gia_in_main(self):
        (self.dir / "fila-stato.txt").write_text("vecchio: finito boh\n")
        (self.dir / "vecchio.txt").write_text("FILE NUOVO: a.py\n")
        with mock.patch.object(pulizia_fila, "gia_in_main", return_value=(True, "già in main")):
            superati, rimettere = ordini_fermi.piano(self.dir, lambda _p: "x")
        self.assertEqual(superati, [("vecchio", "già in main")])
        self.assertEqual(rimettere, [])

    def test_elenco_pr_con_risposta_che_non_e_una_lista(self):
        pr_aperte_elenco._cache = None
        pr_aperte_elenco._cache_timestamp = 0.0
        try:
            self.assertEqual(pr_aperte_elenco.elenco(esegui=lambda *a, **k: risposta(0, "{}"), ora=lambda: 1e9), [])
        finally:
            pr_aperte_elenco._cache = None
            pr_aperte_elenco._cache_timestamp = 0.0

    def test_pr_rilavorate_riga_che_non_c_entra(self):
        self.assertEqual(pr_rilavorate.spezzate("una riga qualunque", ""), {})

    def test_promozione_senza_elenco_dopo_l_ultima(self):
        risposte = [risposta(0, "Promozione da sviluppo abc1234 altro\n"), risposta(1)]
        esegui = mock.MagicMock(side_effect=risposte)
        self.assertEqual(promozione_elenco.modifiche(esegui=esegui), [])

    def test_differenze_rispetto_a_una_base(self):
        finto = risposta(0, "diff --git a b\n")
        with mock.patch.object(copertura_righe_nuove.workspace, "lancia_git", return_value=finto), \
                mock.patch.object(copertura_righe_nuove.riferimento_git, "sicuro", side_effect=lambda b: b):
            self.assertEqual(copertura_righe_nuove.diff_rispetto("origin/main"), "diff --git a b\n")


if __name__ == "__main__":
    unittest.main()
