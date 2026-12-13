"""Prove di tools/controlli_qui: i controlli girano sul nostro computer, il bollino va su GitHub."""
import os
import runpy
import shutil
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools import controlli_qui, load_guard, recinto

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
PERCHE_SALTO = ("il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05, "
                "e fino ad allora il comando si ferma senza far girare le prove dei progetti")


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
        with mock.patch("tools.limite_tempo.esegui_con_limite", return_value=124) as lim, \
                mock.patch.object(controlli_qui.recinto, "comando", return_value=["recinto", "x"]):
            r = controlli_qui._lancia_con_limite(["x"], cwd="/tmp", env={})
        self.assertEqual(r.returncode, 124)
        self.assertEqual(lim.call_args.args[1], load_guard.secondi_massimi("suite"))


class RecintoTest(unittest.TestCase):
    """K53: le prove del progetto girano dentro il recinto di K03, mai fuori."""

    def test_ogni_passo_gira_col_comando_del_recinto_nella_cartella_del_progetto(self):
        visti = []

        def recinto_finto(argv, cartella, **opzioni):
            visti.append((list(argv), Path(cartella), opzioni))
            return ["RECINTO", str(cartella), *argv]

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(controlli_qui.recinto, "comando", side_effect=recinto_finto), \
                mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
            passi = [("uno", ["a", "1"]), ("due", ["b", "2"])]
            self.assertEqual(controlli_qui.esegui(passi, cartella=Path(d)), (True, "tutto verde"))
        vero = str(Path(d).resolve())  # sul Mac la temporanea /var/... è in realtà /private/var/...
        self.assertEqual([v[0] for v in visti], [["a", "1"], ["b", "2"]])
        self.assertTrue(all(v[1] == Path(vero) for v in visti))
        self.assertTrue(all(v[2].get("rete", False) is False for v in visti))
        lanciati = [c.args[0] for c in lim.call_args_list]
        for lanciato, atteso in zip(lanciati, (["RECINTO", vero, "a", "1"], ["RECINTO", vero, "b", "2"])):
            self.assertEqual(lanciato[-len(atteso):], atteso)
            self.assertIn(vero, lanciato[:-len(atteso)])  # si entra nella cartella del progetto e si lancia il recinto
            self.assertNotIn("a", lanciato[:-len(atteso)])  # il passo non gira mai fuori dal recinto

    def test_i_segreti_restano_tolti_anche_nel_recinto(self):
        with mock.patch.dict("os.environ", {"GH_TOKEN": "finto", "GITHUB_TOKEN": "finto", "GH_ENTERPRISE_TOKEN": "f"}), \
                mock.patch.object(controlli_qui.recinto, "comando", return_value=["r"]), \
                mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
            controlli_qui.esegui([("prove", ["x"])], cartella=Path("/tmp"))
        env = lim.call_args.kwargs["env"]
        for chiave in controlli_qui.SEGRETI:
            self.assertNotIn(chiave, env)

    def _main_senza_recinto(self, errore, args=()):
        git, chiamate = _git_finto()
        guardia = mock.MagicMock()
        with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print") as stampa, \
                mock.patch.object(controlli_qui.subprocess, "run", side_effect=git), \
                mock.patch.object(controlli_qui.recinto, "comando", side_effect=errore), \
                mock.patch("tools.limite_tempo.esegui_con_limite") as lim:
            rc = controlli_qui.main([d, *args], guardia=guardia)
        testo = " ".join(str(c.args[0]) for c in stampa.call_args_list if c.args)
        return rc, chiamate, testo, guardia, lim

    def test_senza_recinto_niente_prove_e_niente_bollino(self):
        rc, chiamate, testo, guardia, lim = self._main_senza_recinto(recinto.RecintoMancante("manca"))
        self.assertEqual(rc, 2)
        self.assertIn("il recinto non c'è o non accetta questa cartella: niente prove e niente bollino", testo)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))
        lim.assert_not_called()
        guardia.return_value.__exit__.assert_called_once()  # il posto «suite» del guardiano torna libero

    def test_cartella_rifiutata_dal_recinto_niente_bollino(self):
        rc, chiamate, testo, _, lim = self._main_senza_recinto(recinto.LavoroNonAmmesso("è la casa"))
        self.assertEqual(rc, 2)
        self.assertIn("niente prove e niente bollino", testo)
        self.assertFalse(any(c[0] == "gh" for c in chiamate))
        lim.assert_not_called()

    def test_senza_recinto_si_ferma_anche_senza_bollino(self):
        rc, _, testo, _, _ = self._main_senza_recinto(recinto.RecintoMancante("manca"), ["--senza-bollino"])
        self.assertEqual(rc, 2)
        self.assertIn("niente prove e niente bollino", testo)

    def test_cartelle_con_nomi_strani_le_prove_girano_proprio_li(self):
        """Una cartella chiamata «-» o «-P» non deve far finire `cd` in un altro progetto (OLDPWD o HOME)."""
        scrivi_dove = [sys.executable, "-c", "import os; open('dove.txt', 'w').write(os.getcwd())"]
        for nome in ("-", "-P", "-L"):
            with self.subTest(nome), tempfile.TemporaryDirectory() as d:
                radice, altro = Path(d), Path(d) / "altro-progetto"
                (radice / nome).mkdir()
                altro.mkdir()
                prima = os.getcwd()
                os.chdir(radice)
                self.addCleanup(os.chdir, prima)
                env = {**os.environ, "OLDPWD": str(altro), "HOME": str(altro)}
                with mock.patch.object(controlli_qui.recinto, "comando", side_effect=lambda argv, cartella, **_: list(argv)):
                    r = controlli_qui._lancia_con_limite(scrivi_dove, cwd=nome, env=env)
                os.chdir(prima)
                self.assertEqual(r.returncode, 0)
                self.assertFalse((altro / "dove.txt").exists())
                self.assertEqual(Path((radice / nome / "dove.txt").read_text()).resolve(), (radice / nome).resolve())

    def test_la_cartella_passata_a_sh_e_un_percorso_intero(self):
        with mock.patch.object(controlli_qui.recinto, "comando", return_value=["r"]) as rec, \
                mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
            controlli_qui._lancia_con_limite(["x"], cwd="relativa", env={})
        lanciato = lim.call_args.args[0]
        self.assertEqual(lanciato[0], "/bin/sh")
        self.assertTrue(Path(lanciato[3]).is_absolute())
        self.assertEqual(Path(rec.call_args.args[1]), Path(lanciato[3]))

    def test_nessuna_opzione_per_saltare_il_recinto(self):
        sorgente = Path(controlli_qui.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(sorgente, r"--senza-recinto|--no-recinto|SENZA_RECINTO")


PROVA_NORMALE = """
import unittest

class Normale(unittest.TestCase):
    def test_somma(self):
        self.assertEqual(1 + 1, 2)
"""

# Le prove cattive scrivono nel progetto il nome dell'errore avuto: così si vede che il rosso viene dal recinto
# («PermissionError») e non da altro (file che manca, Mac senza internet).
PROVA_FILE_PERSONALE = """
import unittest

class LeggeIFileTuoi(unittest.TestCase):
    def test_legge(self):
        try:
            with open({percorso!r}, encoding="utf-8") as f:
                f.read()
        except OSError as errore:
            open("esito-file.txt", "w").write(type(errore).__name__)
            raise
        open("esito-file.txt", "w").write("letto")
"""

PROVA_INTERNET = """
import socket
import unittest

class ApreInternet(unittest.TestCase):
    def test_apre_un_nome(self):
        socket.create_connection(("example.com", 443), timeout=10).close()

    def test_apre_un_indirizzo_numerico(self):
        try:
            socket.create_connection(("1.1.1.1", 443), timeout=10).close()
        except OSError as errore:
            open("esito-rete.txt", "w").write(type(errore).__name__)
            raise
        open("esito-rete.txt", "w").write("aperto")
"""


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
class RecintoVeroTest(unittest.TestCase):
    """Il criterio di K53 provato davvero: un progetto finto, le sue prove dentro il recinto del Mac."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # Un file «tuo» nella cartella personale: dentro una cartella delle chiavi, che il recinto chiude.
        cartella = Path.home() / ".config"
        if not cartella.exists():
            cartella.mkdir()
            self.addCleanup(lambda: cartella.rmdir() if not any(cartella.iterdir()) else None)  # solo se è rimasta vuota
        self.personale = cartella / f"k53-prova-{os.getpid()}.txt"
        self.personale.write_text("SEGRETO-K53", encoding="utf-8")
        self.addCleanup(self.personale.unlink, missing_ok=True)  # si cancella solo il file della prova
        # K42: tutta la cartella personale è chiusa, non solo le cartelle delle chiavi. Un file nei Documenti.
        self.documento = Path.home() / "Documents" / f"k53-prova-{os.getpid()}.txt"
        self.documento.write_text("SEGRETO-K42", encoding="utf-8")
        self.addCleanup(self.documento.unlink, missing_ok=True)

    def progetto(self, nome, prove):
        cartella = self.tmp / nome
        (cartella / "tests").mkdir(parents=True)
        for file, testo in prove.items():
            (cartella / "tests" / file).write_text(textwrap.dedent(testo), encoding="utf-8")
        return cartella

    def controlla(self, cartella):
        with mock.patch("builtins.print") as stampa:
            rc = controlli_qui.main([str(cartella), "--senza-bollino"], guardia=mock.MagicMock())
        return rc, [str(c.args[0]) for c in stampa.call_args_list if c.args]

    def test_le_prove_normali_passano(self):
        rc, frasi = self.controlla(self.progetto("normale", {"test_normale.py": PROVA_NORMALE}))
        self.assertEqual((rc, frasi[-1]), (0, "tutto verde"))

    def test_file_personale_e_internet_danno_rosso(self):
        prove = {"test_file.py": PROVA_FILE_PERSONALE.format(percorso=str(self.personale)),
                 "test_rete.py": PROVA_INTERNET, "test_normale.py": PROVA_NORMALE}
        rc, frasi = self.controlla(self.progetto("cattivo", prove))
        self.assertEqual((rc, frasi[-1]), (1, "rosso: prove"))

    def test_ognuna_da_sola_da_rosso(self):
        """Ciascuna delle prove cattive viene fermata dal recinto, non solo una di loro."""
        documenti = PROVA_FILE_PERSONALE.format(percorso=str(self.documento)).replace("esito-file", "esito-documenti")
        for nome, testo in (("file", PROVA_FILE_PERSONALE.format(percorso=str(self.personale))),
                            ("documenti", documenti), ("rete", PROVA_INTERNET)):
            with self.subTest(nome):
                cartella = self.progetto(nome, {f"test_{nome}.py": testo})
                rc, frasi = self.controlla(cartella)
                self.assertEqual((rc, frasi[-1]), (1, "rosso: prove"))
                # Rosso per il motivo giusto: il recinto dice «permesso negato».
                self.assertEqual((cartella / f"esito-{nome}.txt").read_text(), "PermissionError")


class SenzaCartellaTest(unittest.TestCase):
    def test_senza_cartella_spiega_l_uso_e_non_lancia_niente(self):
        lancia, chiamate = _finto([])
        with mock.patch("builtins.print") as stampa:
            self.assertEqual(controlli_qui.main(["--senza-bollino"], lancia=lancia), 2)
        self.assertIn("Uso: python -m tools.controlli_qui", stampa.call_args.args[0])
        self.assertEqual(chiamate, [])

    def test_avvio_come_programma(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["controlli_qui"]), \
                mock.patch("builtins.print"), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.controlli_qui", None)
            runpy.run_module("tools.controlli_qui", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
