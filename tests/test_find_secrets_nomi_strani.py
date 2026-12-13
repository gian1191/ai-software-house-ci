"""K80: la ricerca delle chiavi guarda anche i file con un nome strano (accento, spazio, virgolette).

Git scrive tra virgolette e con dei codici i nomi con lettere non inglesi o con virgolette
(«+++ "b/tools/perch\\303\\251.py"») e mette un tab in fondo ai nomi con uno spazio.
La prova usa un diff vero, prodotto da git in un progetto finto.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import riferimento_git
from tools.workspace import find_secrets

# Valori finti composti a pezzi: nel sorgente non c'è nessuna chiave intera.
CHIAVE_AWS = "AKIA" + "QZ7K" + "M2PL" + "W9RT" + "B4NH"
TOKEN_GITHUB = "gh" + "p_" + "Q7wLm2" * 6

NOMI = ["tools/perché.py", "tools/con spazio.py", 'tools/vir"gola.py', "tools/città e ü.py", "tools/normale.py"]


def _git(cartella: Path, *argomenti: str) -> str:
    risultato = subprocess.run(
        ["git", "-c", "core.quotePath=true", "-c", "user.name=prova", "-c", "user.email=prova@esempio.invalid",
         "-c", "commit.gpgsign=false", *argomenti],
        cwd=cartella, capture_output=True, check=True)
    return risultato.stdout.decode("utf-8", "replace")


def _diff_vero(nomi: list[str]) -> str:
    """Il diff che git scrive per un commit che aggiunge le due chiavi finte in ognuno dei file."""
    with tempfile.TemporaryDirectory() as cartella_testo:
        cartella = Path(cartella_testo)
        _git(cartella, "init", "-q")
        (cartella / "LEGGIMI.txt").write_text("progetto finto\n", encoding="utf-8")
        _git(cartella, "add", "-A")
        _git(cartella, "commit", "-q", "-m", "inizio")
        for nome in nomi:
            percorso = cartella / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(f'uno = 1\naws = "{CHIAVE_AWS}"\ngh = "{TOKEN_GITHUB}"\n', encoding="utf-8")
        _git(cartella, "add", "-A")
        _git(cartella, "commit", "-q", "-m", "chiavi")
        return _git(cartella, *riferimento_git.diff_testo("HEAD~1", "HEAD"))


class TestFindSecretsNomiStrani(unittest.TestCase):
    def test_git_scrive_davvero_i_nomi_in_modo_speciale(self):
        diff = _diff_vero(NOMI)
        self.assertIn('+++ "b/tools/perch\\303\\251.py"', diff)
        self.assertIn('+++ "b/tools/vir\\"gola.py"', diff)
        self.assertIn("+++ b/tools/con spazio.py\t", diff)

    def test_ogni_file_ha_le_sue_due_chiavi_trovate_col_nome_giusto(self):
        trovati = find_secrets(_diff_vero(NOMI))
        for nome in NOMI:
            with self.subTest(nome=nome):
                del_file = sorted((t["line"], t["kind"]) for t in trovati if t["file"] == nome)
                self.assertEqual(del_file, [(2, "chiave AWS"), (3, "token GitHub")])
        self.assertEqual(len(trovati), 2 * len(NOMI))

    def test_un_file_solo_con_l_accento_non_passa(self):
        trovati = find_secrets(_diff_vero(["tools/perché.py"]))
        self.assertEqual({t["file"] for t in trovati}, {"tools/perché.py"})
        self.assertEqual(len(trovati), 2)

    def test_parola_riservata_trovata_anche_nel_file_con_l_accento(self):
        trovati = find_secrets(_diff_vero(["tools/perché.py"]), words=["uno"])
        self.assertIn({"file": "tools/perché.py", "line": 1, "kind": "parola riservata"}, trovati)

    def test_file_tolto_non_viene_letto(self):
        diff = '--- "a/tools/perch\\303\\251.py"\n+++ /dev/null\n@@ -1 +0,0 @@\n-aws = "' + CHIAVE_AWS + '"\n'
        self.assertEqual(find_secrets(diff), [])


if __name__ == "__main__":
    unittest.main()
