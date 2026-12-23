import contextlib
import io
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import avvio_servizi as a


class Finto:
    """Docker finto: `giu` conta quante volte «docker info» fallisce, `rotti` i comandi che falliscono sempre."""

    def __init__(self, giu=0, nomi=a.CONTENITORI, rotti=()):
        self.giu, self.nomi, self.rotti, self.comandi = giu, nomi, rotti, []

    def __call__(self, comando, **_):
        testo = " ".join([Path(comando[0]).name, *comando[1:]])
        self.comandi.append(testo)
        male = any(r in testo for r in self.rotti)
        if testo == "docker info" and self.giu:
            self.giu -= 1
            male = True
        return types.SimpleNamespace(returncode=int(male), stdout="\n".join(self.nomi))


class AvvioServiziTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name)

    def avvia(self, finto):
        return a.avvia(self.radice, finto, lambda _: None)

    def test_riaccende_i_contenitori_che_ci_sono(self):
        finto = Finto()
        bene, righe = self.avvia(finto)
        self.assertTrue(bene)
        self.assertEqual(len(righe), 3)
        self.assertIn("docker start ash-freellmapi", finto.comandi)
        self.assertFalse(any("compose" in c or c.startswith("open") for c in finto.comandi))

    def test_apre_l_applicazione_e_aspetta(self):
        finto = Finto(giu=3, rotti=("open -g -a OrbStack",))
        self.assertTrue(self.avvia(finto)[0])
        self.assertIn("open -g -a Docker", finto.comandi)

    def test_docker_che_non_si_accende(self):
        for rotti in (("open",), ("docker info",)):
            finto = Finto(rotti=("docker info", *rotti))
            self.assertFalse(self.avvia(finto)[0])

    def test_elenco_o_avvio_falliti(self):
        self.assertFalse(self.avvia(Finto(rotti=("docker ps",)))[0])
        bene, righe = self.avvia(Finto(rotti=("start ash-chromadb",)))
        self.assertFalse(bene)
        self.assertIn("ash-chromadb: NON si accende", righe)

    def test_senza_password_non_crea_niente(self):
        finto = Finto(nomi=("ash-postgres",))
        bene, righe = self.avvia(finto)
        self.assertFalse(bene)
        self.assertIn("non creo niente", righe[-1])
        self.assertFalse(any("compose" in c for c in finto.comandi))
        self.assertFalse((self.radice / "databases").exists())

    @serve_fuori_dal_recinto("chiavi")
    def test_con_i_file_delle_password_crea_i_mancanti(self):
        cartella = self.radice / "databases"
        cartella.mkdir()
        (cartella / ".env").write_text("POSTGRES_PASSWORD=finta\n", encoding="utf-8")
        (cartella / "freellmapi.env").write_text("", encoding="utf-8")
        self.assertTrue(self.avvia(Finto(nomi=()))[0])
        bene, righe = self.avvia(Finto(nomi=(), rotti=("compose",)))
        self.assertFalse(bene)
        self.assertIn("NON creati", righe[-1])

    def test_i_file_delle_password_devono_esserci_tutti_e_due(self):
        """Con i fogli finti in memoria: gira anche nel recinto, dove un .env non si legge."""
        for testo, secondo, atteso in (("POSTGRES_PASSWORD=finta\n", True, True), ("POSTGRES_PASSWORD=finta\n", False, False),
                                       ("ALTRO=1\n", True, False)):
            with self.subTest(testo=testo, secondo=secondo), \
                    mock.patch.object(Path, "read_text", return_value=testo) as letto, \
                    mock.patch.object(Path, "is_file", return_value=secondo):
                finto = Finto(nomi=())
                self.assertEqual(self.avvia(finto)[0], atteso)
                self.assertEqual(any("compose" in c for c in finto.comandi), atteso)
                letto.assert_called_once_with(encoding="utf-8")

    def test_comando_mancante_e_riga_di_comando(self):
        def esplode(*_, **__):
            raise subprocess.TimeoutExpired("docker", 1)

        self.assertEqual(a.lancia(["docker"], esplode), (False, ""))
        for bene, codice in ((True, 0), (False, 1)):
            with mock.patch.object(a, "avvia", return_value=(bene, ["riga"])):
                with contextlib.redirect_stdout(io.StringIO()) as uscita:
                    self.assertEqual(a.main(), codice)
            self.assertIn("riga", uscita.getvalue())


if __name__ == "__main__":
    unittest.main()
