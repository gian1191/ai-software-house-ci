"""Prove della rete di sicurezza: rosso per segnalazioni nuove diventa un ordine in fila."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import segnalazioni_dopo_esame as de
from tools import segnalazioni_nuove

MOTIVO = f"OK, con 1 {segnalazioni_nuove.MARCA}"


def esito(stato="rosso", pr=9, motivo=MOTIVO):
    return SimpleNamespace(stato=stato, pr=pr, motivo=motivo)


class DopoEsameTest(unittest.TestCase):
    def test_rosso_per_segnalazioni_mette_in_fila(self):
        with mock.patch.object(de.segnalazioni_ordine, "metti_in_fila", return_value="o.txt") as metti:
            risultato = de.dopo_esame(esito(), "sviluppo", Path("/tmp/runs"), "tok")
        self.assertEqual(risultato, "o.txt")
        metti.assert_called_once_with("sviluppo", 9, Path("/tmp/runs"), "tok")

    def test_non_rosso_non_fa_nulla(self):
        with mock.patch.object(de.segnalazioni_ordine, "metti_in_fila") as metti:
            self.assertIsNone(de.dopo_esame(esito(stato="verde"), "sviluppo", Path("/tmp/runs"), "tok"))
        metti.assert_not_called()

    def test_senza_pr_non_fa_nulla(self):
        with mock.patch.object(de.segnalazioni_ordine, "metti_in_fila") as metti:
            self.assertIsNone(de.dopo_esame(esito(pr=0), "sviluppo", Path("/tmp/runs"), "tok"))
        metti.assert_not_called()

    def test_rosso_per_altro_motivo_non_fa_nulla(self):
        with mock.patch.object(de.segnalazioni_ordine, "metti_in_fila") as metti:
            self.assertIsNone(de.dopo_esame(esito(motivo="test rossi"), "sviluppo", Path("/tmp/runs"), "tok"))
        metti.assert_not_called()

    def test_errore_non_nasconde_il_rosso(self):
        with mock.patch.object(de.segnalazioni_ordine, "metti_in_fila", side_effect=OSError("disco")):
            self.assertIsNone(de.dopo_esame(esito(), "sviluppo", Path("/tmp/runs"), "tok"))

    def test_senza_token_lo_carica(self):
        with mock.patch.object(de.sonar_copertura, "carica_token", return_value="letto") as carica, \
                mock.patch.object(de.segnalazioni_ordine, "metti_in_fila", return_value=None) as metti:
            de.dopo_esame(esito(), "sviluppo", Path("/tmp/runs"))
        carica.assert_called_once_with()
        self.assertEqual(metti.call_args[0][3], "letto")


if __name__ == "__main__":
    unittest.main()
