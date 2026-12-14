"""Il guardiano del land legge il nome del lavoro anche tra virgolette; se non lo legge, blocca (review PR 859)."""
import unittest
from unittest.mock import patch

from tools import revisione_land_firmata as land


def MISURA_CI(_tema):  # B32: commit e impronta del lavoro, qui fissi
    return "c", "i"


class NomiDelLand(unittest.TestCase):
    def test_nome_semplice_o_tra_virgolette(self):
        for comando in ("tools/session_sync.sh land t", 'tools/session_sync.sh land "t"',
                        "tools/session_sync.sh land 't'", 'tools/session_sync.sh land "t" && echo ok',
                        '"tools/session_sync.sh" land t', "tools/session_sync.sh 'land' t",
                        "(cd x; tools/session_sync.sh land t)"):
            with self.subTest(comando=comando):
                self.assertEqual(land.temi_del_land(comando), ["t"])

    def test_nome_che_non_si_legge(self):
        for comando in ("T=t; tools/session_sync.sh land $T", "tools/session_sync.sh land ${T}",
                        "tools/session_sync.sh land $(echo t)", "tools/session_sync.sh land",
                        "tools/session_sync.sh land   ", 'tools/session_sync.sh land "t', "tools/session_sync.sh land t\"",
                        'tools/session_sync.sh land "t"x', "tools/session_sync.sh land t$X",
                        "tools/session_sync.sh land `echo t`", "tools/session_sync.sh land ../t"):
            with self.subTest(comando=comando):
                self.assertEqual(land.temi_del_land(comando), [None])

    def test_ogni_land_del_comando(self):
        self.assertEqual(land.temi_del_land("session_sync.sh land a; session_sync.sh land 'b'"), ["a", "b"])
        self.assertEqual(land.temi_del_land("session_sync.sh landing; session_sync.sh status"), [])

    @patch("tools.revisione_firma.verifica")
    def test_nome_illeggibile_blocca_senza_guardare_le_revisioni(self, verifica):
        risultato = land.controlla("T=t; tools/session_sync.sh land $T", "/r", MISURA_CI, b"k")
        self.assertEqual(risultato, ("blocca", land.NOME_ILLEGGIBILE))
        verifica.assert_not_called()

    @patch("tools.revisione_firma.verifica")
    def test_nome_tra_virgolette_guarda_la_revisione(self, verifica):
        verifica.return_value = (False, "manca")
        risultato = land.controlla('tools/session_sync.sh land "t"', "/r", MISURA_CI, b"k")
        self.assertEqual(risultato[0], "blocca")
        verifica.assert_called_once_with("/r", "t", "c", "i", b"k")

    @patch("tools.revisione_firma.verifica")
    def test_basta_un_land_senza_revisione_per_bloccare(self, verifica):
        verifica.side_effect = lambda radice, tema, *_: (tema == "a", "" if tema == "a" else "manca")
        risultato = land.controlla("session_sync.sh land a && session_sync.sh land b", "/r", MISURA_CI, b"k")
        self.assertIn("'b'", risultato[1])


if __name__ == "__main__":
    unittest.main()
