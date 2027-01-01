"""O44: il conto delle protezioni e delle prove saltate. Qui le protezioni sono finte."""
from __future__ import annotations

import contextlib
import io
import json
import os
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import conta_protezioni as conta

# Un guardiano finto: ferma solo il comando «vietato»
GUARDIANO = ('python3 -c "import json,sys; sys.exit(2 if json.load(sys.stdin)[\'tool_input\'].get(\'command\') == '
             '\'vietato\' else 0)" # tools/hooks/finto.py')


def foto(cartella: Path) -> dict[str, int]:
    return {str(f): f.stat().st_mtime_ns for f in cartella.rglob("*") if f.is_file() and "__pycache__" not in f.parts}


class Risposte(unittest.TestCase):
    def test_presente_assente_non_provabile(self):
        self.assertEqual(conta.giudica(True, True)[0], conta.CE)
        self.assertEqual(conta.giudica(False, True)[0], conta.MANCA)
        self.assertEqual(conta.giudica(True, False)[0], conta.NON_PROVATA)

    def test_una_prova_rotta_non_e_un_si(self):
        def rotta():
            raise OSError("guasto")
        self.assertEqual(conta.prudente(rotta)[0], conta.NON_PROVATA)

    def test_tabella_con_protezioni_finte(self):
        righe = [("Presente", True, lambda casa: conta.giudica(True, True)),
                 ("Assente", True, lambda casa: conta.giudica(False, True)),
                 ("Non provabile", False, "manderebbe un messaggio vero")]
        voci = conta.conta(Path("."), righe)
        self.assertEqual([v["esito"] for v in voci], [conta.CE, conta.MANCA, conta.NON_PROVATA])
        testo = conta.tabella(voci)
        self.assertIn("| Assente | manca |", testo)
        self.assertIn("non confermate qui: 1", testo)

    def test_le_righe_sono_quelle_della_guida(self):
        self.assertEqual(len(conta.RIGHE), 17)
        self.assertEqual(len({nome for nome, _, _ in conta.RIGHE}), 17)


class Guardiani(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.casa = Path(temporanea.name)
        (self.casa / ".claude").mkdir()
        voci = {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"command": GUARDIANO}, {"command": GUARDIANO.replace("finto.py", "muto.py")}]}]}}
        (self.casa / ".claude" / "settings.json").write_text(json.dumps(voci), encoding="utf-8")

    def prove(self, vietato: str) -> dict:
        prova = (("Bash", {"command": vietato}), ("Bash", {"command": "ls"}))
        with mock.patch.object(conta, "prove_dei_guardiani", return_value={"finto": prova, "spento": prova}):
            return {nome: esito for nome, esito, _ in conta.prova_guardiani(self.casa)}

    def test_ferma_non_ferma_senza_prova_non_acceso(self):
        esiti = self.prove("vietato")
        self.assertEqual(esiti["Guardiano `finto`"], conta.CE)
        self.assertEqual(esiti["Guardiano `muto`"], conta.NON_PROVATA)
        self.assertEqual(esiti["Guardiano `spento`"], conta.MANCA)
        self.assertEqual(self.prove("altro")["Guardiano `finto`"], conta.MANCA)

    def test_acceso_per_un_altro_strumento_non_e_un_si(self):
        prova = (("Bash", {"command": "vietato"}), ("Bash", {"command": "ls"}))
        for strumenti, atteso in (("Bash|Write", conta.CE), ("", conta.CE), ("Write", conta.MANCA)):
            voci = conta.guardiani({"hooks": {"PreToolUse": [{"matcher": strumenti, "hooks": [{"command": GUARDIANO}]}]}})
            self.assertEqual(conta.giudica_guardiano(voci["finto"], self.casa, *prova)[0], atteso, strumenti)
        self.assertEqual(conta.guardiani({"disableAllHooks": True, "hooks": {"PreToolUse": [{"hooks": [{"command": GUARDIANO}]}]}}), {})

    def test_riga_unica(self):
        si, no, boh = ("a", conta.CE, ""), ("b", conta.MANCA, ""), ("c", conta.NON_PROVATA, "")
        self.assertEqual(conta.insieme("g", [si, si])[0], conta.CE)
        self.assertEqual(conta.insieme("g", [si, no, boh])[0], conta.MANCA)
        self.assertEqual(conta.insieme("g", [si, boh])[0], conta.NON_PROVATA)
        self.assertEqual(conta.insieme("g", [])[0], conta.NON_PROVATA)
        voci = conta.conta(self.casa, [("Guardiani", True, "guardiani")])
        self.assertGreater(len(voci), 1)


class SottoUnProgettoRotto(unittest.TestCase):
    def test_il_progetto_finto_nasce_lo_stesso(self):
        """Nel recinto, sopra la cartella provvisoria, c'è un `.git` che git non capisce: lì non deve arrivare."""
        with tempfile.TemporaryDirectory() as temporanea:
            sopra = Path(temporanea).resolve()
            (sopra / ".git").write_text("fuori da ogni progetto\n", encoding="utf-8")
            (sopra / "base").mkdir()
            casa, ambiente = conta.stanza(sopra / "base")
            self.assertTrue((casa / ".git").is_dir())
            with mock.patch.dict(os.environ, ambiente, clear=True):
                self.assertEqual(conta.prova_allarme(casa)[0], conta.CE)


class ProveVere(unittest.TestCase):
    """Le prove, chiamate qui su un progetto finto in una cartella provvisoria."""

    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.casa, ambiente = conta.stanza(Path(temporanea.name).resolve())
        finto = mock.patch.dict(os.environ, {**ambiente, "LOAD_GUARD_DIR": str(self.casa / "runs" / "coda")}, clear=True)
        finto.start()
        self.addCleanup(finto.stop)

    def test_protezioni_presenti(self):
        for prova in (conta.prova_coda, conta.prova_specchio, conta.prova_cerca_chiavi, conta.prova_ferma_tutto,
                      conta.prova_allarme):
            self.assertEqual(prova(self.casa)[0], conta.CE, prova.__name__)

    LIBERI_IN_RUNS = {"usa_la_casa", "dati_privati"}  # lasciano scrivere in runs/: nel recinto il progetto finto sta lì

    def dicono_no(self, nomi):
        esiti = {nome: (esito, motivo) for nome, esito, motivo in conta.prova_guardiani(self.casa)}
        for nome in nomi:
            self.assertEqual(esiti[f"Guardiano `{nome}`"][0], conta.CE, f"{nome}: {esiti[f'Guardiano `{nome}`'][1]}")

    def test_tutti_i_guardiani_con_una_prova_dicono_no(self):
        self.dicono_no(conta.prove_dei_guardiani(self.casa).keys() - self.LIBERI_IN_RUNS)

    @serve_fuori_dal_recinto("cartella")
    def test_i_guardiani_che_lasciano_runs_dicono_no(self):
        self.dicono_no(self.LIBERI_IN_RUNS)

    def test_recinto_finto(self):
        from tools import recinto
        with mock.patch.object(recinto, "chiuso", side_effect=recinto.RecintoMancante("non c'è")):
            self.assertEqual(conta.prova_recinto(self.casa)[0], conta.NON_PROVATA)

    @serve_fuori_dal_recinto("server")  # il gesto permesso è un programma a parte che usa la rete vera
    def test_recinto_che_non_chiude_niente(self):
        from tools import recinto

        @contextlib.contextmanager
        def aperto(cmd, lavoro):  # un recinto che non chiude niente
            yield recinto.Chiuso(cmd, Path(lavoro), Path(lavoro))

        with mock.patch.object(recinto, "chiuso", aperto):
            self.assertEqual(conta.prova_recinto(self.casa)[0], conta.MANCA)

    def test_amministratore(self):
        def sudo(codice):
            return lambda *a, **k: mock.Mock(returncode=codice)

        with mock.patch.object(conta.shutil, "which", return_value=None):
            self.assertEqual(conta.prova_senza_poteri(self.casa)[0], conta.NON_PROVATA)
        with mock.patch.object(conta.shutil, "which", return_value="sudo"):
            with mock.patch.object(conta.os, "getuid", return_value=0):
                self.assertEqual(conta.prova_senza_poteri(self.casa)[0], conta.MANCA)
            with mock.patch.object(conta.os, "getuid", return_value=1000):
                self.assertEqual(conta.prova_senza_poteri(self.casa, sudo(0))[0], conta.MANCA)
                self.assertEqual(conta.prova_senza_poteri(self.casa, sudo(1))[0], conta.NON_PROVATA)


class Saltate(unittest.TestCase):
    REGISTRO = ("test_a (tests.test_x.Prove.test_a) ... skipped 'manca il recinto'\n"
                "test_b (tests.test_x.Prove)\nUna frase. ... skipped \"solo sul Mac\"\n"
                "test_c (tests.test_x.Prove.test_c) ... ok\n\nRan 3 tests in 1s\n\nOK (skipped=2)\n")

    def test_elenco_con_motivo(self):
        trovate, senza = conta.saltate(self.REGISTRO)
        self.assertEqual(trovate, [("tests.test_x.Prove.test_a", "manca il recinto"),
                                   ("tests.test_x.Prove.test_b", "solo sul Mac")])
        self.assertEqual(senza, 0)
        self.assertEqual(conta.elenco_saltate(self.REGISTRO)[1], 0)

    def test_saltata_senza_motivo_e_rossa(self):
        for registro in ("test_a (t.P.test_a) ... skipped ''\nOK (skipped=1)\n", "OK (skipped=1)\n",
                         "test_a (t.P.test_a) ... ok\n"):
            testo, senza = conta.elenco_saltate(registro)
            self.assertEqual(senza, 1, registro)
            self.assertIn("ROSSO", testo)


class Comando(unittest.TestCase):
    def lancia(self, argomenti, esito=conta.CE, registro=""):
        voci = [{"nome": "x", "mac": True, "esito": esito, "motivo": "m"}]
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            codice = conta.main(argomenti, lambda: voci, io.StringIO(registro))
        return codice, uscita.getvalue()

    def test_codici_di_uscita(self):
        self.assertEqual(self.lancia([])[0], 0)
        self.assertEqual(self.lancia([], conta.MANCA)[0], 1)
        self.assertEqual(self.lancia(["--giro"], registro="OK\n")[0], 0)
        self.assertEqual(self.lancia(["--giro"], registro="OK (skipped=1)\n")[0], 1)
        self.assertEqual(self.lancia(["--boh"])[0], 2)

    def test_dalla_riga_di_comando(self):
        with mock.patch.object(sys, "argv", ["conta_protezioni", "--boh"]), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_path(str(conta.RADICE / "tools" / "conta_protezioni.py"), run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class DalVero(unittest.TestCase):
    """Le prove vere, tutte dentro la cartella provvisoria: il progetto resta com'era."""

    def test_non_scrive_nel_progetto(self):
        prima = foto(conta.RADICE / "tools")
        voci = {v["nome"]: v for v in conta.nella_stanza()}
        self.assertEqual(foto(conta.RADICE / "tools"), prima)
        for nome in ("Coda dei lavori pesanti", "Lo specchio si ferma se vede una chiave",
                     "Cerca chiavi e dati privati prima di pubblicare", "Pulsante «Ferma tutto»",
                     "Allarme se un ramo cambia in modo strano", "Guardiano `main_protetto`",
                     "Guardiano `server_ufficio`", "Guardiano `non_peggiorare`", "Guardiano `revisione_protetta`"):
            self.assertEqual(voci[nome]["esito"], conta.CE, f"{nome}: {voci[nome]['motivo']}")
        # Il recinto qui può non partire: allora lo dice, ma non risulta mai «manca»
        self.assertIn(voci["Recinto per il codice degli aiutanti"]["esito"], (conta.CE, conta.NON_PROVATA))

    def test_dentro_stampa_la_tabella(self):
        with mock.patch.object(conta, "conta", return_value=[]), contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(conta.main(["--dentro"]), 0)
        self.assertEqual(uscita.getvalue().strip(), "[]")


if __name__ == "__main__":
    unittest.main()
