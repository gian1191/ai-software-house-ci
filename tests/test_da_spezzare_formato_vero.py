import tempfile
import unittest
from pathlib import Path

from tools import da_spezzare_elenco

BOCCIATO = "ordine-x: finito 2026-11-20 01:30:00 ⚠️ non approvato entro i cicli massimi dopo 7 cicli (sessione 'a')"


class DaSpezzareFormatoVeroTest(unittest.TestCase):
    def registro(self, righe):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        percorso = Path(cartella.name) / "fila-stato.txt"
        percorso.write_text("\n".join(righe) + "\n", encoding="utf-8")
        return percorso

    def test_nome_senza_due_punti(self):
        percorso = self.registro(["ordine-x: avviato 2026-11-20 01:00:00", BOCCIATO])
        self.assertEqual(da_spezzare_elenco.nomi(percorso), ["ordine-x"])

    def test_due_bocciature_nel_registro_vero_si_spezza(self):
        percorso = self.registro(["ordine-x: avviato 2026-11-20 01:00:00", BOCCIATO,
                                  "ordine-x: avviato 2026-11-20 02:00:00", BOCCIATO])
        self.assertEqual(da_spezzare_elenco.da_spezzare(percorso), ["ordine-x"])

    def test_una_sola_bocciatura_non_si_spezza(self):
        percorso = self.registro(["ordine-x: avviato 2026-11-20 01:00:00", BOCCIATO])
        self.assertEqual(da_spezzare_elenco.da_spezzare(percorso), [])

    def test_rilavora_pr_si_spezza_alla_prima(self):
        riga = BOCCIATO.replace("ordine-x", "rilavora-pr-9")
        percorso = self.registro([riga])
        self.assertEqual(da_spezzare_elenco.da_spezzare(percorso), ["rilavora-pr-9"])


if __name__ == "__main__":
    unittest.main()
