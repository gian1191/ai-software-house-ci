"""Regola: un ordine che non parte non consuma tentativi, avvisa e riparte da solo quando si può."""
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import (esito_interrotta, fila_non_partiti, fila_prossimo, ordine_da_eseguire, ordine_dipendenze,
                   ordine_import_mancanti)

ORDINE = """FILE NUOVO `tools/nuovo.py`, con questo contenuto esatto:
from tools import nuovo, vecchio
"""
ADESSO = datetime(2026, 12, 5, 16, 0, 0)
LOG = "⏸️ Ordine non partito: importa moduli che non ci sono: tools/vecchio.py.\n"


def git(radice, *argomenti):
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=prova", *argomenti], cwd=radice,
                   check=True, capture_output=True)


class RegolaOrdiniNonPartiti(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        self.ordini = self.radice / "runs" / "ordini"
        self.ordini.mkdir(parents=True)

    def _vecchio_solo_su_sviluppo(self):
        git(self.radice, "init", "-q", "-b", "main")
        git(self.radice, "commit", "-q", "--allow-empty", "-m", "inizio")
        (self.radice / "tools").mkdir()
        (self.radice / "tools" / "vecchio.py").write_text("x = 1\n", encoding="utf-8")
        git(self.radice, "add", "tools")
        git(self.radice, "commit", "-q", "-m", "vecchio")
        git(self.radice, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        git(self.radice, "reset", "-q", "--hard", "HEAD~1")

    def test_file_nuovo_riconosciuto_in_tutti_e_due_i_modi(self):
        for testo in ("FILE NUOVO: tools/a.py", "FILE NUOVO `tools/a.py`, così:", "FILE NUOVO: `tools/a.py`"):
            self.assertEqual(ordine_dipendenze.file_nuovi(testo), ["tools/a.py"], testo)
        self.assertEqual(ordine_dipendenze.file_nuovi("il FILE NUOVO va in tools"), [])

    def test_i_file_si_cercano_sul_ramo_di_lavoro_non_nella_cartella(self):
        self._vecchio_solo_su_sviluppo()
        ramo = ordine_dipendenze.ramo_di_lavoro(self.radice)
        self.assertEqual(ramo, "sviluppo")
        self.assertEqual(ordine_import_mancanti.moduli_mancanti(ORDINE, self.radice, ramo), [])
        self.assertEqual(ordine_import_mancanti.moduli_mancanti(ORDINE, self.radice), ["tools/vecchio.py"])
        self.assertTrue(ordine_dipendenze.gia_fatto("FILE NUOVO: tools/vecchio.py", self.radice, ramo))

    def test_non_partito_non_consuma_tentativi(self):
        esito = esito_interrotta.riga_esito(LOG)
        self.assertTrue(esito.startswith(ordine_da_eseguire.NON_PARTITO), esito)
        stato = ["a: avviato x", f"a: finito x {esito}"] * 5
        self.assertTrue(ordine_da_eseguire.da_eseguire("a", stato, 2))
        self.assertTrue(esito_interrotta.riga_esito("✅ Ordine non partito: già fatto.\n").startswith("✅"))
        self.assertEqual(esito_interrotta.riga_esito("niente\n"), "")

    def test_avvii_bruciati_si_recuperano_una_volta(self):
        stato = self.ordini / "fila-stato.txt"
        stato.write_text("a: avviato x\na: finito x \n" * 2, encoding="utf-8")
        (self.ordini / "fila-a.log").write_text(LOG, encoding="utf-8")
        self.assertFalse(ordine_da_eseguire.da_eseguire("a", stato.read_text(encoding="utf-8").splitlines(), 2))
        nomi = fila_non_partiti.recupera(["# b.txt", "a.txt"], stato, self.ordini, fila_prossimo.nome_ordine, ADESSO)
        self.assertEqual(nomi, ["a"])
        self.assertTrue(ordine_da_eseguire.da_eseguire("a", stato.read_text(encoding="utf-8").splitlines(), 2))
        self.assertEqual(fila_non_partiti.recupera(["a.txt"], stato, self.ordini, fila_prossimo.nome_ordine), [])

    def test_ordine_fermo_saltato_con_avviso_e_ripreso_quando_si_puo(self):
        (self.ordini / "a.txt").write_text(ORDINE, encoding="utf-8")
        (self.ordini / "b.txt").write_text("niente da aspettare", encoding="utf-8")
        fermo = fila_non_partiti.guardia(self.ordini, self.radice)
        with mock.patch.object(fila_non_partiti, "avvisa") as avviso:
            self.assertEqual(fila_prossimo.prossimo(["a.txt", "b.txt"], [], fermo=fermo), "b.txt")
        avviso.assert_called_once_with(self.ordini, "a.txt", "tools/vecchio.py")
        (self.radice / "tools").mkdir()
        (self.radice / "tools" / "vecchio.py").write_text("x = 1\n", encoding="utf-8")
        self.assertEqual(fila_prossimo.prossimo(["a.txt", "b.txt"], [], fermo=fermo), "a.txt")

    def test_un_avviso_al_giorno(self):
        finto = mock.Mock()
        self.assertTrue(fila_non_partiti.avvisa(self.ordini, "a.txt", "x", ADESSO, finto))
        self.assertFalse(fila_non_partiti.avvisa(self.ordini, "a.txt", "x", ADESSO, finto))
        self.assertEqual(finto.call_count, 1)
        rotto = mock.Mock(side_effect=OSError)
        self.assertFalse(fila_non_partiti.avvisa(self.ordini, "b.txt", "x", ADESSO, rotto))

    def test_la_fila_vera_usa_recupero_e_guardia(self):
        (self.radice / "start_house.py").write_text("", encoding="utf-8")
        ordini = self.radice / "runs" / "ordini"
        (ordini / "fila.txt").write_text("a.txt\n", encoding="utf-8")
        (ordini / "a.txt").write_text("niente", encoding="utf-8")
        (ordini / "fila-stato.txt").write_text("a: avviato x\na: finito x \n" * 2, encoding="utf-8")
        (ordini / "fila-a.log").write_text(LOG, encoding="utf-8")
        with mock.patch.object(fila_prossimo.percorso_sicuro, "dentro", Path), \
                mock.patch.object(fila_prossimo.servizi_fila, "pronti", return_value=True), \
                mock.patch.object(fila_prossimo.fila_appesi, "chiudi"), \
                mock.patch("builtins.print") as stampa:
            fila_prossimo.main(["x", str(ordini / "fila.txt"), str(ordini / "fila-stato.txt")])
        stampa.assert_called_once_with("a.txt")


if __name__ == "__main__":
    unittest.main()
