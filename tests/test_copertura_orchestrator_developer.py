"""Rami del Developer ancora scoperti: aiuti mirati dopo i controlli, immagini, blocchi già presenti."""
from unittest import mock

import orchestrator as orch
from tests.test_orchestrator_developer_rami import EDIT, Base


def istruzione(chiamate):
    return "\n".join(m["content"] for m in chiamate[0] if isinstance(m.get("content"), str))


class AiutiDopoIControlliTest(Base):
    def test_ogni_aiuto_mirato_entra_nell_istruzione(self):
        patch = [
            mock.patch.object(orch.sintassi_rotta, "azzera", return_value=["a.txt"]),
            mock.patch.object(orch.sintassi_rotta, "istruzione", return_value="SINTASSI-X"),
            mock.patch.object(orch.api_reale_moduli, "istruzione", return_value="API-X"),
            mock.patch.object(orch.ricette_mypy, "istruzione", return_value="MYPY-X"),
            mock.patch.object(orch.errori_ripetuti, "ripetuti", return_value=["f"]),
            mock.patch.object(orch.errori_ripetuti, "istruzione", return_value="RIPETUTO-X"),
            mock.patch.object(orch.errori_famiglie, "ripetuta", return_value="fam"),
            mock.patch.object(orch.errori_famiglie, "istruzione", return_value="FAMIGLIA-X"),
            mock.patch.object(orch.riscrittura_sicura, "non_scende", return_value=True),
            mock.patch.object(orch.riscrittura_sicura, "file_citati", return_value=["a.txt"]),
            mock.patch.object(orch.riscrittura_sicura, "istruzione_riscrittura", return_value="RISCRIVI-X"),
        ]
        for p in patch:
            p.start()
            self.addCleanup(p.stop)
        _, chiamate, _ = self.sviluppa([EDIT], checks_failed=True, feedback="a.txt:1: errore")
        testo = istruzione(chiamate)
        for marca in ("SINTASSI-X", "API-X", "MYPY-X", "RIPETUTO-X", "FAMIGLIA-X", "RISCRIVI-X"):
            self.assertIn(marca, testo)

    def test_primo_ciclo_cita_moduli_simili_e_nomi_veri(self):
        with mock.patch.object(orch.moduli_simili, "istruzione", return_value="SIMILE-X"), \
                mock.patch.object(orch.api_reale_moduli, "api_citata", return_value="NOMI-X"):
            _, chiamate, _ = self.sviluppa([EDIT])
        testo = istruzione(chiamate)
        self.assertIn("SIMILE-X", testo)
        self.assertIn("NOMI-X", testo)


class BlocchiGiaPresentiTest(Base):
    def test_tutto_gia_applicato_non_committa(self):
        with mock.patch.object(orch.blocchi_gia_presenti, "togli_gia_presenti", return_value=([], ["a.txt"])):
            update, _, testo = self.sviluppa([EDIT])
        self.assertEqual(testo, "uno\n")
        self.assertNotEqual(update.get("edit_error"), "nessun blocco applicato")


class ImmaginiTest(Base):
    def test_richieste_di_immagini_si_esaudiscono(self):
        import tools.imagegen as ig
        with mock.patch.object(ig, "parse_image_requests", return_value=[("img/h.png", "alt")]), \
                mock.patch.object(ig, "align_with_task", side_effect=lambda d, *a: d), \
                mock.patch.object(ig, "is_hero_path", return_value=False), \
                mock.patch.object(ig, "fulfil_image_requests", return_value=["creata img/h.png"]) as f, \
                mock.patch.object(ig, "missing_image_requests", return_value=[("img/k.png", "k")]):
            orig = orch.load_config

            def conf(p):
                c = orig(p)
                c["images"] = {"enabled": True, "max_images": 2}
                return c
            with mock.patch.object(orch, "load_config", conf):
                self.sviluppa([EDIT])
        self.assertGreaterEqual(f.call_count, 1)
