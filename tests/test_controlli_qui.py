"""Prove di tools/controlli_qui: i controlli girano sul nostro computer, il bollino va su GitHub."""
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import ambiente_pulito, controlli_qui, limite_tempo, load_guard, recinto

RADICE = Path(__file__).resolve().parent.parent
# Il caso delle cartelle con nomi strani, lanciato in un programma a parte che parte nella cartella giusta.
CASO_NOMI_STRANI = """
import os, sys
from unittest import mock
from tools import controlli_qui
nome, altro = sys.argv[1], sys.argv[2]
scrivi_dove = [sys.executable, "-c", "import os; open('dove.txt', 'w').write(os.getcwd())"]
env = {**os.environ, "OLDPWD": altro, "HOME": altro}
with mock.patch.object(controlli_qui.recinto, "comando", side_effect=lambda argv, cartella, **_: list(argv)):
    r = controlli_qui._lancia_con_limite(scrivi_dove, cwd=nome, env=env)
sys.exit(r.returncode)
"""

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
        if "-s" in argv:  # l'elenco dei file con il loro modo: nessun sottodeposito
            out = b""
        elif "--get-url" in argv:
            out = origine + "\n"
        elif "--show-toplevel" in argv:
            out = (radice or argv[2]) + "\n"
        elif "--porcelain" in argv:
            out = sporco
        elif argv[0] == "gh":
            out, err, rc = "", "HTTP 422: No commit found", gh
        return SimpleNamespace(returncode=rc, stdout=out, stderr=err)

    return lancia, chiamate


def _al_posto_di_git(lancia):
    """I git di controlli_qui passano da workspace.lancia_git: qui rispondono con `lancia`."""
    return mock.patch.object(controlli_qui.workspace, "lancia_git",
                             side_effect=lambda cartella, *args, **_: lancia(["git", "-C", str(cartella), *args]))


def _main(args, **kw):
    lancia, chiamate = _git_finto(**kw)
    with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print") as stampa, _al_posto_di_git(lancia):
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

    def test_le_prove_ricevono_solo_lo_stretto_necessario(self):
        """K56: con chiavi e una variabile inventata nell'ambiente, il lanciatore riceve solo le voci di
        ambiente_pulito e una HOME vuota, diversa da quella vera, che dopo il giro non c'è più."""
        visti = []

        def lancia(argv, env=None, **_):
            casa = Path(env["HOME"])
            visti.append((dict(env), casa.is_dir(), list(casa.iterdir()) if casa.is_dir() else None))
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        chiavi = {"ANTHROPIC_API_KEY": "sk-test", "SONAR_TOKEN": "finto", "GH_TOKEN": "finto",
                  "INVENTATA_K56": "nuova", "PATH": "/usr/bin:/bin", "LANG": "it_IT.UTF-8"}
        with mock.patch.dict("os.environ", chiavi):
            vera = Path(os.environ.get("HOME") or Path.home())
            self.assertEqual(controlli_qui.esegui([("uno", ["a"]), ("due", ["b"])], lancia), (True, "tutto verde"))
            for env, era_cartella, contenuto in visti:
                casa = Path(env["HOME"])
                self.assertEqual(env, ambiente_pulito.ambiente(casa))
                for chiave in ("ANTHROPIC_API_KEY", "SONAR_TOKEN", "GH_TOKEN", "INVENTATA_K56"):
                    self.assertNotIn(chiave, env)
                self.assertTrue(era_cartella)
                self.assertEqual(contenuto, [])
                self.assertNotEqual(casa.resolve(), vera.resolve())
                self.assertNotEqual(casa.resolve(), Path.home().resolve())
                self.assertFalse(casa.exists())  # dopo il giro la casa finta non c'è più

    def test_la_casa_finta_si_butta_anche_se_un_passo_si_rompe(self):
        case = []

        def lancia(argv, env=None, **_):
            case.append(Path(env["HOME"]))
            raise RuntimeError("rotto")

        with self.assertRaises(RuntimeError):
            controlli_qui.esegui([("uno", ["a"])], lancia)
        self.assertFalse(case[0].exists())

    def test_il_comando_vero_usa_il_lanciatore_con_tempo_massimo(self):
        """main senza `lancia`: i passi vanno col lanciatore con limite."""
        git, _ = _git_finto()
        finto = mock.Mock(return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
        with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print"), \
                _al_posto_di_git(git), \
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
        """Nel recinto la HOME diventa la casa finta del recinto (vuota, solo di quel passo); il resto è minimo."""
        visti = []

        def limite_finto(argv, secondi, env=None):
            casa = Path(env["HOME"])
            visti.append((dict(env), casa.is_dir() and not any(casa.iterdir())))
            return 0

        segreti = {"GH_TOKEN": "finto", "GITHUB_TOKEN": "finto", "GH_ENTERPRISE_TOKEN": "f",
                   "ANTHROPIC_API_KEY": "sk-test", "SONAR_TOKEN": "finto"}
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", segreti), \
                mock.patch.object(controlli_qui.recinto, "comando", return_value=["r"]), \
                mock.patch("tools.limite_tempo.esegui_con_limite", side_effect=limite_finto):
            controlli_qui.esegui([("prove", ["x"])], cartella=Path(d))
        env, vuota = visti[0]
        for chiave in segreti:
            self.assertNotIn(chiave, env)
        self.assertTrue(vuota)
        self.assertEqual(Path(env["HOME"]).name, "casa")  # la casa finta che il recinto lascia usare
        self.assertEqual(env, ambiente_pulito.ambiente(Path(env["HOME"])))
        self.assertFalse(Path(env["HOME"]).exists())  # buttata con la provvisoria del recinto

    def test_senza_ambiente_il_passo_riceve_comunque_solo_il_minimo(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"SONAR_TOKEN": "finto"}), \
                mock.patch.object(controlli_qui.recinto, "comando", return_value=["r"]), \
                mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
            controlli_qui._lancia_con_limite(["x"], cwd=d)
        env = lim.call_args.kwargs["env"]
        self.assertNotIn("SONAR_TOKEN", env)
        self.assertEqual(env, ambiente_pulito.ambiente(Path(env["HOME"])))

    def test_ambiente_con_chiavi_dato_alla_funzione_passa_solo_il_minimo(self):
        """K99: anche quando chi chiama dà un ambiente suo, alle prove arrivano solo le voci di ambiente_pulito."""
        chiavi = {"SONAR_TOKEN": "f", "GH_TOKEN": "f", "ANTHROPIC_API_KEY": "f", "OPENAI_API_KEY": "f",
                  "PYTHONPATH": "/altrove", "OLDPWD": "/via", "HOME": "/vera"}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(controlli_qui.recinto, "comando", return_value=["r"]), \
                mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
            controlli_qui._lancia_con_limite(["x"], cwd=d, env={**chiavi, "PATH": "/solo/qui", "LANG": "C"})
        env = lim.call_args.kwargs["env"]
        for chiave in chiavi:
            self.assertNotEqual(env.get(chiave), chiavi[chiave], chiave)
        self.assertEqual(env, {**ambiente_pulito.ambiente(Path(env["HOME"])), "PATH": "/solo/qui", "LANG": "C"})
        self.assertEqual(Path(env["HOME"]).name, "casa")

    def _main_senza_recinto(self, errore, args=()):
        git, chiamate = _git_finto()
        guardia = mock.MagicMock()
        with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print") as stampa, \
                _al_posto_di_git(git), \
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
        """Una cartella chiamata «-» o «-P» non deve far finire `cd` in un altro progetto (OLDPWD o HOME).

        Il caso gira in un programma a parte che parte nella cartella giusta: il programma delle prove non
        cambia mai la sua cartella di lavoro, che vale per tutte le prove insieme (K56)."""
        for nome in ("-", "-P", "-L"):
            with self.subTest(nome), tempfile.TemporaryDirectory() as d:
                radice, altro = Path(d), Path(d) / "altro-progetto"
                (radice / nome).mkdir()
                altro.mkdir()
                env = {**os.environ, "OLDPWD": str(altro), "HOME": str(altro), "PYTHONPATH": str(RADICE)}
                r = subprocess.run([sys.executable, "-c", CASO_NOMI_STRANI, nome, str(altro)], cwd=radice,
                                   env=env, capture_output=True, text=True, timeout=60, check=False)
                self.assertEqual(r.returncode, 0, r.stderr)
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
        """K56, di comportamento: con qualunque opzione sconosciuta (prima o dopo la cartella, e con una
        variabile che chiede di saltarlo) o il comando si rifiuta, o ogni passo passa dal recinto."""
        opzioni = ("--senza-recinto", "--no-recinto", "--recinto=no", "--fuori", "-x")
        for opzione in opzioni:
            for prima in (True, False):
                with self.subTest(opzione=opzione, prima=prima):
                    git, _ = _git_finto()
                    with tempfile.TemporaryDirectory() as d, mock.patch("builtins.print"), \
                            mock.patch.dict("os.environ", {"SENZA_RECINTO": "1", "NO_RECINTO": "1"}), \
                            _al_posto_di_git(git), \
                            mock.patch.object(controlli_qui.recinto, "comando",
                                              side_effect=lambda argv, cartella, **_: ["RECINTO", *argv]) as rec, \
                            mock.patch("tools.limite_tempo.esegui_con_limite", return_value=0) as lim:
                        argv = [opzione, d, "--senza-bollino"] if prima else [d, opzione, "--senza-bollino"]
                        rc = controlli_qui.main(argv, guardia=mock.MagicMock())
                    if lim.call_count == 0:
                        self.assertEqual(rc, 2)  # rifiutata: niente prove
                        continue
                    self.assertEqual(rec.call_count, lim.call_count)  # ogni passo lanciato è passato dal recinto
                    for chiamata in lim.call_args_list:
                        self.assertIn("RECINTO", chiamata.args[0])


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


# K56: la prova scrive nel progetto tutto quello che riceve dal computer.
PROVA_AMBIENTE = """
import json
import os
import unittest

class ScriveLeSueVariabili(unittest.TestCase):
    def test_scrive(self):
        open("ambiente.json", "w").write(json.dumps(dict(os.environ)))
"""


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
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

    def test_le_prove_del_progetto_non_ricevono_nessuna_chiave(self):
        """K56 sul Mac: un progettino scrive le sue variabili in un file; nessuna chiave della casa c'è."""
        chiavi = {"ANTHROPIC_API_KEY": "sk-K56", "SONAR_TOKEN": "son-K56", "GH_TOKEN": "gh-K56",
                  "GITHUB_TOKEN": "ghb-K56", "INVENTATA_K56": "nuova-K56"}
        cartella = self.progetto("ambiente", {"test_ambiente.py": PROVA_AMBIENTE})
        with mock.patch.dict("os.environ", chiavi):
            rc, frasi = self.controlla(cartella)
        self.assertEqual((rc, frasi[-1]), (0, "tutto verde"))
        ricevuto = json.loads((cartella / "ambiente.json").read_text(encoding="utf-8"))
        for chiave, valore in chiavi.items():
            self.assertNotIn(chiave, ricevuto)
            self.assertNotIn(valore, json.dumps(ricevuto))
        self.assertNotEqual(Path(ricevuto["HOME"]).resolve(), Path.home().resolve())
        ammesse = {*ambiente_pulito.VOCI_AMMESSE, "CI", "NODE_DISABLE_COMPILE_CACHE", "HOME", "TMP", "TEMP"}
        aggiunte_da_python = {"PWD", "SHLVL", "_", "OLDPWD", "__CF_USER_TEXT_ENCODING", "LC_CTYPE"}  # sh, Python, il Mac
        # K55: il segno con cui limite_tempo ritrova i processi rimasti accesi; è un numero a caso, non una chiave.
        segno = {limite_tempo.NOME_SEGNO}
        self.assertRegex(ricevuto[limite_tempo.NOME_SEGNO], r"^[0-9a-f]{32}$")
        self.assertEqual(set(ricevuto) - ammesse - aggiunte_da_python - segno, set())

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
