"""Rete anti-regressione: ogni punto che cancella un ramo remoto passa da rami_protetti.comando_cancella.

K57: non basta che la parola della guardia compaia nel file. Il comando si costruisce con `comando_cancella`,
che rifiuta main e sviluppo comunque siano scritti e usa il nome intero «refs/heads/…».
"""
# prova-di-regola
import ast
import re
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
# una cancellazione scritta a mano: "--delete" o un refspec che comincia coi due punti (":ramo")
CANCELLA_A_MANO = re.compile(r'"--delete"|(?<!\w)f?["\']:(?:refs/|\{)')
GUARDIA = re.compile(r"\bprotetto\(")
# archivia cancella solo refs/heads/<ARCHIVIO><sessione>: il prefisso fisso lo rende sicuro (vedi test sotto).
ESCLUSI = {"tools/rami_protetti.py", "tools/ramo_base.py", "tools/pulizia_sessioni_archivia.py"}
# land_automatico cancella col nome intero letto un attimo prima (stesso riferimento), dopo la guardia vera (K31, K57)
NOME_INTERO = {"tools/land_automatico.py": re.compile(r'"--delete", f"refs/heads/\{ramo\}"')}


# K61: l'elenco dei rami che non si cancellano sta solo in tools/ramo_base.py; il gancio ne tiene una copia di scorta,
# controllata qui nome per nome. Questi altri elenchi con main e sviluppo non proteggono niente: hanno un altro scopo.
GANCIO = "tools/hooks/main_protetto.py"
ALTRI_ELENCHI = {
    # da dove si legge l'elenco dei file pubblici (main o sviluppo), non quali rami si possono cancellare
    ("tools/controlli_pubblici.py", frozenset({"sviluppo", "main"})),
    # i rami della promozione, che contengono tutto: non contano come lavori che si sovrappongono
    ("tools/sovrapposizioni.py", frozenset({"main", "sviluppo"})),
    # G51: i due rami che il campanello della casa guarda, non quali rami si possono cancellare
    ("tools/allarme_rami_casa.py", frozenset({"main", "sviluppo"})),
}


def elenchi_di_rami(testo: str) -> list[frozenset[str]]:
    """Ogni elenco scritto (tupla, lista, insieme) di soli nomi, senza opzioni «-x», che ha main e sviluppo insieme."""
    trovati = []
    for nodo in ast.walk(ast.parse(testo)):
        if not isinstance(nodo, (ast.Tuple, ast.List, ast.Set)) or not nodo.elts:
            continue
        if all(isinstance(e, ast.Constant) and isinstance(e.value, str) and not e.value.startswith("-") for e in nodo.elts):
            nomi = frozenset(e.value for e in nodo.elts)
            if {"main", "sviluppo"} <= nomi:
                trovati.append(nomi)
    return trovati


def scorta_del_gancio(testo: str) -> dict[str, tuple]:
    """I valori delle due copie di scorta del gancio, letti dal testo (senza caricarlo)."""
    valori = {}
    for nodo in ast.parse(testo).body:
        if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
            if nodo.targets[0].id.startswith("_SCORTA_"):
                valori[nodo.targets[0].id] = ast.literal_eval(nodo.value)
    return valori


def file_di_codice() -> list[Path]:
    return sorted([*RADICE.glob("tools/*.py"), *RADICE.glob("*.py")])


def problema(nome: str, testo: str) -> str | None:
    """Perché il file non va bene, o None. Una cancellazione a mano è ammessa solo col nome intero e la guardia."""
    if nome in ESCLUSI or not CANCELLA_A_MANO.search(testo):
        return None
    intero = NOME_INTERO.get(nome)
    a_mano = len(CANCELLA_A_MANO.findall(testo))
    if intero and GUARDIA.search(testo) and a_mano == len(intero.findall(testo)):
        return None
    return "cancella un ramo remoto scrivendo il comando a mano: usare rami_protetti.comando_cancella"


class TestReteRamiProtetti(unittest.TestCase):
    def test_ogni_cancellazione_remota_passa_da_comando_cancella(self):
        senza = []
        for percorso in file_di_codice():
            nome = percorso.relative_to(RADICE).as_posix()
            if problema(nome, percorso.read_text(encoding="utf-8", errors="replace")):
                senza.append(nome)
        self.assertEqual(senza, [], f"cancellano rami remoti senza comando_cancella (mai sviluppo/main): {senza}")

    def test_la_rete_prende_le_cancellazioni_a_mano(self):
        """Basta la guardia nel file? No: serve proprio comando_cancella."""
        for testo in ('if not protetto(r):\n    run(["git", "push", "origin", "--delete", r])',
                      'from tools import rami_protetti\nrun(["git", "push", "origin", f":{r}"])',
                      'run(["git", "push", "origin", ":refs/heads/" + r])'):
            self.assertIsNotNone(problema("tools/finto.py", testo), testo)
        self.assertIsNone(problema("tools/finto.py", 'run(rami_protetti.comando_cancella(r))'))
        self.assertIsNone(problema("tools/finto.py", 'run(["git", "push", "origin", f"HEAD:refs/heads/{r}"])'))

    def test_i_programmi_che_cancellano_usano_comando_cancella(self):
        for nome in ("pr_chiudi", "pulizia_automatica", "pulizia_sessioni_inutili", "sessioni_superate_giro",
                     "unione_pr", "pulizia_rami_remoti"):
            testo = (RADICE / "tools" / f"{nome}.py").read_text(encoding="utf-8")
            self.assertIn("comando_cancella(", testo, nome)

    def test_archivia_cancella_solo_sotto_il_suo_prefisso(self):
        from tools import pulizia_sessioni_archivia
        self.assertTrue(pulizia_sessioni_archivia.ARCHIVIO.startswith("archivio/"))

    def test_sviluppo_e_main_sono_protetti(self):
        from tools.ramo_base import PROTETTI
        for ramo in ("main", "sviluppo", "cartella-condivisa", "HEAD"):
            self.assertIn(ramo, PROTETTI)

    def test_scorta_del_gancio_uguale_all_elenco_unico(self):
        """K61: se uno dei due elenchi cambia e la copia del gancio no, questa prova diventa rossa."""
        from tools import rami_protetti, ramo_base
        scorta = scorta_del_gancio((RADICE / GANCIO).read_text(encoding="utf-8"))
        self.assertEqual(scorta.get("_SCORTA_NON_CANCELLABILI"), tuple(ramo_base.PROTETTI))
        self.assertEqual(scorta.get("_SCORTA_PREFISSI"), tuple(rami_protetti._PREFISSI))

    def test_nessun_altro_elenco_dei_rami(self):
        """K61: un elenco solo. Un secondo elenco con main e sviluppo sotto tools/ fa diventare rossa la prova."""
        doppi = []
        for percorso in sorted((RADICE / "tools").rglob("*.py")):
            nome = percorso.relative_to(RADICE).as_posix()
            for nomi in elenchi_di_rami(percorso.read_text(encoding="utf-8", errors="replace")):
                if nome == "tools/ramo_base.py" or (nome, nomi) in ALTRI_ELENCHI:
                    continue
                if nome == GANCIO and nomi == frozenset(scorta_del_gancio(percorso.read_text(encoding="utf-8"))
                                                        .get("_SCORTA_NON_CANCELLABILI", ())):
                    continue
                doppi.append(f"{nome}: {sorted(nomi)}")
        self.assertEqual(doppi, [], "un elenco dei rami protetti scritto a parte: usare tools/ramo_base.PROTETTI")

    def test_la_rete_prende_un_secondo_elenco(self):
        self.assertEqual(elenchi_di_rami('VIETATI = ("main", "sviluppo")'), [frozenset({"main", "sviluppo"})])
        self.assertEqual(elenchi_di_rami('if r in {"sviluppo", "main", "x"}: pass'), [frozenset({"main", "sviluppo", "x"})])
        self.assertEqual(elenchi_di_rami('run(["git", "fetch", "-q", "origin", "main", "sviluppo"])'), [])
        self.assertEqual(elenchi_di_rami('X = ("main", "altro")'), [])


if __name__ == "__main__":
    unittest.main()
