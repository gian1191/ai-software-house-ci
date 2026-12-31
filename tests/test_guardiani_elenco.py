"""L'elenco dei guardiani è lo stesso in tre posti e ogni guardiano parte davvero (ordine B74)."""
# prova-di-regola
import copy
import io
import json
import re
import shutil
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout
from pathlib import Path

from tools import guardiani_elenco as g

RADICE = Path(__file__).resolve().parents[1]
GUIDA = "docs/guida/guardiani.md"


def errori_guida(testo: str, accese: set[str], file: set[str]) -> list[str]:
    """Cosa non torna fra la pagina per principianti e i guardiani veri: chi manca e chi è inventato."""
    sopra, _, sotto = testo.partition("\n## Pezzi di aiuto")
    righe = lambda pezzo: re.findall(r"^\| (`[^|]*) \|", pezzo, re.M)  # noqa: E731
    guardie = {n for cella in righe(sopra) for n in re.findall(r"`([^`]+)`", cella)}
    aiuti = {n for cella in righe(sotto) for n in re.findall(r"`([^`]+)`", cella)}
    problemi = [f"guardia accesa che manca nella pagina: {n}" for n in sorted(accese - guardie)]
    problemi += [f"la pagina chiama guardia una cosa che non è accesa: {n}" for n in sorted(guardie - accese)]
    problemi += [f"pezzo di aiuto che manca nella pagina: {n}" for n in sorted(file - accese - aiuti)]
    problemi += [f"pezzo di aiuto inventato: {n}" for n in sorted(aiuti - (file - accese))]
    return problemi


def copia_minima(foglio: dict | None = None, *, hook: dict | None = None) -> Path:
    """Una radice temporanea con foglio, esempio, pagina e i guardiani veri (o quelli dati)."""
    radice = Path(tempfile.mkdtemp())
    (radice / ".claude").mkdir()
    (radice / "tools" / "hooks").mkdir(parents=True)
    (radice / "docs" / "architettura").mkdir(parents=True)
    foglio = foglio or g.carica(RADICE)
    (radice / g.FOGLIO).write_text(json.dumps(foglio), encoding="utf-8")
    (radice / g.PAGINA).write_text("# Pagina finta\n\n" + g.testo_blocco(foglio) + "\n", encoding="utf-8")
    for nome, testo in (hook or {}).items():
        (radice / "tools" / "hooks" / f"{nome}.py").write_text(testo, encoding="utf-8")
    return radice


def foglio_con(comandi: list[str], matcher: str | None = "Bash") -> dict:
    gruppo = {"hooks": [{"type": "command", "command": c} for c in comandi]}
    if matcher:
        gruppo["matcher"] = matcher
    return {"hooks": {"PreToolUse": [gruppo]}}


def comando(nome: str) -> str:
    return f'f="$CLAUDE_PROJECT_DIR/tools/hooks/{nome}.py"; [ -f "$f" ] || exit 0; exec python3 "$f"'


class TestProgettoVero(unittest.TestCase):
    def test_tre_elenchi_uguali(self):
        foglio = g.carica(RADICE)
        esempio = json.loads((RADICE / g.ESEMPIO).read_text(encoding="utf-8"))
        self.assertGreater(len(g.nomi(foglio)), 20)
        self.assertEqual(g.nomi(esempio), g.nomi(foglio))
        if not (RADICE / "docs" / "architettura").is_dir():
            self.skipTest("manca tutta la cartella docs/architettura (copia pubblica, main): niente pagina da confrontare")
        pagina = (RADICE / g.PAGINA).read_text(encoding="utf-8")  # se la cartella c'è e la pagina no: rossa
        self.assertEqual(g.nomi_in_pagina(pagina), g.nomi(foglio))

    def test_esempio_e_pagina_sono_quelli_generati(self):
        self.assertEqual(g.disallineati(RADICE), [])

    def test_ogni_guardiano_parte_senza_errori(self):
        self.assertEqual(g.non_partono(RADICE), [])

    def test_ogni_matcher_nomina_uno_strumento_che_esiste(self):
        self.assertEqual(g.matcher_senza_strumenti(g.carica(RADICE)), [])

    def test_nessun_file_manca(self):
        self.assertEqual(g.file_mancanti(RADICE), [])

    def test_controlla_dal_progetto_risponde_zero(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(g.main(["--controlla"], RADICE), 0)


class TestGuidaGuardiani(unittest.TestCase):
    PAGINA = "| `a` | ferma |\n\n## Pezzi di aiuto\n\n| `b`, `c` | aiuta |\n"

    def test_la_guida_ha_tutte_le_guardie_vere_e_nessuna_inventata(self):
        if not (RADICE / "docs" / "guida").is_dir():
            self.skipTest("manca tutta la cartella docs/guida (copia pubblica, main)")
        testo = (RADICE / GUIDA).read_text(encoding="utf-8")
        file = {p.stem for p in (RADICE / "tools" / "hooks").glob("*.py")}
        self.assertEqual(errori_guida(testo, set(g.nomi(g.carica(RADICE))), file), [])

    def test_pagina_giusta_e_verde(self):
        self.assertEqual(errori_guida(self.PAGINA, {"a"}, {"a", "b", "c"}), [])

    def test_guardia_nuova_senza_riga_e_rossa(self):
        self.assertIn("manca nella pagina: d", errori_guida(self.PAGINA, {"a", "d"}, {"a", "b", "c", "d"})[0])

    def test_guardia_inventata_e_rossa(self):
        self.assertIn("non è accesa: a", errori_guida(self.PAGINA, set(), {"b", "c"})[0])

    def test_pezzo_di_aiuto_mancante_o_inventato_e_rosso(self):
        self.assertEqual(errori_guida(self.PAGINA, {"a"}, {"a", "b", "d"}),
                         ["pezzo di aiuto che manca nella pagina: d", "pezzo di aiuto inventato: c"])


class TestRotture(unittest.TestCase):
    def setUp(self):
        self.radice = copia_minima()
        for p in (RADICE / "tools" / "hooks").glob("*.py"):
            shutil.copy(p, self.radice / "tools" / "hooks" / p.name)
        shutil.copy(RADICE / g.ESEMPIO, self.radice / g.ESEMPIO)
        self.addCleanup(shutil.rmtree, self.radice, True)

    def test_copia_intatta_e_verde(self):
        self.assertEqual(g.disallineati(self.radice), [])

    def test_guardiano_tolto_dall_esempio_e_rosso_con_il_nome(self):
        esempio = self.radice / g.ESEMPIO
        dati = json.loads(esempio.read_text(encoding="utf-8"))
        dati["hooks"]["Stop"][0]["hooks"].pop()
        esempio.write_text(json.dumps(dati, indent=2), encoding="utf-8")
        nomi = g.nomi(g.carica(self.radice))
        mancante = [n for n in nomi if n not in g.nomi(dati)]
        self.assertTrue(mancante)
        rosse = [r for r in g.disallineati(self.radice) if g.ESEMPIO in r]
        self.assertTrue(rosse)
        self.assertIn(mancante[0], rosse[0])

    def test_esempio_che_manca_e_rosso(self):
        (self.radice / g.ESEMPIO).unlink()
        self.assertIn("file assente", g.disallineati(self.radice)[0])

    def test_esempio_non_json_e_rosso(self):
        (self.radice / g.ESEMPIO).write_text("{{", encoding="utf-8")
        self.assertIn("manca:", g.disallineati(self.radice)[0])

    def test_pagina_con_un_nome_tolto_e_rossa(self):
        pagina = self.radice / g.PAGINA
        pagina.write_text(pagina.read_text(encoding="utf-8").replace("`soldi`, ", ""), encoding="utf-8")
        rosse = [r for r in g.disallineati(self.radice) if g.PAGINA in r]
        self.assertTrue(rosse)
        self.assertIn("manca: soldi", rosse[0])

    def test_file_che_non_c_e_e_rosso_con_il_nome(self):
        (self.radice / "tools" / "hooks" / "soldi.py").unlink()
        self.assertIn("soldi: manca tools/hooks/soldi.py", g.file_mancanti(self.radice))
        with redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(g.main(["--controlla"], self.radice), 1)
        self.assertIn("soldi", uscita.getvalue())

    def test_riscrivi_ripara_le_copie(self):
        (self.radice / g.ESEMPIO).write_text("{}", encoding="utf-8")
        self.assertEqual(g.main([], self.radice), 0)
        self.assertEqual(g.disallineati(self.radice), [])

    def test_cartella_docs_senza_pagina_e_rossa(self):
        (self.radice / g.PAGINA).unlink()
        self.assertTrue(any("non c'è" in r for r in g.disallineati(self.radice)))

    def test_senza_cartella_docs_la_pagina_non_si_chiede(self):
        shutil.rmtree(self.radice / "docs")
        self.assertEqual(g.disallineati(self.radice), [])

    def test_riscrivi_senza_pagina_e_senza_segni(self):
        (self.radice / g.PAGINA).write_text("niente segni\n", encoding="utf-8")
        g.riscrivi(self.radice)
        self.assertEqual((self.radice / g.PAGINA).read_text(encoding="utf-8"), "niente segni\n")
        (self.radice / g.PAGINA).unlink()
        g.riscrivi(self.radice)
        self.assertEqual(g.nomi_in_pagina(""), [])


class TestGuardianiFinti(unittest.TestCase):
    def prova(self, hook: dict, nomi: list[str], matcher="Bash"):
        radice = copia_minima(foglio_con([comando(n) for n in nomi], matcher), hook=hook)
        self.addCleanup(shutil.rmtree, radice, True)
        return radice

    def test_guardiano_sano_parte(self):
        radice = self.prova({"sano": "import sys\nsys.stdin.read()\n"}, ["sano"])
        self.assertEqual(g.non_partono(radice), [])

    def test_guardiano_che_solleva_un_errore_e_rosso(self):
        radice = self.prova({"rotto": "raise RuntimeError('boom')\n"}, ["rotto"])
        problemi = g.non_partono(radice)
        self.assertEqual(len(problemi), 1)
        self.assertIn("rotto", problemi[0])

    def test_guardiano_che_esce_con_errore_e_rosso(self):
        radice = self.prova({"esce": "import sys\nsys.exit(3)\n"}, ["esce"])
        self.assertIn("esce: esce con 3", g.non_partono(radice)[0])

    def test_guardiano_che_non_risponde_e_rosso(self):
        radice = self.prova({"lento": "pass\n"}, ["lento"])
        import subprocess
        with mock.patch.object(g.subprocess, "run", side_effect=subprocess.TimeoutExpired("sh", 60)):
            self.assertIn("lento: non risponde", g.non_partono(radice)[0])

    def test_comando_su_file_che_non_c_e_non_passa_in_silenzio(self):
        radice = self.prova({}, ["fantasma"])
        self.assertEqual(g.non_partono(radice), [])  # il comando da solo salta in silenzio...
        self.assertEqual(g.file_mancanti(radice), ["fantasma: manca tools/hooks/fantasma.py"])  # ...la prova no

    def test_matcher_che_non_nomina_strumenti_e_rosso(self):
        foglio = foglio_con([comando("x")], "Bsh|Edt")
        problemi = g.matcher_senza_strumenti(foglio)
        self.assertEqual(len(problemi), 1)
        self.assertIn("Bsh|Edt", problemi[0])

    def test_matcher_mcp_e_nessun_matcher_vanno_bene(self):
        self.assertEqual(g.matcher_senza_strumenti(foglio_con([comando("x")], "mcp__.*post_message")), [])
        self.assertEqual(g.matcher_senza_strumenti(foglio_con([comando("x")], None)), [])

    def test_comando_senza_guardiano_non_conta(self):
        self.assertIsNone(g.nome_guardiano("echo ciao"))
        self.assertEqual(g.nomi(foglio_con(["echo ciao", comando("a"), comando("a")])), ["a"])

    def test_esempio_e_indipendente_dal_foglio(self):
        foglio = foglio_con([comando("a")])
        copia = copy.deepcopy(foglio)
        g.esempio_da(foglio)
        self.assertEqual(foglio, copia)


class TestAvvio(unittest.TestCase):
    def test_da_riga_di_comando_controlla_e_esce_con_zero(self):
        import os
        import runpy
        import sys
        import warnings
        vecchio = os.getcwd()
        os.chdir(RADICE)
        self.addCleanup(os.chdir, vecchio)
        with mock.patch.object(sys, "argv", ["guardiani_elenco", "--controlla"]), warnings.catch_warnings(), \
                redirect_stdout(io.StringIO()):
            warnings.simplefilter("ignore", RuntimeWarning)
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_module("tools.guardiani_elenco", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
