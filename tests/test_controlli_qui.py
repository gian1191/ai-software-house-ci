"""Prove di tools/controlli_qui: i controlli girano sul nostro computer, il bollino va su GitHub."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import controlli_qui, load_guard


def _finto(codici):
    chiamate = []

    def lancia(argv, **kw):
        chiamate.append(argv)
        return SimpleNamespace(returncode=codici.pop(0), stdout="", stderr="")

    return lancia, chiamate


class PassiTest(unittest.TestCase):
    def test_con_lo_strumento_della_copertura_un_solo_passo(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            (Path(d) / "tools" / "copertura_totale.py").write_text("")
            passi = controlli_qui.passi(Path(d))
        self.assertEqual(len(passi), 1)
        self.assertIn("tools/copertura_totale.py", " ".join(passi[0][1]))

    def test_senza_strumento_prove_unittest(self):
        with tempfile.TemporaryDirectory() as d:
            passi = controlli_qui.passi(Path(d))
        self.assertEqual(len(passi), 1)
        self.assertIn("unittest", passi[0][1])


class EseguiTest(unittest.TestCase):
    PASSI = [("uno", ["a"]), ("due", ["b"]), ("tre", ["c"])]

    def test_tutto_verde(self):
        lancia, chiamate = _finto([0, 0, 0])
        self.assertEqual(controlli_qui.esegui(self.PASSI, lancia), (True, "tutto verde"))
        self.assertEqual(len(chiamate), 3)

    def test_si_ferma_al_primo_rosso(self):
        lancia, chiamate = _finto([0, 1, 0])
        verde, frase = controlli_qui.esegui(self.PASSI, lancia)
        self.assertFalse(verde)
        self.assertEqual(frase, "rosso: due")
        self.assertEqual(chiamate, [["a"], ["b"]])


class BollinoTest(unittest.TestCase):
    def test_stati(self):
        self.assertEqual(controlli_qui.bollino("abc", True, "ok")["state"], "success")
        b = controlli_qui.bollino("abc", False, "no")
        self.assertEqual(b["state"], "failure")
        self.assertEqual(b["context"], "Controlli sul nostro computer")

    def test_descrizione_tagliata(self):
        self.assertEqual(len(controlli_qui.bollino("abc", True, "x" * 500)["description"]), 140)


def _git_finto(origine="git@github.com:acme/cliente.git", radice=None, sporco="", gh=0, chiamate=None):
    chiamate = [] if chiamate is None else chiamate

    def lancia(argv, **kw):
        chiamate.append(argv)
        out, err, rc = "abc123\n", "", 0
        if "get-url" in argv:
            out = origine + "\n"
        elif "--show-toplevel" in argv:
            out = (radice or argv[2]) + "\n"
        elif "--porcelain" in argv:
            out = sporco
        elif argv[0] == "gh":
            out, err, rc = "", "HTTP 422: No commit found", gh
        return SimpleNamespace(returncode=rc, stdout=out, stderr=err)

    return lancia, chiamate


def _main(args, **kw):
    lancia, chiamate = _git_finto(**kw)
    with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print") as stampa:
        rc = controlli_qui.main([d, *args], lancia=lancia, guardia=mock.MagicMock())
    return rc, chiamate, stampa


class MainTest(unittest.TestCase):
    def test_senza_bollino_non_chiama_gh(self):
        rc, chiamate, _ = _main(["--senza-bollino"])
        self.assertEqual(rc, 0)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))

    def test_rifiuta_il_progetto_pubblico_di_copia(self):
        rc, chiamate, _ = _main([], origine="https://github.com/gian1191/ai-software-house-ci.git")
        self.assertEqual(rc, 2)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))

    def test_manda_il_bollino_con_gh(self):
        rc, chiamate, _ = _main([])
        self.assertEqual(rc, 0)
        gh = [c for c in chiamate if c[0] == "gh"][0]
        self.assertIn("repos/acme/cliente/statuses/abc123", gh)

    def test_modifiche_non_salvate_niente_bollino(self):
        rc, chiamate, _ = _main([], sporco=" M file.py\n")
        self.assertEqual(rc, 2)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))

    def test_gh_che_rifiuta_si_sente(self):
        rc, _, stampa = _main([], gh=1)
        self.assertEqual(rc, 2)
        self.assertIn("non è stato scritto", " ".join(str(c.args[0]) for c in stampa.call_args_list))

    def test_cartella_dentro_un_altro_progetto_niente_bollino(self):
        rc, chiamate, _ = _main([], radice="/altro/progetto")
        self.assertEqual(rc, 2)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))

    def test_progetto_non_riconosciuto_si_ferma_prima_delle_prove(self):
        rc, chiamate, _ = _main([], origine="")
        self.assertEqual(rc, 2)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))

    def test_cartella_che_non_esiste(self):
        with mock.patch("builtins.print"):
            self.assertEqual(controlli_qui.main(["/non/esiste/mai"]), 2)

    def test_i_segreti_non_arrivano_alle_prove(self):
        with mock.patch.dict("os.environ", {"GH_TOKEN": "finto", "GITHUB_TOKEN": "finto", "CIAO": "1"}):
            env = controlli_qui._ambiente()
        self.assertNotIn("GH_TOKEN", env)
        self.assertNotIn("GITHUB_TOKEN", env)
        self.assertEqual(env["CIAO"], "1")

    def test_il_comando_vero_usa_il_lanciatore_con_tempo_massimo(self):
        """main senza `lancia`: i git vanno col subprocess vero, i passi col lanciatore con limite."""
        git, _ = _git_finto()
        finto = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
        with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print"), \
                mock.patch.object(controlli_qui.subprocess, "run", side_effect=git), \
                mock.patch.object(controlli_qui, "_lancia_con_limite", finto):
            rc = controlli_qui.main([d, "--senza-bollino"], guardia=mock.MagicMock())
        self.assertEqual(rc, 0)
        finto.assert_called_once()

    def test_i_passi_girano_con_il_tempo_massimo(self):
        with mock.patch("tools.limite_tempo.esegui_con_limite", return_value=124) as lim:
            r = controlli_qui._lancia_con_limite(["x"], cwd="/tmp", env={})
        self.assertEqual(r.returncode, 124)
        self.assertEqual(lim.call_args.args[1], load_guard.secondi_massimi("suite"))


if __name__ == "__main__":
    unittest.main()
