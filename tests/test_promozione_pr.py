import json
import unittest
from pathlib import Path
from types import SimpleNamespace as R

from tests.senza_chiave_sonar import setUpModule  # noqa: F401
from tools import promozione_giro, promozione_pr


def finto(elenco, crea=0, lista=0):
    chiamate = []

    def esegui(args, **k):
        chiamate.append(args)
        if args[2] == "list":
            return R(returncode=lista, stdout=json.dumps(elenco))
        return R(returncode=crea, stdout="")
    return esegui, chiamate


class AssicuraPr(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        p = mock.patch.object(promozione_pr.promozione_elenco, "modifiche", return_value=[])
        p.start()
        self.addCleanup(p.stop)

    def test_pr_gia_aperta_non_fa_nulla(self):
        esegui, chiamate = finto([{"number": 7}])
        self.assertIsNone(promozione_pr.assicura(Path("."), esegui))
        self.assertEqual(len(chiamate), 1)

    def test_pr_mancante_la_apre_e_rimanda(self):
        esegui, chiamate = finto([])
        self.assertIn("rimandata", promozione_pr.assicura(Path("."), esegui))
        self.assertEqual(chiamate[1][2], "create")

    def test_gh_che_non_risponde_non_blocca(self):
        esegui, _ = finto([], lista=1)
        self.assertIsNone(promozione_pr.assicura(Path("."), esegui))

    def test_creazione_fallita_non_blocca(self):
        esegui, _ = finto([], crea=1)
        self.assertIsNone(promozione_pr.assicura(Path("."), esegui))

    def test_gh_assente_non_blocca(self):
        def esegui(*a, **k):
            raise FileNotFoundError
        self.assertIsNone(promozione_pr.assicura(Path("."), esegui))

    def test_il_giro_si_ferma_se_ha_appena_aperto_la_pr(self):
        from unittest import mock
        with mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
                mock.patch.object(promozione_giro.promuovi, "da_promuovere", return_value=True), \
                mock.patch.object(promozione_giro.promozione_pr, "assicura", return_value="promozione rimandata: x"), \
                mock.patch.object(promozione_giro.promuovi, "promuovi") as p:
            self.assertEqual(promozione_giro.passo(Path("/non/esiste"), ora=1e12), ["promozione rimandata: x"])
            p.assert_not_called()

    def giro_con_pr_appena_aperta(self, copia):
        """`assicura` è quella vera, con un gh finto: la PR non c'è e viene aperta."""
        import tempfile
        from unittest import mock
        esegui, chiamate = finto([])
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
                mock.patch.object(promozione_giro.sonar_conteggio, "avvisa_sicurezza", return_value=[]), \
                mock.patch.object(promozione_giro.promuovi, "da_promuovere", return_value=True), \
                mock.patch.dict("os.environ", {promozione_giro.promozione_pubblica.VARIABILE: copia}), \
                mock.patch.object(promozione_giro.promuovi, "promuovi", return_value="promozione NON fatta: x") as p:
            righe = promozione_giro.passo(Path(t), ora=1e12, esegui=esegui)
        self.assertEqual([c[2] for c in chiamate], ["list", "create"])
        return righe, p.call_count

    def test_con_la_copia_accesa_apre_la_pr_e_va_avanti_nello_stesso_giro(self):
        self.assertEqual(self.giro_con_pr_appena_aperta("1"), (["promozione: promozione NON fatta: x"], 1))

    def test_con_la_copia_spenta_apre_la_pr_e_aspetta_il_giro_dopo(self):
        righe, promozioni = self.giro_con_pr_appena_aperta("0")
        self.assertIn("rimandata", righe[0])
        self.assertEqual(promozioni, 0)


class ChiudiInutili(unittest.TestCase):
    def test_chiude_senza_cancellare_il_ramo(self):
        esegui, chiamate = finto([{"number": 637}])
        self.assertIn("637", promozione_pr.chiudi_inutili(Path("."), esegui))
        self.assertEqual(chiamate[1][:4], ["gh", "pr", "close", "637"])
        self.assertNotIn("--delete-branch", chiamate[1])

    def test_senza_pr_aperta_non_fa_nulla(self):
        esegui, chiamate = finto([])
        self.assertIsNone(promozione_pr.chiudi_inutili(Path("."), esegui))
        self.assertEqual(len(chiamate), 1)

    def test_il_giro_non_apre_la_pr_se_non_c_e_niente_da_promuovere(self):
        from unittest import mock
        import tempfile
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
                mock.patch.object(promozione_giro.promuovi, "da_promuovere", return_value=False), \
                mock.patch.object(promozione_giro.promozione_pr, "chiudi_inutili", return_value="chiusa la PR 7"), \
                mock.patch.object(promozione_giro.promozione_pr, "assicura") as a:
            righe = promozione_giro.passo(Path(t), ora=1e12)
        a.assert_not_called()
        self.assertEqual(righe[0], "chiusa la PR 7")
        self.assertIn("niente da promuovere", righe[1])


if __name__ == "__main__":
    unittest.main()
