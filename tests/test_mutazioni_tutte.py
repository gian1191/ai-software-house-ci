"""Tutti gli errori finti di un file (tools/mutazioni_tutte.py), su un progetto finto in una cartella temporanea."""
import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import mutazioni_tutte as mt
from tools import percorsi

# Un modulo di dieci righe: le prove guardano grande() e pari(), nessuna guarda segno().
CODICE = ("def grande(a):\n    return a > 1\n\n\ndef pari(n):\n    return n % 2 == 0 and n != 7\n\n\n"
          "def segno(x):\n    return x >= 0 or False\n")
PROVA_GRANDE = ("import unittest\nfrom tools import calcolo\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                "        self.assertTrue(calcolo.grande(2))\n        self.assertFalse(calcolo.grande(1))\n")
PROVA_PARI = ("import unittest\nfrom tools import calcolo\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
              "        self.assertTrue(calcolo.pari(4))\n        self.assertFalse(calcolo.pari(3))\n"
              "        self.assertFalse(calcolo.pari(7))\n")
# `not in` e `is not` sono un solo segno; il `in` dei `for` (anche dentro [...]) non è un punto.
SEGNI = ("def f(a, b):\n    return a not in b and a is not None or b is None\n\n\n"
         "def g(c):\n    return [x for x in c if x in (1, 2)] + [y for y, z in c]\n\n\nfor k in []:\n    pass\n")
SEGNI_ATTESI = [(2, "not in", "in"), (2, "and", "or"), (2, "is not", "is"), (2, "or", "and"), (2, "is", "is not"),
                (6, "in", "not in")]
ATTESI = [(2, ">"), (6, "=="), (6, "and"), (6, "!="), (10, ">="), (10, "or"), (10, "False")]
JS = "function grande(a) {\n  return a > 1 && true;\n}\nmodule.exports = { grande };\n"
PROVA_JS = ('"use strict";\nconst test = require("node:test");\nconst assert = require("node:assert");\n'
            'const { grande } = require("../../templates/office/mini.js");\n'
            'test("grande", () => { assert.strictEqual(grande(2), true); });\n')


def progetto(radice: Path, codice: str = CODICE, prove: dict | None = None) -> Path:
    (radice / "tools").mkdir(parents=True)
    (radice / "tests").mkdir()
    (radice / "tools" / "calcolo.py").write_text(codice, encoding="utf-8")
    for nome, testo in ({"test_grande.py": PROVA_GRANDE, "test_pari.py": PROVA_PARI} if prove is None else prove).items():
        (radice / "tests" / nome).write_text(testo, encoding="utf-8")
    return radice


class Base(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.d = Path(cartella.name)
        self.radice = progetto(self.d / "r")
        self.runs = self.d / "runs"
        self.base = self.d / "base.json"
        self.detti: list[str] = []
        ambiente = mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def misura(self, **kw):
        kw.setdefault("say", self.detti.append)
        return mt.misura("tools/calcolo.py", self.radice, self.runs, base=self.base, **kw)

    def stato(self):
        return json.loads((self.runs / "tools__calcolo.py.json").read_text(encoding="utf-8"))

    def rapporto(self):
        return (self.runs / "tools__calcolo.py.md").read_text(encoding="utf-8")


class TestPunti(unittest.TestCase):
    def test_elenco_completo_e_in_ordine(self):
        self.assertEqual([(m.riga, m.prima) for m in mt.punti(CODICE, "tools/calcolo.py")], ATTESI)

    def test_js_salta_testi_commenti_regex_e_frecce(self):
        testo = ('const a = x === 1 && y; // a == b\nvar s = "p == q", t = \'u < v\';\nif (z >= 2 || ok) f(true, w.false);\n'
                 "const r = /a == b/g, d = n / 2 > 1, f = (q) => q >> 1;\nreturn /x < y/.test(s);\n"
                 "/* c < d\n e > f */ e = k < 3; g = `h == ${i}`;\ns = 'senza fine\\' == 1\nh = \"a\" // fine")
        trovati = [(m.riga, m.prima) for m in mt.punti(testo, "m.js")]
        self.assertEqual(trovati, [(1, "==="), (1, "&&"), (3, ">="), (3, "||"), (3, "true"), (4, ">"), (7, "<")])
        self.assertEqual(mt.punti("x = 1 /* aperto", "m.js"), [])
        self.assertEqual(mt.punti("r = /[/] == 1/;\nz = `aperto == 1", "m.js"), [])

    def test_muta_e_contrari(self):
        m = mt.punti(JS, "a/mini.js")[0]
        self.assertEqual(mt.muta(JS, m).split("\n")[1], "  return a <= 1 && true;")
        p = mt.punti(CODICE, "tools/calcolo.py")[2]
        self.assertEqual(mt.muta(CODICE, p).split("\n")[5], "    return n % 2 == 0 or n != 7")

    def test_not_in_is_e_is_not_tutti_leggibili(self):
        trovati = mt.punti(SEGNI, "tools/segni.py")
        self.assertEqual([(m.riga, m.prima, mt.contrario(m)) for m in trovati], SEGNI_ATTESI)
        for m in trovati:
            self.assertEqual(mt.perche_non_valido(mt.muta(SEGNI, m), "tools/segni.py"), "", m)
        self.assertEqual(mt.muta(SEGNI, trovati[0]).split("\n")[1], "    return a in b and a is not None or b is None")
        self.assertEqual(mt.muta(SEGNI, trovati[2]).split("\n")[1], "    return a not in b and a is None or b is None")
        largo = [(m.prima, mt.contrario(m)) for m in mt.punti("a = b not  in c\n", "t.py")]
        self.assertEqual(largo, [("not  in", "in")])
        self.assertEqual(mt.punti("x = (\n", "t.py"), [])
        self.assertEqual(mt.punti("a = not \\\n  b\n", "t.py"), [])  # `not` da solo (a capo) non è un punto

    def test_file_vero_nessun_punto_scartato(self):
        modulo = "tools/ufficio_pr_stato.py"
        testo = (mt.RADICE / modulo).read_text(encoding="utf-8")
        trovati = mt.punti(testo, modulo)
        self.assertIn("not in", [m.prima for m in trovati])
        self.assertEqual([m for m in trovati if not mt.valido(mt.muta(testo, m), modulo)], [])

    def test_motivo_se_non_si_legge(self):
        self.assertEqual(mt.perche_non_valido("x = (\n", "t.py")[:8], "Python: ")


class TestMisura(Base):
    def test_viste_e_sfuggite_con_riga_e_testo(self):
        stato = self.misura()
        self.assertTrue(stato["finito"])
        self.assertEqual([(f["riga"], f["prima"]) for f in stato["fatti"]], ATTESI)
        self.assertEqual([f["esito"] for f in stato["fatti"]], ["vista"] * 4 + ["sfuggita"] * 3)
        self.assertEqual(mt.conti(stato), {"provati": 7, "viste": 4, "rosse": 4, "tempo": 0, "sfuggite": 3,
                                           "non_misurabili": 0, "non_validi": 0, "voto": 57})
        testo = self.rapporto()
        self.assertIn("tools/calcolo.py: 7 errori finti provati, 4 visti (57%): 4 da una prova rossa, "
                      "0 per tempo scaduto; 3 sfuggiti.", testo)
        self.assertIn("- riga 10: «>=» → «<»\n  - prima: `return x >= 0 or False`\n  - dopo:  `return x < 0 or False`", testo)
        self.assertNotIn("sceso", testo)
        self.assertEqual((self.radice / "tools" / "calcolo.py").read_text(encoding="utf-8"), CODICE)

    def interrompi_dopo(self, quante: int):
        vero, chiamate = mt.lancia, []

        def finto(*a):
            chiamate.append(a)
            if len(chiamate) == quante + 2:  # la prima chiamata è il giro senza errori finti
                raise KeyboardInterrupt
            return vero(*a)
        with mock.patch.object(mt, "lancia", side_effect=finto), self.assertRaises(KeyboardInterrupt):
            self.misura()

    def spia(self):
        vero, mutati = mt.muta, []

        def finta(testo, m):
            mutati.append((m.riga, m.prima))
            return vero(testo, m)
        return mock.patch.object(mt, "muta", side_effect=finta), mutati

    def test_interrotto_riprende_dal_quarto(self):
        self.interrompi_dopo(3)
        self.assertEqual(len(self.stato()["fatti"]), 3)
        self.assertFalse(self.stato()["finito"])
        self.assertFalse((self.runs / "tools__calcolo.py.md").exists())
        spia, mutati = self.spia()
        with spia:
            stato = self.misura()
        self.assertEqual(mutati, ATTESI[3:])
        self.assertIn("Riprendo tools/calcolo.py dall'errore finto numero 4.", self.detti)
        self.assertEqual((mt.conti(stato)["provati"], mt.conti(stato)["viste"]), (7, 4))
        self.assertIn("7 errori finti provati, 4 visti (57%): 4 da una prova rossa", self.rapporto())

    def test_da_capo_e_misura_nuova(self):
        self.interrompi_dopo(3)
        spia, mutati = self.spia()
        with spia:
            self.misura(da_capo=True)
            self.assertEqual(mutati, ATTESI)
            self.misura()
        self.assertEqual(mutati, ATTESI * 2)
        self.assertIn("La misura di tools/calcolo.py era finita: ne comincio una nuova.", self.detti)

    def test_file_cambiato_riparte_da_capo(self):
        self.interrompi_dopo(1)
        (self.radice / "tools" / "calcolo.py").write_text(CODICE + "\n", encoding="utf-8")
        self.assertEqual(len(self.misura()["fatti"]), 7)
        self.assertIn("tools/calcolo.py è cambiato dall'ultima volta: riparto da capo.", self.detti)

    def test_stato_rovinato(self):
        for rovinato in ("{rotto", '{"file": "altro.py", "fatti": []}', '{"file": "tools/calcolo.py", "fatti": 3}', "[]"):
            self.runs.mkdir(exist_ok=True)
            (self.runs / "tools__calcolo.py.json").write_text(rovinato, encoding="utf-8")
            with mock.patch.object(mt, "lancia", return_value="verdi"):
                stato = self.misura()
            self.assertEqual(len(stato["fatti"]), 7)
            self.assertEqual((self.runs / "tools__calcolo.py.rovinato.json").read_text(encoding="utf-8"), rovinato)
        self.assertIn("Lo stato di tools/calcolo.py era rovinato (messo da parte in tools__calcolo.py.rovinato.json): "
                      "riparto da capo.", self.detti)

    def test_voto_sceso_e_avviso(self):
        self.base.write_text(json.dumps({"voti": {"tools/calcolo.py": 91}}), encoding="utf-8")
        with mock.patch.object(mt.notifica_esito, "manda") as avviso:
            self.misura()
        self.assertTrue(self.rapporto().split("\n")[2].startswith("⚠️ Voto sceso da 91% a 57%."))
        avviso.assert_called_once_with("Prove più deboli", "tools/calcolo.py: Voto sceso da 91% a 57%.")
        self.base.write_text(json.dumps({"voti": {"tools/calcolo.py": 57}}), encoding="utf-8")
        with mock.patch.object(mt.notifica_esito, "manda") as avviso:
            self.misura()
        self.assertNotIn("sceso", self.rapporto())
        avviso.assert_not_called()

    def test_massimo_minuti(self):
        ore = iter([0, 0, 61])
        stato = self.misura(massimo_minuti=1, orologio=lambda: next(ore) * 2)
        self.assertEqual(len(stato["fatti"]), 1)
        self.assertFalse(stato["finito"])
        self.assertIn("Tempo finito: 1 su 7; il prossimo lancio riprende da qui.", self.detti)

    def test_tempo_scaduto_conta_come_visto_e_nel_totale(self):
        with mock.patch.object(mt, "lancia", side_effect=["verdi", "rosse", "verdi"] + ["tempo"] * 5):
            stato = self.misura()
        self.assertFalse(stato["base_lenta"])
        self.assertEqual(mt.conti(stato), {"provati": 7, "viste": 6, "rosse": 1, "tempo": 5, "sfuggite": 1,
                                           "non_misurabili": 0, "non_validi": 0, "voto": 86})
        self.assertIn("7 errori finti provati, 6 visti (86%): 1 da una prova rossa, 5 per tempo scaduto; 1 sfuggito.",
                      self.rapporto())

    def test_prove_lente_in_partenza_non_misurabile(self):
        with mock.patch.object(mt.critici, "LIMITE_BASE", 0), \
                mock.patch.object(mt, "lancia", side_effect=["verdi", "rosse"] + ["tempo"] * 6):
            stato = self.misura()
        self.assertTrue(stato["base_lenta"])
        self.assertEqual([f["esito"] for f in stato["fatti"]], ["vista"] + ["non misurabile"] * 6)
        self.assertEqual((mt.conti(stato)["provati"], mt.conti(stato)["voto"]), (1, 100))
        self.assertIn("1 errore finto provato, 1 visto (100%): 1 da una prova rossa, 0 per tempo scaduto; 0 sfuggiti.\n"
                      "Non misurabili, fuori dal voto (tempo scaduto, ma le prove erano lente già senza errori finti): 6.",
                      self.rapporto())
        with mock.patch.object(mt.critici, "LIMITE_BASE", 0), \
                mock.patch.object(mt, "lancia", side_effect=["verdi"] + ["tempo"] * 7):
            self.misura()
        self.assertIn("niente da misurare (nessun errore finto si è potuto provare)", self.rapporto())
        self.assertIsNone(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base))
        esiti = iter(["verdi", "rosse"] + ["tempo"] * 6)

        def piano(*_):  # 0,05 secondi senza errori finti: più di un terzo del massimo (0,1), meno del massimo intero
            esito = next(esiti)
            time.sleep(0.05 if esito == "verdi" else 0)
            return esito
        with mock.patch.object(mt.critici, "LIMITE_BASE", 0.1), mock.patch.object(mt, "lancia", side_effect=piano):
            self.assertTrue(self.misura()["base_lenta"])

    def test_non_validi_elencati_con_il_motivo(self):
        with mock.patch.object(mt, "perche_non_valido", side_effect=["Python: invalid syntax"] + [""] * 6), \
                mock.patch.object(mt, "lancia", return_value="verdi"):
            stato = self.misura()
        self.assertEqual(stato["fatti"][0]["motivo"], "Python: invalid syntax")
        self.assertIn("6 errori finti provati, 0 visti (0%): 0 da una prova rossa, 0 per tempo scaduto; 6 sfuggiti.\n"
                      "Non contati, perché il file non si leggeva più: 1.\n"
                      "- riga 2: «>» → «<=»: Python: invalid syntax", self.rapporto())

    def test_segni_nuovi_tutti_provati(self):
        (self.radice / "tools" / "calcolo.py").write_text(SEGNI, encoding="utf-8")
        with mock.patch.object(mt, "lancia", side_effect=["verdi"] + ["rosse"] * 6):
            stato = self.misura()
        self.assertEqual([(f["riga"], f["prima"], f["dopo"], f["esito"]) for f in stato["fatti"]],
                         [(*a, "vista") for a in SEGNI_ATTESI])
        self.assertNotIn("Non contati", self.rapporto())

    def test_niente_da_misurare(self):
        (self.radice / "tools" / "calcolo.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        with mock.patch.object(mt, "lancia") as lancia:
            stato = self.misura()
        lancia.assert_not_called()
        self.assertTrue(stato["finito"])
        self.assertEqual(self.rapporto(), "# Errori finti in tools/calcolo.py\n\n"
                                          "tools/calcolo.py: niente da misurare (nessun punto da rovesciare).\n")
        self.assertIsNone(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base))
        self.assertFalse(self.base.exists())

    def test_tempo_scaduto_vero(self):
        self.assertEqual(mt.lancia([sys.executable, "-c", "import time; time.sleep(5)"], self.d, 0.3), "tempo")

    def test_senza_prove_e_prove_gia_rosse(self):
        for nome in ("test_grande.py", "test_pari.py"):
            (self.radice / "tests" / nome).unlink()
        self.assertEqual(self.misura()["fatti"], [])
        self.assertIn("nessuna prova nomina questo file", self.rapporto())
        (self.radice / "tests" / "test_rossa.py").write_text(PROVA_GRANDE.replace("assertTrue", "assertFalse"), encoding="utf-8")
        stato = self.misura()
        self.assertTrue(stato["base_rossa"] and stato["finito"])
        self.assertIn("le prove sono rosse (o troppo lente) già senza errori finti", self.rapporto())

    def test_copie_vecchie_tolte_all_avvio(self):
        tmp = self.d / "tmp"
        vecchio = time.time() - 2 * mt.UN_ORA
        for nome in ("mutazioni-tutte-vecchia", "mutazioni-tutte-altra", "mutazioni-tutte-nuova", "altra-vecchia"):
            (tmp / nome / "copia").mkdir(parents=True)
            if nome != "mutazioni-tutte-nuova":
                os.utime(tmp / nome, (vecchio, vecchio))
        (tmp / "mutazioni-tutte-file").write_text("x", encoding="utf-8")
        os.utime(tmp / "mutazioni-tutte-file", (vecchio, vecchio))
        os.symlink(tmp / "altra-vecchia", tmp / "mutazioni-tutte-link")
        copie = []

        def finto(argv, copia, limite):
            copie.append(copia)
            return "rosse" if len(copie) > 1 else "verdi"
        with mock.patch.object(mt, "lancia", side_effect=finto):
            self.misura(temporanea=tmp)
        self.assertEqual(sorted(p.name for p in tmp.iterdir()),
                         ["altra-vecchia", "mutazioni-tutte-file", "mutazioni-tutte-link", "mutazioni-tutte-nuova"])
        self.assertIn("Tolte 2 copie del progetto rimaste da lanci interrotti.", self.detti)
        self.assertTrue(all(c.parent.parent == tmp and c.parent.name.startswith("mutazioni-tutte-") for c in copie))
        self.assertEqual(len(copie), 8)
        (tmp / "mutazioni-tutte-sola").mkdir()
        os.utime(tmp / "mutazioni-tutte-sola", (vecchio, vecchio))
        self.assertEqual(mt.pulisci_copie(tmp, say=self.detti.append), 1)
        self.assertIn("Tolta 1 copia del progetto rimasta da un lancio interrotto.", self.detti)
        self.assertEqual(mt.pulisci_copie(tmp, adesso=time.time() + 2 * mt.UN_ORA, say=self.detti.append), 1)
        self.assertEqual(mt.pulisci_copie(self.d / "non-c-e"), 0)
        (tmp / "mutazioni-tutte-sparita").mkdir()  # sparita tra l'elenco e la lettura dell'ora: si lascia stare
        with mock.patch.object(mt.Path, "stat", side_effect=FileNotFoundError), \
                mock.patch.object(mt.Path, "is_dir", return_value=True):
            self.assertEqual(mt.pulisci_copie(tmp, say=self.detti.append), 0)
        self.assertTrue((tmp / "mutazioni-tutte-sparita").is_dir())

    def test_copia_viva_ritoccata(self):
        tmp = self.d / "tmp"
        tmp.mkdir()
        with mock.patch.object(mt, "lancia", side_effect=["verdi"] + ["rosse"] * 7), \
                mock.patch.object(mt.os, "utime", wraps=os.utime) as tocco:
            self.misura(temporanea=tmp)
        vive = [Path(c.args[0]) for c in tocco.call_args_list if Path(c.args[0]).parent == tmp]
        self.assertEqual(len(vive), 7)  # dopo ogni errore finto, la cartella della copia
        self.assertTrue(vive[0].name.startswith("mutazioni-tutte-"))

    def test_cartella_da_percorsi(self):
        self.assertEqual(mt.CARTELLA, percorsi.cartella_ordini().parent / "mutazioni-tutte")
        self.assertEqual(mt.CARTELLA, mt.RADICE / "runs" / "mutazioni-tutte")

    def test_passa_dal_limite_di_carico(self):
        with mock.patch.object(mt.load_guard, "slot", wraps=mt.load_guard.slot) as posto, \
                mock.patch.object(mt, "lancia", return_value="rosse"):
            self.misura()
        self.assertEqual(posto.call_args.args[0], "suite")


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestJs(Base):
    def test_file_js_con_le_sue_prove(self):
        pagina = self.radice / "templates" / "office"
        pagina.mkdir(parents=True)
        (pagina / "mini.js").write_text(JS, encoding="utf-8")
        (self.radice / "tests" / "js").mkdir()
        (self.radice / "tests" / "js" / "mini.test.js").write_text(PROVA_JS, encoding="utf-8")
        (self.radice / "tests" / "js" / "altra.test.js").write_text('require("./maxi.js");\n', encoding="utf-8")
        self.assertEqual(mt.prove_di("templates/office/mini.js", self.radice), ["tests/js/mini.test.js"])
        stato = mt.misura("templates/office/mini.js", self.radice, self.runs, say=self.detti.append, base=self.base)
        self.assertEqual([(f["prima"], f["esito"]) for f in stato["fatti"]], [(">", "vista"), ("&&", "sfuggita"), ("true", "vista")])

    def test_js_che_non_si_legge_e_node_assente(self):
        self.assertFalse(mt.valido("a = ;\n", "x.js"))
        self.assertTrue(mt.perche_non_valido("a = ;\n", "x.js").startswith("node: SyntaxError"))
        self.assertTrue(mt.valido("module.exports = 1;\nreturn;\n", "x.js"))
        self.assertTrue(mt.valido("const m = import('y');\nreturn;\n", "x.js"))
        with mock.patch.object(mt.subprocess, "run", side_effect=OSError):
            self.assertFalse(mt.valido("", "x.js"))
            self.assertEqual(mt.perche_non_valido("", "x.js"), "node non risponde: OSError")
            self.assertEqual(mt.lancia(["node"], self.d, 5), "rosse")
        with mock.patch.object(mt.subprocess, "run", return_value=mock.Mock(returncode=1, stderr=b"")):
            self.assertEqual(mt.perche_non_valido("", "x.js"), "node: non si legge")

    def test_node_parte_senza_la_memoria_dei_programmi_gia_letti(self):
        # G14: anche qui Node non prende per buona la memoria lasciata nella cartella provvisoria.
        ambienti = []

        def finto(argv, **opzioni):
            ambienti.append((argv[:2], opzioni.get("env")))
            return mock.Mock(returncode=0, stderr=b"")

        # G44: l'interruttore a «0», così la prova non conta su quello che il computer ha già acceso (il Mac sì).
        voci = {"NODE_COMPILE_CACHE": "/tmp/memoria-avvelenata", "NODE_DISABLE_COMPILE_CACHE": "0"}
        with mock.patch.dict(os.environ, voci), mock.patch.object(mt.subprocess, "run", side_effect=finto):
            mt.lancia(mt.comando("templates/office/mini.js", ["tests/js/mini.test.js"]), self.d, 5)
            mt.perche_non_valido("let a = 1;\n", "x.js")
        self.assertEqual([argv for argv, _ in ambienti], [["node", "--test"], ["node", "--check"]])
        for _, env in ambienti:
            self.assertEqual(env.get("NODE_DISABLE_COMPILE_CACHE"), "1")
            self.assertFalse("NODE_COMPILE_CACHE" in env, "Node riceve ancora la memoria della cartella provvisoria")
            self.assertTrue("PATH" in env)

    def test_js_modulo_controllato_come_modulo(self):
        modulo = "export function grande(a) {\n  return a > 1;\n}\nimport { x } from './y.js';\n"
        self.assertTrue(mt.valido(modulo, "x.js"))
        self.assertFalse(mt.valido(modulo + "return;\n", "x.js"))  # come modulo, `return` fuori da una funzione no
        self.assertEqual([m.prima for m in mt.punti(modulo, "x.js")], [">"])
        self.assertTrue(all(mt.valido(mt.muta(modulo, m), "x.js") for m in mt.punti(modulo, "x.js")))


class TestBaseElencoMain(Base):
    def test_aggiorna_base(self):
        self.assertIsNone(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base))
        with mock.patch.object(mt, "lancia", side_effect=["verdi", "rosse", "rosse", KeyboardInterrupt]), \
                self.assertRaises(KeyboardInterrupt):
            self.misura()
        self.assertIsNone(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base))
        self.misura()
        self.assertEqual(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base), 57)
        self.assertEqual(mt.leggi_base(self.base), {"tools/calcolo.py": 57})
        self.base.write_text('{"voti": []}', encoding="utf-8")
        self.assertEqual(mt.leggi_base(self.base), {})
        self.base.write_text("rotto", encoding="utf-8")
        self.assertEqual(mt.leggi_base(self.base), {})
        self.assertEqual(mt.aggiorna_base("tools/calcolo.py", self.runs, self.base), 57)

    def test_file_veri_del_progetto(self):
        voci = mt.elenco()
        self.assertGreater(len(voci), 30)
        for modulo, sigla in voci:
            self.assertTrue((mt.RADICE / modulo).is_file(), modulo)
            self.assertTrue(modulo.endswith((".py", ".js")), modulo)
            self.assertRegex(sigla, r"^(C71|C80|B63)(\+(C71|C80|B63))*$")
        self.assertEqual(mt.leggi_base(), json.loads(mt.BASE.read_text(encoding="utf-8"))["voti"])

    def test_main(self):
        uscita = io.StringIO()
        with redirect_stdout(uscita):
            self.assertEqual(mt.main(["--elenco"]), 0)
            self.assertEqual(mt.main([]), 2)
            self.assertEqual(mt.main(["tools/session_sync.sh"]), 2)
            self.assertEqual(mt.main(["tools/non_c_e.py"]), 2)
            with mock.patch.object(mt, "misura") as misura:
                self.assertEqual(mt.main(["tools/gate.py", "--massimo-minuti", "30", "--da-capo"]), 0)
            misura.assert_called_once_with("tools/gate.py", massimo_minuti=30.0, da_capo=True)
            with mock.patch.object(mt, "aggiorna_base", side_effect=[None, 80]):
                self.assertEqual(mt.main(["tools/gate.py", "--aggiorna-base"]), 1)
                self.assertEqual(mt.main(["tools/gate.py", "--aggiorna-base"]), 0)
        self.assertIn("tools/gate.py  C71", uscita.getvalue())
        self.assertIn("Nessuna misura finita di tools/gate.py.", uscita.getvalue())
        self.assertIn("Base di tools/gate.py: 80%", uscita.getvalue())

    def test_come_script(self):
        with mock.patch.object(sys, "argv", ["x", "--elenco"]), redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as fine:
            runpy.run_module("tools.mutazioni_tutte", run_name="__main__")
        self.assertEqual(fine.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
