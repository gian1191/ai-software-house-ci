"""G38: in `tools/*.py` git si chiama con `workspace.lancia_git` (o `workspace.git`), mai «nudo».

La prova legge i file con `ast` e cerca le chiamate scritte a mano: una lista che comincia con "git"
(`["git", "status"]`) o un testo dato a una funzione che lancia programmi (`run("git status")`).
Diventa rossa quando ne compare una nuova, anche in un file che è già nell'elenco qui sotto: per ogni file
l'elenco dice quante chiamate ci sono oggi, e quel numero può solo scendere.
"""
# prova-di-regola
from __future__ import annotations

import ast
import collections
import shutil
import tempfile
import unittest
from pathlib import Path

QUI = Path(__file__).resolve().parents[1]
LANCIANO = {"run", "Popen", "call", "check_call", "check_output", "system", "popen", "getoutput", "esegui"}
RIMEDIO = "usa workspace.lancia_git (tools/workspace.py): niente ganci, niente chiavi della casa"

# Quante chiamate scritte a mano ci sono oggi in ogni file.
# Lavorano sulla cartella della casa, o su una copia che la casa ha appena scaricato da sé.
SULLA_CASA = {
    "allinea_pr.py": 1, "archivio_destino_lavoro.py": 2, "archivio_ordini_giro.py": 1, "cartella_neutra.py": 2,
    "chiedi_cervello.py": 1, "claude_al_lavoro.py": 1, "controlli_pubblici.py": 1, "doc_giro_settimanale.py": 1,
    "git_cruscotto_gh.py": 1, "main_rosso.py": 1, "mutazioni_pubbliche.py": 2, "ordine_dipendenze.py": 1,
    "pr_bozze_ferme.py": 1, "pr_bozze_superate.py": 1, "pr_solo_vuoti.py": 1, "pr_superate.py": 2,
    "promozione_allinea.py": 1, "promozione_elenco.py": 1, "promozione_giro.py": 4, "pubblico_giro.py": 19,
    "pubblico_scanner.py": 1, "pulizia_cestino.py": 1, "pulizia_fila.py": 2, "pulizia_rami_inutili.py": 1,
    "pulizia_rami_locali.py": 1, "pulizia_rami_remoti.py": 1, "pulizia_runs.py": 3, "pulizia_sessioni_inutili.py": 1,
    "rami_locali.py": 1, "rami_protetti.py": 1, "ramo_base.py": 2, "ramo_cervello.py": 2, "ramo_in_main.py": 1,
    "ramo_superato.py": 1, "recinto.py": 1, "revisioni_web.py": 1, "revisore.py": 2, "revisore_cli.py": 1,
    "revisore_controlli.py": 2, "sblocca_attese.py": 2, "sentinella_sviluppo.py": 1, "sessioni_superate.py": 7,
    "sessioni_superate_giro.py": 2, "unioni_stato.py": 1, "verde_ufficiale.py": 2,
}
# K96b: di questi si è guardato uno per uno dove lavorano: solo sul deposito della casa. Quante chiamate, e perché restano.
RESTANO_CON_IL_PERCHE = {
    "fix_con_prova.py": (1, "i messaggi dei salvataggi della casa, dalla pubblicazione della casa; per un progetto li legge land_checks"),
    "land_automatico.py": (2, "le cartelle di lavoro della casa, in work/: riallinea e pubblica solo quelle"),
    "land_messaggi_git.py": (1, "i messaggi dei salvataggi della casa; oggi lo usano solo le prove"),
    "land_senza_rifare.py": (1, "la pubblicazione della casa: i nomi dei file cambiati fra due salvataggi"),
    "land_titoli_commit.py": (1, "i titoli dei salvataggi della casa; oggi lo usano solo le prove"),
    "non_rompere.py": (1, "la pubblicazione della casa; controlli_diff lo lancia solo se il progetto è la casa"),
    "promozione_verifica.py": (5, "la promozione: i rami sviluppo e main della casa"),
    "promuovi.py": (1, "la promozione: i rami sviluppo e main della casa"),
    "prove_di_regola.py": (1, "le prove di regola della casa: le legge dalla base e dal lavoro della casa"),
    "pulizia_automatica.py": (13, "i rami e le cartelle di lavoro del deposito della casa"),
    "revisione_land_firmata.py": (1, "la firma guardata prima di pubblicare un lavoro della casa"),
    "unione_pr.py": (5, "le richieste della casa: scrive i comandi per unirle nel deposito della casa"),
    "verde_per_unire.py": (2, "l'unione di prova nel deposito della casa; il nome di un contenuto, senza guardare nessun deposito"),
}
# Questi possono trovarsi davanti la cartella di un progetto: vanno passati a workspace.lancia_git con un ordine a parte.
CON_UN_ORDINE_A_PARTE = {
    "archivio_lavoro.py": (1, "copia la cartella di lavoro di una sessione prima di archiviarla"),
    "consegne_sessione.py": (1, "legge il nome del ramo nella cartella di lavoro di una sessione"),
    "controlli_qui.py": (4, "lancia le prove di un progetto qualsiasi, nella sua cartella; si lancia a mano"),
    "doc_obbligatoria.py": (1, "i nomi dei file cambiati, anche nella cartella di lavoro di una sessione"),
    "file_nuovo_sessione.py": (1, "guarda se un file c'era già, nella cartella di lavoro di una sessione"),
    "project_config.py": (1, "guarda un progetto prima di importarlo: ha difese sue, scritte nello script dell'importazione"),
    "pulizia_sessioni_archivia.py": (1, "guarda e toglie la cartella di lavoro di una sessione finita"),
    "ricrea_cartella_lavoro.py": (2, "rifà la cartella di lavoro di una sessione; da workspace passa già con le difese, dall'orchestratore no"),
    "sintassi_rotta.py": (2, "rimette un file com'era, nella cartella di lavoro di una sessione"),
    "tetto_runs.py": (6, "guarda e toglie le cartelle di lavoro delle sessioni finite"),
    "visual_office.py": (1, "le differenze da mostrare nell'ufficio, dalla cartella di lavoro di una sessione"),
}
# La funzione sicura stessa: è l'unico punto che scrive "git" per tutti.
LA_FUNZIONE = {"workspace.py": 1}
MOTIVATE = {**RESTANO_CON_IL_PERCHE, **CON_UN_ORDINE_A_PARTE}
ECCEZIONI = {**SULLA_CASA, **{nome: quante for nome, (quante, _) in MOTIVATE.items()}, **LA_FUNZIONE}
# Hanno smesso di chiamare git da soli: non possono tornare nell'elenco.
GIA_PASSATI = ("sonar_copertura.py", "copertura_righe_nuove.py", "unione_giudizio.py", "test_mirati.py",  # G38
               "qa_tools.py", "sovrapposizioni.py", "file_vietati.py", "land_checks.py")  # K96b


def _e_git(nodo: ast.AST) -> bool:
    return isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and nodo.value.rsplit("/", 1)[-1] == "git"


def _testo_iniziale(nodo: ast.AST) -> str:
    """Il testo scritto nell'argomento, anche con f"…": di quello basta l'inizio."""
    if isinstance(nodo, ast.JoinedStr) and nodo.values:
        nodo = nodo.values[0]
    return nodo.value if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) else ""


def _nome(funzione: ast.AST) -> str:
    return getattr(funzione, "id", "") or getattr(funzione, "attr", "")


def chiamate_nude(testo: str) -> list[int]:
    """Le righe con una chiamata a git scritta a mano. I confronti (`cmd[:2] == ["git", "archive"]`) non contano."""
    albero = ast.parse(testo)
    # Solo i due lati del confronto: `esegui(["git", …]).returncode == 0` resta una chiamata.
    confronti = {id(lato) for nodo in ast.walk(albero) if isinstance(nodo, ast.Compare)
                 for lato in (nodo.left, *nodo.comparators)}
    righe = []
    for nodo in ast.walk(albero):
        lista = isinstance(nodo, (ast.List, ast.Tuple)) and nodo.elts and _e_git(nodo.elts[0])
        a_parole = (isinstance(nodo, ast.Call) and nodo.args and _nome(nodo.func) in LANCIANO
                    and _testo_iniziale(nodo.args[0]).lstrip().startswith("git "))
        if (lista or a_parole) and id(nodo) not in confronti:
            righe.append(nodo.lineno)
    return sorted(righe)


def conta(radice: Path) -> dict[str, list[int]]:
    trovate = {file.name: chiamate_nude(file.read_text(encoding="utf-8")) for file in sorted((radice / "tools").glob("*.py"))}
    return {nome: righe for nome, righe in trovate.items() if righe}


def di_troppo(radice: Path) -> list[str]:
    """I file con più chiamate scritte a mano di quelle dell'elenco, con le righe dove stanno."""
    return [f"tools/{nome}: righe {righe}, ammesse {ECCEZIONI.get(nome, 0)}"
            for nome, righe in conta(radice).items() if len(righe) > ECCEZIONI.get(nome, 0)]


class GitSoloConLeDifese(unittest.TestCase):
    def test_nessuna_chiamata_nuova(self):
        self.assertEqual(di_troppo(QUI), [], RIMEDIO)

    def test_chi_e_gia_passato_non_ne_ha_nessuna(self):
        contate = conta(QUI)
        for nome in GIA_PASSATI:
            with self.subTest(nome):
                self.assertNotIn(nome, contate)
                self.assertNotIn(nome, ECCEZIONI)

    def test_l_elenco_non_ha_voci_vecchie_ne_doppie(self):
        self.assertEqual(sorted(set(ECCEZIONI) - set(conta(QUI))), [], "voci senza più chiamate: toglile dall'elenco")
        nomi = collections.Counter([*SULLA_CASA, *RESTANO_CON_IL_PERCHE, *CON_UN_ORDINE_A_PARTE, *LA_FUNZIONE])
        self.assertEqual([nome for nome, volte in nomi.items() if volte > 1], [])

    def test_chi_resta_fuori_ha_scritto_il_perche(self):
        for nome, (_, perche) in MOTIVATE.items():
            with self.subTest(nome):
                self.assertGreater(len(perche.split()), 5)

    def test_una_chiamata_nuda_nuova_diventa_rossa(self):
        with tempfile.TemporaryDirectory() as cartella:
            copia = Path(cartella)
            shutil.copytree(QUI / "tools", copia / "tools", ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(di_troppo(copia), [])
            nuda = '\nimport subprocess\nsubprocess.run(["git", "status"], cwd="lavoro")\n'
            (copia / "tools" / "furbo.py").write_text(nuda, encoding="utf-8")
            for vecchio in ("test_mirati.py", "sintassi_rotta.py"):  # uno pulito e uno che è già nell'elenco
                with (copia / "tools" / vecchio).open("a", encoding="utf-8") as file:
                    file.write(nuda)
            self.assertEqual([voce.split(":")[0] for voce in di_troppo(copia)],
                             ["tools/furbo.py", "tools/sintassi_rotta.py", "tools/test_mirati.py"])

    def test_forme_riconosciute(self):
        casi = {
            'subprocess.run(["git", "status"], cwd=x)': [1],
            'esegui(["git", "-C", str(x), *argomenti])': [1],
            'subprocess.run(("git", "status"))': [1],
            'subprocess.run(["/usr/bin/git", "status"])': [1],
            'comando = ["git"]\ncomando.append("status")': [1],
            'os.system("git status")': [1],
            'subprocess.run(f"git diff {base}", shell=True)': [1],
            'workspace.lancia_git(x, "status")': [],
            'workspace.git(x, "status")': [],
            'subprocess.run(["git", "status"]).returncode == 0': [1],
            'cmd[:2] == ["git", "archive"]': [],
            'print("git status")': [],
            'subprocess.run(["gh", "pr", "list"])': [],
            'subprocess.run(comando)': [],
        }
        for codice, attese in casi.items():
            with self.subTest(codice=codice):
                self.assertEqual(chiamate_nude(codice), attese)


if __name__ == "__main__":
    unittest.main()
