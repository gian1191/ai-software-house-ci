"""Rete anti-regressione: ogni punto che cancella un ramo remoto passa da rami_protetti.comando_cancella.

K57: non basta che la parola della guardia compaia nel file. Il comando si costruisce con `comando_cancella`,
che rifiuta main e sviluppo comunque siano scritti e usa il nome intero «refs/heads/…».
"""
# prova-di-regola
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
        for ramo in ("main", "sviluppo"):
            self.assertIn(ramo, PROTETTI)


if __name__ == "__main__":
    unittest.main()
