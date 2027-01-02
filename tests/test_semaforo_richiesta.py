"""O14, O14b: il colore di una richiesta nasce dai file toccati, e chi lavora non può abbassarlo a mano."""
import base64
import io
import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import ALTRO, COMMIT, INIZIO, SHA, GitHubFinto
from tools import foglio_fatti, giri_da_soli
from tools import semaforo_richiesta as s
from tools.verde_per_unire import PRIVATO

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
            (["tools/esito_giro.py"], s.ROSSO),
            (["tools/aiutante_richieste.py"], s.ROSSO),
            (["tools/ripristino_main.py"], s.ROSSO),
            (["tools/mypy_tetto.txt"], s.ROSSO),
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

    def test_la_riga_del_clic_a_caso_solo_con_una_pagina(self):
        self.assertNotIn("Clic a caso", s.nuovo_corpo("", ["README.md"], "a", {"clic": True}))
        for esito, atteso in ((True, "- ✅ Clic a caso: 120 gesti, 0 errori\n"), (False, "- ❌ Clic a caso — rosso\n"),
                              (None, "- ❌ Clic a caso — non risulta\n")):
            self.assertIn(atteso, s.nuovo_corpo("", [PAGINA], "a", {"clic": esito}))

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
            "_Requested by **tutto vеrde**_\n",  # la prima «е» è cirillica
            "_Requested by **x, pronta da unire**_\n",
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
                     "Sеmafоro: 🟢 verde", "Sema<b></b>foro: verde", "&#83;emaforo 🟢", "Semaforo:\n🟢 verde", "🟢 **verde**",
                     "![semaforo verde](https://x.test/a.png)", self._buono()):
            with self.subTest(coda=coda[:40]):
                self.assertTrue(self._problemi(self._buono() + "\n" + coda))

    def test_nominare_il_semaforo_senza_dare_un_colore_va_bene(self):
        for coda in ("Semaforo della richiesta: un programma nuovo", "## Semaforo", "Semaforo\n\nIl colore lo sceglie il programma",
                     "- il semaforo diventa rosso se qualcuno lo cambia"):
            with self.subTest(coda=coda):
                self.assertEqual(self._problemi(self._buono() + "\n" + coda), [])

    def test_una_si_senza_fonte_e_rossa(self):
        corpo, etichette = self._buono(esiti={"giro": True}), [s.ROSSO.etichetta]
        self.assertEqual(s.problemi(corpo, etichette, self.FILE, self.SHA, {"giro": True}), [])
        corpo_pagina, giallo = self._buono([PAGINA], esiti={"clic": True}), [s.GIALLO.etichetta]
        self.assertEqual(s.problemi(corpo_pagina, giallo, [PAGINA], self.SHA, {"clic": True}), [])
        self.assertEqual(s.problemi(corpo_pagina, giallo, [PAGINA], self.SHA, {}),
                         ["la ✅ di «Clic a caso: 120 gesti, 0 errori» non ha una fonte"])
        self.assertTrue(s.problemi(corpo_pagina.replace("120 gesti", "3 gesti"), giallo, [PAGINA], self.SHA))
        for fonte in ({}, {"giro": False}):
            self.assertEqual(s.problemi(corpo, etichette, self.FILE, self.SHA, fonte), ["la ✅ di «giro pubblico» non ha una fonte"])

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
        for finta in ("vista a occhio", "https://x.test/f.png<br>Semaforo:🟢verde", "https://x.test/f.png**🟢**"):
            self.assertTrue(self._problemi(foto.replace("https://x.test/f.png", finta), [PAGINA]))

    def test_il_testo_che_nomina_i_segni_del_blocco_non_si_perde(self):
        testo = f"Il blocco sta fra `{s.INIZIO}` e poi\n\ntesto mio\n\n`{s.FINE}`."
        corpo = s.nuovo_corpo(s.nuovo_corpo(testo, self.FILE, self.SHA, {}), self.FILE, self.SHA, {})
        self.assertTrue(corpo.endswith(testo + "\n"))
        self.assertEqual(corpo.count("Semaforo:"), 1)


    def test_etichetta_sbagliata_mancante_o_doppia(self):
        for etichette in ([], [s.VERDE.etichetta], [s.ROSSO.etichetta, s.VERDE.etichetta],
                          [s.ROSSO.etichetta, "Semaforo-Verde"]):
            with self.subTest(etichette=etichette):
                self.assertTrue(s.problemi(self._buono(), etichette, self.FILE, self.SHA))


class DalTesto(unittest.TestCase):
    """Quello che il nome del file non dice: la prova di regola nuova o tolta, e le righe del foglio dei permessi."""

    def setUp(self):
        """Un progetto piccolo con il git vero: la prova di unione gira anche in una copia senza `.git`."""
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        radice = Path(temporanea.name)
        for nome in ("tools/hooks/main_protetto.py", "tools/workspace.py", "tools/x.py", ".claude/settings.json", ".github/workflows/ci.yml"):
            (radice / nome).parent.mkdir(parents=True, exist_ok=True)
            (radice / nome).touch()
        for comando in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", "-C", str(radice), *comando], check=True, capture_output=True)
        finta = mock.patch.object(s, "RADICE", radice)
        finta.start()
        self.addCleanup(finta.stop)
        s._file_protetti.cache_clear()
        self.addCleanup(s._file_protetti.cache_clear)

    def test_foglio_dei_permessi(self):
        casi = [
            ("@@ -1 +1,3 @@\n vecchia\n+# nota\n+\n+tools/x.py", s.GIALLO),
            ("@@ -1 +1,2 @@\n vecchia\n+tools/workspace.py", s.ROSSO),
            ("@@ -1 +1,2 @@\n vecchia\n+tools/*", s.ROSSO),
            ("@@ -1,2 +1 @@\n vecchia\n-# nota", s.ROSSO),
            ("@@ -1 +1 @@\n-tools/a.py\n+tools/b.py", s.ROSSO),
            ("", s.ROSSO),
        ]
        for pezza, atteso in casi:
            with self.subTest(pezza=pezza):
                file = s.Toccati([s.PERMESSI], s._noti({s.PERMESSI: pezza}))
                self.assertEqual(s.colore(file)[0], atteso)

    def test_una_riga_che_apre_un_file_protetto_senza_nominarlo_per_intero(self):
        for voce in ("tools/", "tools", "ci.yml", "CI.yml", "workflows", "settings.json", "hooks", "hooks/main_protetto.py",
                     "# nota\rtools/hooks/main_protetto.py"):
            with self.subTest(voce=voce):
                self.assertFalse(s._permessi_normali(f"@@ -1 +1,2 @@\n vecchia\n+{voce}"))

    def test_se_git_non_risponde_non_si_dice_un_colore(self):
        rotto = subprocess.CompletedProcess([], 128, "", "rotto")
        with mock.patch.object(s.workspace, "lancia_git", return_value=rotto), self.assertRaises(s.Fermo):
            s._permessi_normali("@@ -1 +1,2 @@\n vecchia\n+tools/x.py")

    def test_prova_di_regola_nuova_o_tolta(self):
        for segno in "+-":
            noti = s._noti({"tests/test_mai_vista.py": f"@@ -0,0 +1 @@\n{segno}{s.prove_di_regola.MARCA}"})
            self.assertEqual(s.colore(s.Toccati(["tests/test_mai_vista.py"], noti))[0], s.ROSSO)
        self.assertEqual(s._noti({"tests/test_mai_vista.py": "@@ -0,0 +1 @@\n+x = 1", "tools/x.py": f"@@\n+{s.prove_di_regola.MARCA}"}), {})

    def test_di_un_lavoro_riservato_niente_nomi(self):
        riga = s.riga(s.Toccati(["tools/hooks/buco.py", "docs/x.md"], riservata=True))
        self.assertEqual(riga, "Semaforo: 🔴 rosso — file protetto: 1 file")


class Gh:
    """Finto `gh api`: tiene una richiesta in memoria."""

    def __init__(self, file, corpo="testo", etichette=(), quanti=None, rotto="", intero=""):
        self.intero = intero
        self.file, self.quanti, self.rotto = file, len(file) if quanti is None else quanti, rotto
        self.pr = {"body": corpo, "labels": [{"name": e} for e in etichette], "head": {"sha": "c" * 40}, "title": "Per: x"}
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
        elif "/contents/" in indirizzo:
            uscita = {"content": base64.b64encode(self.intero.encode()).decode()}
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
    def setUp(self):
        self.fonti = mock.patch.object(s, "fonti", return_value={"mirate": True, "giro": False}).start()
        self.addCleanup(mock.patch.stopall)

    def test_applica_poi_controlla(self):
        gh = Gh([{"filename": "tools/hooks/x.py"}], etichette=["semaforo-verde", "altra"])
        codice, detto = lancia(["applica", "7"], gh)
        self.assertEqual(codice, 0, detto)
        self.assertEqual([e["name"] for e in gh.pr["labels"]], ["altra", "semaforo-rosso"])
        self.assertIn("- ✅ prove mirate", gh.pr["body"])
        self.assertEqual(lancia(["controlla", "7"], gh)[0], 0)
        gh.pr["body"] = gh.pr["body"].replace("🔴 rosso", "🟢 verde")
        codice, detto = lancia(["controlla", "7"], gh)
        self.assertEqual(codice, 1)
        self.assertIn("rosso", detto)

    def test_una_si_scritta_a_mano_non_conta(self):
        gh = Gh([{"filename": TESTI}])
        lancia(["applica", "7"], gh)
        gh.pr["body"] = gh.pr["body"].replace("- ❌ Sonar — non risulta", "- ✅ Sonar")
        codice, detto = lancia(["controlla", "7"], gh)
        self.assertEqual((codice, detto.strip()), (1, "la ✅ di «Sonar» non ha una fonte"))

    def test_una_prova_che_qui_non_c_e_si_legge_da_github(self):
        nome, marca = "tests/test_mai_vista.py", s.prove_di_regola.MARCA
        casi = [
            ({"status": "modified", "patch": "@@ -9 +9 @@\n-a\n+b"}, f"x\n{marca}\n", s.ROSSO),
            ({"status": "modified", "patch": "@@ -9 +9 @@\n-a\n+b"}, "x\n", s.GIALLO),
            ({"status": "added"}, marca, s.ROSSO),
            ({"status": "added", "patch": "@@ -0,0 +1 @@\n+x"}, marca, s.GIALLO),  # la pezza è intera: non si chiede altro
            ({"status": "removed"}, "", s.ROSSO),
        ]
        for voce, intero, atteso in casi:
            with self.subTest(voce=voce, atteso=atteso):
                self.assertEqual(s.colore(s.leggi("a/b", 7, Gh([{"filename": nome, **voce}], intero=intero)).file)[0], atteso)

    def test_la_foto_resta_finche_il_salvataggio_e_lo_stesso(self):
        gh, foto = Gh([{"filename": PAGINA}]), "- ✅ foto della pagina — https://x.test/f.png"
        lancia(["applica", "7", "--foto", "https://x.test/f.png"], gh)
        lancia(["applica", "7"], gh)
        self.assertIn(foto, gh.pr["body"])
        gh.pr["head"] = {"sha": "d" * 40}
        lancia(["applica", "7"], gh)
        self.assertNotIn(foto, gh.pr["body"])

    def test_le_parole_scritte_nel_frattempo_restano(self):
        gh = Gh([{"filename": TESTI}])
        ora = s.leggi("a/b", 7, gh)
        gh.pr["body"] = "testo scritto un attimo dopo"
        s.scrivi("a/b", 7, ora, {}, "", gh)
        self.assertTrue(gh.pr["body"].endswith("testo scritto un attimo dopo\n"))

    def test_se_arriva_altro_lavoro_non_scrive(self):
        gh = Gh([{"filename": TESTI}])
        ora = s.leggi("a/b", 7, gh)
        gh.pr["head"] = {"sha": "d" * 40}
        with self.assertRaises(s.Fermo):
            s.scrivi("a/b", 7, ora, {}, "", gh)
        self.assertEqual(gh.pr["body"], "testo")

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
        self.fonti.assert_not_called()  # il giro pubblico è solo del progetto della casa

    def test_gh_assente(self):
        def manca(*_a, **_k):
            raise OSError("gh non c'è")
        self.assertEqual(lancia(["controlla", "7"], manca)[0], 1)

    def test_calcola_dai_file_di_git(self):
        nomi = subprocess.CompletedProcess([], 0, "tools/hooks/x.py\0tests/test_mai_vista.py\0", "")
        pezza = subprocess.CompletedProcess([], 0, f"--- a\n+++ b\n@@ -1 +0,0 @@\n-{s.prove_di_regola.MARCA}\n", "")
        with mock.patch.object(s.workspace, "lancia_git", side_effect=[nomi, pezza]):
            self.assertEqual(list(s.file_del_ramo("x").noti), ["tests/test_mai_vista.py"])
        with mock.patch.object(s.workspace, "lancia_git", side_effect=[nomi, pezza]) as git:
            codice, detto = lancia(["calcola", "--base", "origin/main"], mock.Mock())
        self.assertIn("--no-renames", git.call_args_list[0].args)
        self.assertIn("origin/main...HEAD", git.call_args_list[0].args)
        self.assertEqual(codice, 0)
        self.assertTrue(detto.startswith("Semaforo: 🔴 rosso"))

    def test_calcola_con_git_rotto(self):
        fatto = subprocess.CompletedProcess([], 128, "", "base sconosciuta")
        with mock.patch.object(s.workspace, "lancia_git", return_value=fatto):
            codice, detto = lancia(["calcola"], mock.Mock())
        self.assertEqual(codice, 1)
        self.assertNotIn("Semaforo:", detto)

    def test_gli_esiti_non_si_dichiarano_e_le_opzioni_sbagliate(self):
        for argomenti in (["applica", "7", "--esito", "mirate=si"], ["applica", "7", "--foto", "vista a occhio"],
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


class GitHubConColori(GitHubFinto):
    """In più: descrizione ed etichette si possono cambiare, e i commenti hanno un autore."""

    def __init__(self):
        super().__init__()
        self.scritture: list[str] = []
        self.autore = "Bot"

    def __call__(self, comando, input=None, **scelte):
        percorso = comando[2]
        if "-X" not in comando or comando[2].startswith("-") or "/comments" in percorso:
            return super().__call__(comando, input, **scelte)
        self.scritture.append(comando[comando.index("-X") + 1])
        pr = next(pr for pr in self.richieste if pr["number"] == int(percorso.split("/")[4]))
        if percorso.endswith("/labels"):
            pr["labels"] += [{"name": nome} for nome in json.loads(input)["labels"]]
        elif "/labels/" in percorso:
            pr["labels"] = [voce for voce in pr["labels"] if voce["name"] != percorso.rsplit("/", 1)[1]]
        else:
            pr["body"] = json.loads(input)["body"]
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    def risposta(self, percorso):
        if "/comments" in percorso:
            return [voce | {"user": {"type": self.autore}} for voce in super().risposta(percorso)]
        risposta = super().risposta(percorso)
        if re.fullmatch(rf"repos/{PRIVATO}/pulls/\d+", percorso):
            file = self.file.get(risposta["number"], [None])
            return risposta | {"changed_files": len(file)}
        return risposta


class DaSolo(unittest.TestCase):
    """O14b: la macchina Oracle mette il colore su ogni richiesta, e si accorge se qualcuno lo cambia."""

    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registro = Path(temporanea.name) / "giri.json"
        self.github = GitHubConColori()
        self.github.richiesta(title="Per: provare", body="testo mio")
        self.pr = self.github.richieste[0]

    def gira(self, **voci):
        giro = giri_da_soli.Giro(self.github, self.registro, INIZIO + 60, self.fail, lambda: None)
        giro.voci.update({numero.removeprefix("n"): voce for numero, voce in voci.items()})
        s.aggiorna(giro, giri_da_soli.aperte(self.github))
        return giro

    def etichette(self):
        return [voce["name"] for voce in self.pr["labels"]]

    def commenti(self):
        return [testo for testo in self.github.commenti.get(1, []) if "Controllo del colore: rosso" in testo]

    def test_senza_nessun_comando_a_mano(self):
        giro = giri_da_soli.Giro(self.github, self.registro, INIZIO + 60, self.fail, lambda: None)
        with mock.patch.object(foglio_fatti, "aggiorna"):
            giri_da_soli.un_giro(giro)
        self.assertFalse(giro.guai, giro.dette)
        self.assertTrue(self.pr["body"].startswith(f"{s.INIZIO}\nSemaforo: 🟡 giallo — "))
        self.assertTrue(self.pr["body"].endswith("testo mio\n"))
        self.assertEqual(self.etichette(), ["semaforo-giallo"])
        self.assertNotIn("✅", self.pr["body"])
        self.assertEqual(self.commenti(), [])

    def test_se_non_cambia_niente_non_riscrive(self):
        self.gira()
        prima = list(self.github.scritture)
        self.gira()
        self.assertEqual(self.github.scritture, prima)

    def test_le_regole_sono_quelle_del_ramo_base(self):
        self.github.file[1] = [{"filename": "tools/semaforo_richiesta.py", "patch": "@@ -1 +1 @@\n-ROSSI_MODELLI\n+ROSSI_MODELLI = ()"}]
        self.gira()
        self.assertEqual(self.etichette(), ["semaforo-rosso"])

    def test_le_si_vengono_dai_controlli_veri(self):
        self.github.giro()
        self.gira()
        for nome in ("prove mirate", "righe nuove coperte", "giro pubblico", "Sonar"):
            self.assertIn(f"- ✅ {nome}\n", self.pr["body"])
        self.assertIn("- ❌ prove di regola — non risulta\n", self.pr["body"])
        for parola, atteso in (("verdi", "- ✅ prove di regola\n"), ("rosse", "- ❌ prove di regola — rosso\n")):
            self.github.commenti[1] = [f"<!-- giri-da-soli {SHA} prove -->\n**Prove della macchina Oracle: {parola}.** Sono"]
            self.gira(n1={"sha": SHA, "commit": COMMIT})
            self.assertIn(atteso, self.pr["body"])
        self.github.file[1] = [{"filename": PAGINA}]  # la riga del robot compare da sola quando la richiesta tocca una pagina
        for frase, atteso in (("120 gesti, 0 errori.", "- ✅ Clic a caso: 120 gesti, 0 errori\n"), ("rosso.", "- ❌ Clic a caso — rosso\n"),
                              ("non provato.", "- ❌ Clic a caso — non risulta\n")):
            self.github.commenti[1] = [f"<!-- giri-da-soli {SHA} prove -->\n**Prove della macchina Oracle: verdi.** Sono\n\n**Clic a caso: {frase}** x"]
            self.gira(n1={"sha": SHA, "commit": COMMIT})
            self.assertIn(atteso, self.pr["body"])
        self.github.autore = "User"  # copiato da una persona: non vale
        self.gira()
        self.assertIn("- ❌ prove di regola — non risulta\n", self.pr["body"])

    def test_un_giro_rosso(self):
        self.github.giro(fine="failure")
        self.assertEqual(s.fonti(1, SHA, self.github), {"giro": False, "mirate": False, "sonar": True, "copertura": True})
        self.github.giri.clear()
        self.github.giro(sonar="[2 New issues](https://x) [0 Security Hotspots](https://x) [50.0% Coverage on New Code](https://x)")
        self.assertEqual(s.fonti(1, SHA, self.github), {"giro": False, "sonar": False, "copertura": False})

    def test_github_che_non_risponde_non_toglie_le_si(self):
        self.github.giro()
        self.gira()
        prima = self.pr["body"]
        self.github.guasti = {"/actions/runs?"}
        giro = self.gira()
        self.assertTrue(giro.guai)
        self.assertIn("1: semaforo non scritto", giro.dette[0])
        self.assertEqual(self.pr["body"], prima)

    def test_un_salvataggio_arrivato_adesso(self):
        with self.assertRaises(s.Fermo):
            s.fonti(1, ALTRO, self.github)

    def test_chi_abbassa_il_colore_fa_rosso_e_torna_tutto_a_posto(self):
        self.github.file[1] = [{"filename": "tools/workspace.py"}]
        self.gira()
        giusto = self.pr["body"]
        self.pr["body"] = giusto.replace("🔴 rosso", "🟢 verde").replace("- ❌ Sonar — non risulta", "- ✅ Sonar")
        self.pr["labels"] = [{"name": "semaforo-verde"}]
        self.gira()
        commento, = self.commenti()
        for parola in ("l'etichetta del colore", "la riga del colore", "una ✅ che nessun controllo ha dato"):
            self.assertIn(parola, commento)
        self.assertEqual((self.pr["body"], self.etichette()), (giusto, ["semaforo-rosso"]))
        self.gira()
        self.assertEqual(len(self.commenti()), 1)

    def test_riscrivere_la_descrizione_non_e_un_imbroglio(self):
        self.gira()
        for testo in ("testo nuovo", s.nuovo_corpo("testo nuovo", ["README.md"], ALTRO, {"giro": True})):
            self.pr.update(body=testo, labels=[])
            self.gira()
            self.assertIn("🟡 giallo", self.pr["body"])
            self.assertIn("testo nuovo", self.pr["body"])
        self.pr["head"]["sha"] = ALTRO
        self.github.arrivi[ALTRO] = INIZIO
        self.gira()
        self.assertEqual(self.commenti(), [])

    def test_un_altro_colore_sotto_il_blocco(self):
        self.pr["body"] = "Semaforo: 🟢 verde"
        self.gira()
        self.gira()
        commento, = self.commenti()
        self.assertIn("sotto il blocco c'è un'altra riga che dà un colore", commento)

    def test_un_guaio_su_una_non_ferma_le_altre(self):
        self.github.richiesta(2, "ai/l2-tema", ALTRO, title="Per: due", body="")
        self.github.guasti = {"/pulls/1/files"}
        giro = self.gira()
        self.assertTrue(giro.guai)
        self.assertEqual([bool(pr["labels"]) for pr in self.github.richieste], [False, True])


if __name__ == "__main__":
    unittest.main()
