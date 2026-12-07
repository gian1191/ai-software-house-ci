import tempfile
import unittest
from pathlib import Path

from tools import fila_precedenza, fila_prossimo


class AlternatiTest(unittest.TestCase):
    def test_cinque_rifacimenti_e_due_normali(self):
        righe = ["rilavora-1.txt", "rilavora-2.txt", "rilavora-3.txt", "rilavora-4.txt", "rilavora-5.txt",
                 "ux/a.txt", "ux/b.txt"]
        atteso = ["rilavora-1.txt", "rilavora-2.txt", "rilavora-3.txt", "ux/a.txt",
                  "rilavora-4.txt", "rilavora-5.txt", "ux/b.txt"]
        self.assertEqual(fila_precedenza.alternati(righe), atteso)

    def test_senza_rifacimenti_l_ordine_non_cambia(self):
        righe = ["a.txt", "b.txt", "c.txt"]
        self.assertEqual(fila_precedenza.alternati(righe), righe)

    def test_righe_vuote_e_commenti_non_contano(self):
        self.assertEqual(fila_precedenza.alternati(["# nota", "", "a.txt", "rilavora-1.txt"]),
                         ["rilavora-1.txt", "a.txt"])

    def test_ogni_cambia_il_ritmo(self):
        righe = ["rilavora-1.txt", "rilavora-2.txt", "a.txt", "b.txt"]
        self.assertEqual(fila_precedenza.alternati(righe, ogni=1),
                         ["rilavora-1.txt", "a.txt", "rilavora-2.txt", "b.txt"])

    def test_stanco_dopo_due_avvii(self):
        stato = ["rilavora-x: avviato 2026-12-01 10:00:00", "rilavora-x: finito 2026-12-01 10:30:00 ❌",
                 "rilavora-x: avviato 2026-12-02 10:00:00"]
        self.assertTrue(fila_precedenza.stanco("rilavora-x.txt", stato))
        self.assertFalse(fila_precedenza.stanco("rilavora-x.txt", stato[:2]))
        self.assertFalse(fila_precedenza.stanco("a.txt", stato))

    def test_ogni_dal_file(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(fila_precedenza.ogni_da_file(Path(cartella)), 3)
            (Path(cartella) / "rifacimenti-ogni.txt").write_text("2\n", encoding="utf-8")
            self.assertEqual(fila_precedenza.ogni_da_file(Path(cartella)), 2)
            (Path(cartella) / "rifacimenti-ogni.txt").write_text("boh\n", encoding="utf-8")
            self.assertEqual(fila_precedenza.ogni_da_file(Path(cartella)), 3)


class ProssimoConAlternatiTest(unittest.TestCase):
    def _fila(self, n_rif):
        return [f"rilavora-{i}.txt" for i in range(n_rif)] + ["ux/nuovo.txt"]

    def test_dopo_tre_rifacimenti_parte_il_nuovo(self):
        fila = self._fila(5)
        stato = []
        scelti = []
        for _ in range(4):
            scelto = fila_prossimo.prossimo(fila, stato)
            scelti.append(scelto)
            stato.append(f"{fila_prossimo.nome_ordine(scelto)}: avviato 2026-12-07 10:00:00")
            stato.append(f"{fila_prossimo.nome_ordine(scelto)}: finito 2026-12-07 10:10:00 ✅ ok")
        self.assertEqual(scelti, ["rilavora-0.txt", "rilavora-1.txt", "rilavora-2.txt", "ux/nuovo.txt"])

    def test_rifacimento_con_due_avvii_non_passa_davanti(self):
        stato = ["rilavora-0: avviato 2026-12-01 10:00:00", "rilavora-0: finito 2026-12-01 10:10:00 ❌",
                 "rilavora-0: avviato 2026-12-02 10:00:00", "rilavora-0: finito 2026-12-02 10:10:00 ❌"]
        fila = ["ux/nuovo.txt", "rilavora-0.txt", "rilavora-1.txt"]
        self.assertEqual(fila_prossimo.prossimo(fila, stato), "rilavora-1.txt")
        # lo stanco resta in fila come riga normale, dopo il nuovo
        self.assertEqual(fila_prossimo.prossimo(["ux/nuovo.txt", "rilavora-0.txt"], stato, ogni=3), "ux/nuovo.txt")

    def _lancia(self, fila, stato, volte, esito="❌ bocciato"):
        scelti = []
        for _ in range(volte):
            scelto = fila_prossimo.prossimo(fila, stato)
            if not scelto:
                break
            scelti.append(scelto)
            nome = fila_prossimo.nome_ordine(scelto)
            stato.append(f"{nome}: avviato 2026-12-07 10:00:00")
            stato.append(f"{nome}: finito 2026-12-07 10:10:00 {esito}")
        return scelti

    def test_rifacimenti_sempre_bocciati_il_nuovo_parte_entro_tre_lanci(self):
        fila = [f"rilavora-{i}.txt" for i in range(6)] + ["ux/nuovo.txt"]
        scelti = self._lancia(fila, [], 4)
        self.assertIn("ux/nuovo.txt", scelti[:4])
        self.assertEqual(scelti.index("ux/nuovo.txt"), 3)

    def test_stanchi_non_rubano_il_posto_ai_nuovi(self):
        stato = []
        for i in range(4):  # 4 stanchi: già provati 2 volte
            stato += [f"rilavora-s{i}: avviato 2026-12-01 10:00:00", f"rilavora-s{i}: finito 2026-12-01 10:10:00 ❌",
                      f"rilavora-s{i}: avviato 2026-12-02 10:00:00", f"rilavora-s{i}: finito 2026-12-02 10:10:00 ❌"]
        stato += ["ux-vecchio: avviato 2026-12-03 10:00:00", "ux-vecchio: finito 2026-12-03 10:10:00 ✅ ok"]
        fila = [f"rilavora-s{i}.txt" for i in range(4)] + [f"rilavora-f{i}.txt" for i in range(12)] + ["ux/nuovo.txt"]
        scelti = self._lancia(fila, stato, 4, esito="✅ ok")
        self.assertEqual(scelti, ["rilavora-f0.txt", "rilavora-f1.txt", "rilavora-f2.txt", "ux/nuovo.txt"])

    def test_servizi_non_pronti_non_rendono_stanco(self):
        stato = ["rilavora-x: avviato 1", "rilavora-x: finito 1 Servizi non pronti",
                 "rilavora-x: avviato 2", "rilavora-x: finito 2 Servizi non pronti"]
        self.assertFalse(fila_precedenza.stanco("rilavora-x.txt", stato))

    def test_senza_rifacimenti_niente_cambia(self):
        self.assertEqual(fila_prossimo.prossimo(["a.txt", "b.txt"], []), "a.txt")


if __name__ == "__main__":
    unittest.main()
