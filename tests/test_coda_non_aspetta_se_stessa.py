"""S19c: con una coda sola per tutto il computer, chi tiene un posto non deve mettersi in fila dietro a sé stesso.

E chi ci sta davanti a lungo (la prova della pubblicazione) lo dice in parole, senza contare l'attesa nel tempo
delle prove.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import load_guard, mutazioni_tutte, promozione_verifica

RADICE = Path(__file__).resolve().parents[1]
# Quello che fa una prova lanciata dagli «errori finti» quando chiede il posto delle suite.
CHIEDE_IL_POSTO = "from tools import load_guard; load_guard.acquire('suite', lower=False).release()"


class ErroriFinti(unittest.TestCase):
    def test_le_prove_lanciate_non_aspettano_il_posto_di_chi_le_lancia(self):
        with tempfile.TemporaryDirectory() as posti, mock.patch.dict(os.environ, {
                "LOAD_GUARD_DIR": posti, "LOAD_GUARD_OFF": "", "LOAD_GUARD_MAX_LOAD": "100000",
                "LOAD_GUARD_MIN_FREE": "0"}):
            tenuto = load_guard._try_take("suite")
            self.addCleanup(tenuto.release)
            esito = mutazioni_tutte.lancia([sys.executable, "-c", CHIEDE_IL_POSTO], RADICE, 30)
        self.assertEqual(esito, "verdi")


class ProvaDellaPubblicazioneInFila(unittest.TestCase):
    def verifica(self, prove):
        """`verifica` con git e compileall finti; `prove(cmd, **k)` fa la parte del lancio in coda."""
        def esegui(cmd, *a, **k):
            if "tools.load_guard" in cmd:
                return prove(cmd, **k)
            for argomento in cmd:
                if argomento.startswith("--prefix="):
                    (Path(argomento[len("--prefix="):]) / "tests").mkdir()
            return subprocess.CompletedProcess(cmd, 0, "", "")

        return promozione_verifica.verifica("albero", esegui=esegui, mirati=False)

    def test_tempo_scaduto_dice_cosa_fare_invece_dell_errore_grezzo(self):
        def prove(cmd, **k):
            raise subprocess.TimeoutExpired(cmd, k["timeout"])

        motivo = self.verifica(prove)
        self.assertIn("attesa in fila compresa", motivo)
        self.assertIn("riprova", motivo)

    def test_l_attesa_in_fila_non_si_mangia_il_tempo_delle_prove(self):
        limiti = []

        def prove(cmd, **k):
            limiti.append(k["timeout"])
            return subprocess.CompletedProcess(cmd, 0, "", "")

        self.assertIsNone(self.verifica(prove))
        # il tempo delle prove lo conta la coda, da quando partono; qui si aggiunge quello passato in fila
        self.assertEqual(limiti, [load_guard.MAX_WAIT + load_guard.secondi_massimi("suite")])


if __name__ == "__main__":
    unittest.main()
