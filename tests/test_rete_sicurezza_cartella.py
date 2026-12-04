"""Test di rete di sicurezza per la cartella degli ordini.

Verifica che nessuno scriva 'cotti-ordini' a mano nei programmi,
invece di usare la funzione cartella_ordini().
"""
# prova-di-regola
import subprocess
import unittest
from pathlib import Path


class TestReteSicurezzaCartella(unittest.TestCase):
    """Controlla che 'cotti-ordini' compaia solo nei file consentiti."""

    ECCEZIONI = {
        "tools/allinea_pr.py",
        "tools/fila_casa.py",
        "tools/fila_guardie.py",
        "tools/hooks/nomi_ordine.py",
        "tools/hooks/ordine_valido.py",
        "tools/hooks/testi_italiano.py",
        "tools/hooks/unioni_ferme.py",
        "tools/sessioni_scartate.py",
        "tools/unioni_forza.py",
        "tools/unioni_stato.py",
    }

    # Il modulo che fornisce cartella_ordini() è sempre consentito
    CONSENTITI = ECCEZIONI | {"tools/percorsi_ordini.py"}

    def test_nessun_uso_diretto_di_cotti_ordini(self):
        """grep in tools/ non deve trovare file fuori dalla lista CONSENTITI."""
        repo_root = Path(__file__).resolve().parent.parent
        risultato = subprocess.run(
            ["grep", "-rIl", "cotti-ordini", "tools", "--include=*.py"],
            cwd=repo_root,
            capture_output=True,
            text=True,
        )
        # grep restituisce codice 1 se non trova nulla, 0 se trova, >1 per errore
        if risultato.returncode > 1:
            self.fail(f"grep fallito: {risultato.stderr}")

        trovati = set()
        if risultato.stdout.strip():
            for riga in risultato.stdout.strip().splitlines():
                # grep -l stampa percorsi relativi alla cwd (repo_root)
                percorso = riga.strip()
                if percorso:
                    trovati.add(percorso)

        non_conformi = trovati - self.CONSENTITI
        if non_conformi:
            self.fail(
                "Usa cartella_ordini() invece di scrivere cotti-ordini\n"
                f"File non consentiti: {sorted(non_conformi)}"
            )


if __name__ == "__main__":
    unittest.main()
