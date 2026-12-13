# prova-di-regola
"""Regola bloccante: in tools/ nessuno legge la CI privata di GitHub senza passare da tools/verde_ufficiale."""
import re
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
LETTURA = re.compile(r"""["']run["'],\s*["']list["']|["']pr["'],\s*["']checks["']|gh run list|gh pr checks|statusCheckRollup""")
# file -> perché può nominare la CI privata. Una voce nuova va motivata qui.
ECCEZIONI = {
    "verde_ufficiale.py": "è la fonte unica",
    "ci_verde.py": "lettura privata usata da verde_ufficiale con l'interruttore spento e dalla promozione privata",
    "promozione_passi.py": "mostra solo l'avanzamento dei job della promozione privata",
    "sonar_copertura.py": "rilancia la CI privata per far partire l'analisi, non decide il verde",
    "pulizia_superate.py": "chiede il campo e lo passa a pr_bozze_ferme, che decide con verde_ufficiale",
    "git_cruscotto_gh.py": "solo visualizzazione nel cruscotto",
    "push_unico.py": "legge i giri della copia pubblica (non la CI privata) solo per non annullarli con un nuovo invio",
    "pubblico_giro.py": "è il portiere della copia pubblica: legge i giri della copia (non la CI privata), K74",
    "mutazioni_pubbliche.py": "legge solo i giri «Misura delle prove» della copia pubblica (non la CI privata), B79",
}


def colpevoli(file: dict[str, str]) -> list[str]:
    return sorted(nome for nome, testo in file.items() if LETTURA.search(testo) and nome not in ECCEZIONI)


def sorgenti() -> dict[str, str]:
    return {p.relative_to(TOOLS).as_posix(): p.read_text(encoding="utf-8") for p in TOOLS.rglob("*.py")}


class RegolaVerdeTest(unittest.TestCase):
    def test_nessuno_legge_la_ci_privata_da_solo(self):
        self.assertEqual(colpevoli(sorgenti()), [], "usa tools/verde_ufficiale (o scrivi l'eccezione col motivo)")

    def test_il_blocco_scatta(self):
        finti = {"nuovo.py": 'esegui(["gh", "run", "list"])', "altro.py": "x['statusCheckRollup']",
                 "terzo.py": 'esegui(["gh", "pr", "checks"])', "buono.py": "verde_ufficiale.verde('main')"}
        self.assertEqual(colpevoli(finti), ["altro.py", "nuovo.py", "terzo.py"])

    def test_nessuna_eccezione_inutile(self):
        veri = sorgenti()
        self.assertEqual([n for n in ECCEZIONI if n != "verde_ufficiale.py" and not LETTURA.search(veri.get(n, ""))], [])


if __name__ == "__main__":
    unittest.main()
