"""O14: il colore di una richiesta nasce dai file toccati, e chi lavora non può abbassarlo a mano."""
import io
import json
import runpy
import subprocess
import sys
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tools import semaforo_richiesta as s

PAGINA = "templates/office/nuova.html"
TESTI = "templates/office/traduttore.json"


class Colore(unittest.TestCase):
    def test_tabella_dei_casi(self):
        casi = [
            ([TESTI], s.VERDE),
            (["templates/office/app_tema.css", "docs/guida/01-cosa-fa.md", "README.md"], s.VERDE),
            ([PAGINA], s.GIALLO),
            (["templates/office/app_tema.js"], s.GIALLO),
            (["tools/un_modulo_mai_visto.py"], s.GIALLO),
            (["databases/docker-compose.yml"], s.GIALLO),
            (["tools/office_i18n_voci.py"], s.GIALLO),
            (["tests/test_workflow_ci.py"], s.ROSSO),
            (["tests/test_git_annidato.py"], s.ROSSO),
            (["templates/progetto_nuovo/claude_settings.json"], s.ROSSO),
            (["tools/install_git_hooks.sh"], s.ROSSO),
            (["tools/comandi_distruttivi_regola.py"], s.ROSSO),
            (["tools/dati_privati.py"], s.ROSSO),
            (["tools/pubblico_scanner.py"], s.ROSSO),
            (["tools/promozione_ci.py"], s.ROSSO),
            (["tools/promozione_verifica.py"], s.ROSSO),
            (["tools/promuovi.py"], s.ROSSO),
            (["model_gateway.py"], s.ROSSO),
            ([], s.GIALLO),
            (["tools/hooks/main_protetto.py"], s.ROSSO),
            (["tools/workspace.py"], s.ROSSO),
            ([".github/workflows/ci.yml"], s.ROSSO),
            (["tools/semaforo_richiesta.py"], s.ROSSO),
            (["tests/test_semaforo_richiesta.py"], s.ROSSO),
            (["CLAUDE.md"], s.ROSSO),
            (["docs/guida/x.md", "sotto/CLAUDE.md"], s.ROSSO),
            (["tools/pagamenti.py"], s.ROSSO),
            (["tools/chiavi_casa.py"], s.ROSSO),
            (["tools/permessi.py"], s.ROSSO),
            (["tools/soldi_spesi.py"], s.ROSSO),
            (["tools/recinto.py"], s.ROSSO),
            (["tests/test_regola_nuova.py"], s.ROSSO),
            (["requirements-ci.txt"], s.ROSSO),
            (["Tools/Hooks/X.py"], s.ROSSO),
            (["../fuori.py"], s.ROSSO),
            ([TESTI, PAGINA], s.GIALLO),
            ([TESTI, "tools/hooks/soldi.py"], s.ROSSO),
        ]
        for file, atteso in casi:
            with self.subTest(file=file):
                self.assertEqual(s.colore(file)[0], atteso)

    def test_ogni_prova_di_regola_e_rossa(self):
        marcate = s.prove_di_regola.moduli(s.RADICE)
        self.assertGreater(len(marcate), 20)
        for nome in marcate:
            with self.subTest(nome=nome):
                self.assertEqual(s.colore([f"tests/{nome}.py"])[0], s.ROSSO)

    def test_il_perche_nomina_il_file_e_ne_conta_gli_altri(self):
        riga = s.riga(["tools/hooks/a.py", "tools/hooks/b.py", "tools/hooks/c.py", "tools/hooks/d.py"])
        self.assertTrue(riga.startswith("Semaforo: 🔴 rosso — "))
        self.assertIn("tools/hooks/a.py", riga)
        self.assertIn("e altri 1", riga)
        self.assertEqual(s.riga([]), "Semaforo: 🟡 giallo — nessun file letto")

    def test_un_nome_strano_non_rompe_la_riga(self):
        riga = s.riga(["x\n<!--`.py"])
        self.assertNotIn("\n", riga)
        self.assertNotIn("<!--", riga)


class Corpo(unittest.TestCase):
    def test_in_cima_e_con_le_prove(self):
        corpo = s.nuovo_corpo("## Cosa cambia\nx\n", ["README.md"], "abcdef123456", {})
        self.assertEqual(corpo.splitlines()[1], s.riga(["README.md"]))
        for nome in ("prove mirate", "prove di regola", "righe nuove coperte", "giro pubblico", "Sonar"):
            self.assertIn(f"- ❌ {nome} — non risulta", corpo)
        self.assertNotIn("foto", corpo)
        self.assertIn("abcdef1", corpo)
        self.assertIn("## Cosa cambia", corpo)

    def test_esiti_e_foto(self):
        corpo = s.nuovo_corpo("", [PAGINA], "a" * 40, {"mirate": True, "sonar": False}, "https://x.test/f.png")
        self.assertIn("- ✅ prove mirate", corpo)
        self.assertIn("- ❌ Sonar — rosso", corpo)
        self.assertIn("- ✅ foto della pagina — https://x.test/f.png", corpo)
        self.assertIn("- ❌ foto della pagina — manca", s.nuovo_corpo("", [PAGINA], "a", {}))

    def test_segni_girati_non_rompono(self):
        corpo = s.nuovo_corpo(f"{s.FINE}\n{s.INIZIO}\ntesto", [TESTI], "a", {})
        self.assertTrue(corpo.startswith(s.INIZIO))
        self.assertIn("testo", corpo)

    def test_rimette_il_blocco_senza_doppioni_e_dopo_la_firma(self):
        firma = '<!-- claude-projects-attribution: {} -->\n_Requested by **X**_\n'
        uno = s.nuovo_corpo(firma + "\ntesto", [TESTI], "a", {})
        due = s.nuovo_corpo(uno, ["tools/hooks/x.py"], "b", {})
        self.assertTrue(due.startswith(firma))
        self.assertEqual(due.count("Semaforo:"), 1)
        self.assertIn("testo", due)
        self.assertEqual(s.problemi(due, [s.ROSSO.etichetta], ["tools/hooks/x.py"], "b"), [])


class Controllo(unittest.TestCase):
    FILE = ["tools/hooks/x.py"]
    SHA = "a" * 40

    def _buono(self, file=None, **altro):
        return s.nuovo_corpo("testo", file or self.FILE, altro.get("sha", self.SHA), altro.get("esiti", {}),
                             altro.get("foto", ""))

    def _problemi(self, corpo, file=None):
        file = file or self.FILE
        return s.problemi(corpo, [s.colore(file)[0].etichetta], file, self.SHA)

    def test_giusto(self):
        self.assertEqual(self._problemi(self._buono()), [])
        self.assertEqual(self._problemi(self._buono().replace("\n", "\r\n")), [])
        self.assertEqual(self._problemi(self._buono(esiti={"mirate": True, "giro": False})), [])
        firma = ('<!-- claude-projects-attribution: {"github_login":"x"} -->\n'
                 "_Requested by **Titolare** · [project thread](https://claude.ai/code/project/c_1?thread=m_2)_\n\n")
        self.assertEqual(self._problemi(firma + self._buono()), [])
        for foto in ("", "https://x.test/f.png"):
            self.assertEqual(self._problemi(self._buono([PAGINA], foto=foto), [PAGINA]), [])
        self.assertEqual(self._problemi(self._buono() + "\nIl programma del semaforo dice verde o rosso.\n"), [])

    def test_in_cima_non_si_puo_far_leggere_un_altro_colore(self):
        buono = self._buono()
        verde = "Semaforo: 🟢 verde"
        sopra = [
            f"<!-->\n\n{verde}\n\n<!-- -->\n\n",
            f"<!--->\n\n{verde}\n\n<!-- -->\n\n",
            f"_Requested by **x** · {verde}_\n\n",
            "_Requested by **semaforo verde**_\n",
            "_Requested by **x** · 🟢 verde_\n",
            "<!-- claude-projects-attribution: {} --> 🟢 verde\n",
            "<!-- claude-projects-attribution: {--!> 🟢 verde} -->\n",
            f"{verde}\n\n",
            "<!--\n",
            "```\n",
        ]
        for testo in sopra:
            with self.subTest(sopra=testo):
                self.assertTrue(self._problemi(testo + buono))
        riga = s.riga(self.FILE)
        self.assertTrue(self._problemi(buono.replace(riga, f"{riga} → in realtà 🟢 verde")))
        self.assertTrue(self._problemi(buono.replace("🔴 rosso", "🟢 verde")))
        self.assertTrue(self._problemi("testo senza semaforo"))

    def test_sotto_niente_seconde_righe_del_semaforo(self):
        for coda in ("**Semaforo:** 🟢 verde", "## 🟢 Semaforo verde", "Semaforo： 🟢 verde", "ora Semaforo: verde",
                     self._buono()):
            with self.subTest(coda=coda[:40]):
                self.assertTrue(self._problemi(self._buono() + "\n" + coda))

    def test_l_elenco_delle_prove_deve_esserci_ed_essere_di_adesso(self):
        buono = self._buono()
        finti = [
            s.riga(self.FILE) + "\n",
            "\n".join(buono.split("\n")[:2]) + "\n",
            self._buono(sha="0" * 40, esiti={chiave: True for chiave, _ in s.PROVE}),
            buono.replace("- ❌ Sonar — non risulta\n", ""),
            buono.replace("- ❌ Sonar — non risulta", "- ✅ Sonar, tutto bene"),
            buono.replace(s.FINE, "- ✅ altro\n" + s.FINE),
            buono.replace(s.FINE, ""),
        ]
        for corpo in finti:
            with self.subTest(corpo=corpo[-80:]):
                self.assertTrue(self._problemi(corpo))
        foto = self._buono([PAGINA], foto="https://x.test/f.png")
        self.assertTrue(self._problemi(foto.replace("https://x.test/f.png", "vista a occhio"), [PAGINA]))

    def test_etichetta_sbagliata_mancante_o_doppia(self):
        for etichette in ([], [s.VERDE.etichetta], [s.ROSSO.etichetta, s.VERDE.etichetta],
                          [s.ROSSO.etichetta, "Semaforo-Verde"]):
            with self.subTest(etichette=etichette):
                self.assertTrue(s.problemi(self._buono(), etichette, self.FILE, self.SHA))


class Gh:
    """Finto `gh api`: tiene una richiesta in memoria."""

    def __init__(self, file, corpo="testo", etichette=(), quanti=None, rotto=""):
        self.file, self.quanti, self.rotto = file, len(file) if quanti is None else quanti, rotto
        self.pr = {"body": corpo, "labels": [{"name": e} for e in etichette], "head": {"sha": "c" * 40}}
        self.chiamate = []

    def __call__(self, comando, **opzioni):
        indirizzo = comando[2]
        self.chiamate.append(comando)
        if self.rotto and self.rotto in indirizzo:
            return subprocess.CompletedProcess(comando, 1, "", "errore finto")
        metodo = comando[comando.index("-X") + 1] if "-X" in comando else "GET"
        dati = json.loads(opzioni["input"]) if opzioni.get("input") else None
        if "/files?" in indirizzo:
            pagina = int(indirizzo.rsplit("=", 1)[1])
            uscita = self.file[(pagina - 1) * 100:pagina * 100]
        elif metodo == "PATCH":
            self.pr["body"] = dati["body"]
            uscita = {}
        elif metodo == "DELETE":
            nome = indirizzo.rsplit("/", 1)[1]
            self.pr["labels"] = [e for e in self.pr["labels"] if e["name"] != nome]
            uscita = []
        elif metodo == "POST":
            self.pr["labels"] += [{"name": n} for n in dati["labels"]]
            uscita = []
        else:
            uscita = {**self.pr, "changed_files": self.quanti}
        return subprocess.CompletedProcess(comando, 0, json.dumps(uscita), "")


def lancia(argomenti, gh):
    uscita, errori = io.StringIO(), io.StringIO()
    with redirect_stdout(uscita), redirect_stderr(errori):
        codice = s.main(argomenti, esegui=gh)
    return codice, uscita.getvalue() + errori.getvalue()


class Comandi(unittest.TestCase):
    def test_applica_poi_controlla(self):
        gh = Gh([{"filename": "tools/hooks/x.py"}], etichette=["semaforo-verde", "altra"])
        codice, detto = lancia(["applica", "7", "--esito", "mirate=si", "--esito", "giro=no"], gh)
        self.assertEqual(codice, 0, detto)
        self.assertEqual([e["name"] for e in gh.pr["labels"]], ["altra", "semaforo-rosso"])
        self.assertIn("- ✅ prove mirate", gh.pr["body"])
        self.assertEqual(lancia(["controlla", "7"], gh)[0], 0)
        gh.pr["body"] = gh.pr["body"].replace("🔴 rosso", "🟢 verde")
        codice, detto = lancia(["controlla", "7"], gh)
        self.assertEqual(codice, 1)
        self.assertIn("rosso", detto)

    def test_applica_due_volte_non_rimette_l_etichetta(self):
        gh = Gh([{"filename": TESTI}])
        lancia(["applica", "7"], gh)
        prima = len(gh.chiamate)
        lancia(["applica", "7"], gh)
        self.assertFalse([c for c in gh.chiamate[prima:] if "POST" in c or "DELETE" in c])

    def test_un_file_rinominato_conta_con_tutti_e_due_i_nomi(self):
        gh = Gh([{"filename": TESTI, "previous_filename": "tools/hooks/x.py"}])
        lancia(["applica", "7"], gh)
        self.assertIn("🔴 rosso", gh.pr["body"])

    def test_tante_pagine_di_file(self):
        gh = Gh([{"filename": TESTI}] * 100 + [{"filename": "tools/hooks/x.py"}])
        lancia(["applica", "7"], gh)
        self.assertIn("🔴 rosso", gh.pr["body"])

    def test_elenco_incompleto_o_gh_rotto_ferma(self):
        for gh in (Gh([{"filename": TESTI}], quanti=5), Gh([], rotto="pulls/7")):
            codice, detto = lancia(["controlla", "7"], gh)
            self.assertEqual(codice, 1)
            self.assertIn("non riuscito", detto)

    def test_altro_deposito(self):
        gh = Gh([{"filename": TESTI}])
        lancia(["applica", "7", "--repo", "a/b"], gh)
        self.assertTrue(all(c[2].startswith("repos/a/b/") for c in gh.chiamate))

    def test_gh_assente(self):
        def manca(*_a, **_k):
            raise OSError("gh non c'è")
        self.assertEqual(lancia(["controlla", "7"], manca)[0], 1)

    def test_calcola_dai_file_di_git(self):
        fatto = subprocess.CompletedProcess([], 0, "tools/hooks/x.py\0README.md\0", "")
        with mock.patch.object(s.workspace, "lancia_git", return_value=fatto) as git:
            codice, detto = lancia(["calcola", "--base", "origin/main"], mock.Mock())
        self.assertIn("--no-renames", git.call_args.args)
        self.assertIn("origin/main...HEAD", git.call_args.args)
        self.assertEqual(codice, 0)
        self.assertTrue(detto.startswith("Semaforo: 🔴 rosso"))

    def test_calcola_con_git_rotto(self):
        fatto = subprocess.CompletedProcess([], 128, "", "base sconosciuta")
        with mock.patch.object(s.workspace, "lancia_git", return_value=fatto):
            codice, detto = lancia(["calcola"], mock.Mock())
        self.assertEqual(codice, 1)
        self.assertNotIn("Semaforo:", detto)

    def test_esito_sbagliato_e_opzioni_sbagliate(self):
        for argomenti in (["applica", "7", "--esito", "boh=si"], ["applica", "7", "--esito", "mirate=forse"],
                          ["applica", "x"], ["controlla"]):
            with self.subTest(argomenti=argomenti):
                with self.assertRaises(SystemExit):
                    lancia(argomenti, mock.Mock())

    def test_parte_da_riga_di_comando(self):
        with mock.patch.object(sys, "argv", ["semaforo_richiesta", "--help"]), warnings.catch_warnings(), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as fine:
            warnings.simplefilter("ignore", RuntimeWarning)  # il modulo è già caricato dalle altre prove
            runpy.run_module("tools.semaforo_richiesta", run_name="__main__")
        self.assertEqual(fine.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
