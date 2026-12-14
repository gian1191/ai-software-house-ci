"""K80: la ricerca delle chiavi guarda anche i file con un nome strano (accento, spazio, virgolette).

Git scrive tra virgolette e con dei codici i nomi con lettere non inglesi o con virgolette
(«+++ "b/tools/perch\\303\\251.py"») e mette un tab in fondo ai nomi con uno spazio.
La prova usa un diff vero, prodotto da git in un progetto finto.

K84: una riga scritta nel file che comincia con «++ » nel diff diventa «+++ …», e una tolta che comincia
con «-- » diventa «--- …». Non devono sembrare l'inizio di un altro file: le righe dopo si guardano lo stesso.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import riferimento_git
from tools import workspace
from tools.workspace import DIFF_NON_LEGGIBILE, find_secrets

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


def _diff_di_due_commit(prima: dict[str, str], dopo: dict[str, str], *opzioni: str) -> str:
    """Il diff vero di git fra due commit: `prima` e `dopo` dicono nome del file -> testo."""
    with tempfile.TemporaryDirectory() as cartella_testo:
        cartella = Path(cartella_testo)
        _git(cartella, "init", "-q")
        for contenuto in (prima, dopo):
            (cartella / "LEGGIMI.txt").write_text(f"progetto finto {len(contenuto)}\n", encoding="utf-8")
            for nome, testo in contenuto.items():
                percorso = cartella / nome
                percorso.parent.mkdir(parents=True, exist_ok=True)
                percorso.write_text(testo, encoding="utf-8")
            _git(cartella, "add", "-A")
            _git(cartella, "commit", "-q", "-m", "passo")
        return _git(cartella, *riferimento_git.diff_testo(*opzioni, "HEAD~1", "HEAD"))


# K84: righe che nel diff sembrano l'inizio di un file. La chiave finta viene dopo, nello stesso file.
CON_TRAPPOLA = f'testo = """\n++ nulla\n++ b/finto.py\n"""\naws = "{CHIAVE_AWS}"\n'
PRIMA_CON_RIGA_TOLTA = "a = 1\n-- vecchia\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\n"
DOPO_CON_RIGA_TOLTA = f'a = 1\n++ nuova\nb = 2\nc = 3\nd = 4\ne = 5\naws = "{CHIAVE_AWS}"\n'


class TestFindSecretsRigaConDuePiu(unittest.TestCase):
    def test_git_scrive_davvero_la_riga_come_un_intestazione(self):
        diff = _diff_di_due_commit({}, {"tools/uno.py": CON_TRAPPOLA}, "-U0")
        self.assertIn("\n+++ nulla\n", diff)
        self.assertIn("\n+++ b/finto.py\n", diff)

    def test_chiave_dopo_la_riga_trovata_con_il_nome_giusto(self):
        for opzioni in ((), ("-U0",)):
            with self.subTest(opzioni=opzioni):
                diff = _diff_di_due_commit({}, {"tools/uno.py": CON_TRAPPOLA}, *opzioni)
                self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 5, "kind": "chiave AWS"}])

    def test_due_file_nello_stesso_diff_ognuno_con_il_suo_nome(self):
        diff = _diff_di_due_commit({}, {"tools/uno.py": CON_TRAPPOLA, "tools/zeta.py": CON_TRAPPOLA})
        self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 5, "kind": "chiave AWS"},
                                              {"file": "tools/zeta.py", "line": 5, "kind": "chiave AWS"}])

    def test_riga_tolta_con_due_meno_e_poi_riga_con_due_piu(self):
        for opzioni in ((), ("-U0",)):
            with self.subTest(opzioni=opzioni):
                diff = _diff_di_due_commit({"tools/uno.py": PRIMA_CON_RIGA_TOLTA},
                                           {"tools/uno.py": DOPO_CON_RIGA_TOLTA}, *opzioni)
                self.assertIn("\n--- vecchia\n+++ nuova\n", diff)
                self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 7, "kind": "chiave AWS"}])

    def test_senza_righe_diff_git_i_pezzi_si_chiudono_contando_le_righe(self):
        # Un diff «-u» classico non ha «diff --git»: dopo l'ultima riga del pezzo viene subito il file dopo.
        pezzo = '@@ -1,2 +1,2 @@\n-vecchia\n+aws = "' + CHIAVE_AWS + '"\n tenuta\n'
        diff = "--- a/uno.py\n+++ b/uno.py\n" + pezzo + "--- a/due.py\n+++ b/due.py\n" + pezzo
        self.assertEqual(find_secrets(diff), [{"file": "uno.py", "line": 1, "kind": "chiave AWS"},
                                              {"file": "due.py", "line": 1, "kind": "chiave AWS"}])

    def test_riga_senza_a_capo_in_fondo_non_chiude_il_pezzo(self):
        # Git scrive «\\ No newline at end of file» anche in mezzo al pezzo, dopo l'ultima riga tolta.
        dopo = f'a = 1\n++ nulla\naws = "{CHIAVE_AWS}"'
        for opzioni in ((), ("-U0",)):
            with self.subTest(opzioni=opzioni):
                diff = _diff_di_due_commit({"tools/uno.py": "a = 1\nvecchia"}, {"tools/uno.py": dopo}, *opzioni)
                self.assertIn("-vecchia\n\\ No newline at end of file\n+++ nulla\n", diff)
                self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 3, "kind": "chiave AWS"}])

    def test_parola_riservata_dopo_la_riga_con_due_piu(self):
        diff = _diff_di_due_commit({}, {"tools/uno.py": CON_TRAPPOLA + "nome = 'Cliente'\n"}, "-U0")
        self.assertIn({"file": "tools/uno.py", "line": 6, "kind": "parola riservata"},
                      find_secrets(diff, words=["cliente"]))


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
        # K84: dopo «+++ /dev/null» una riga «+» non ha un file: se /dev/null diventasse un nome, verrebbe letta.
        self.assertIsNone(riferimento_git.percorso_nuovo("+++ /dev/null"))
        diff = '--- "a/tools/perch\\303\\251.py"\n+++ /dev/null\n+aws = "' + CHIAVE_AWS + '"\n'
        # K84 bis: la riga non viene letta, ma nemmeno saltata in silenzio: git non la scriverebbe mai così.
        self.assertEqual(find_secrets(diff), [{"file": "(file sconosciuto)", "line": 0, "kind": DIFF_NON_LEGGIBILE}])



# K84 bis: caratteri che per Python chiudono una riga e per git no. Il salto pagina «\x0c» è comune nei file Python.
NASCOSTI = ["\r", "\x0c", "\x0b", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]


def _diff_della_casa(prima: dict[str, str], dopo: dict[str, str], *opzioni: str) -> str:
    """Il diff letto come lo legge la casa prima di cercare le chiavi (orchestrator: workspace.git «diff -U0»)."""
    with tempfile.TemporaryDirectory() as cartella_testo:
        cartella = Path(cartella_testo)
        _git(cartella, "init", "-q")
        for contenuto in (prima, dopo):
            (cartella / "LEGGIMI.txt").write_text(f"progetto finto {len(contenuto)}\n", encoding="utf-8")
            for nome, testo in contenuto.items():
                (cartella / nome).parent.mkdir(parents=True, exist_ok=True)
                (cartella / nome).write_bytes(testo.encode("utf-8"))
            _git(cartella, "add", "-A")
            _git(cartella, "commit", "-q", "-m", "passo")
        return workspace.git(cartella, "diff", *opzioni, "HEAD~1", "HEAD")


def _come_prima(diff: str) -> str:
    """Lo stesso diff spezzato come facevano text=True e splitlines(): ogni carattere nascosto diventa un a capo."""
    return "\n".join(diff.splitlines()) + "\n"


class TestFindSecretsCaratteriNascosti(unittest.TestCase):
    def test_un_carattere_nascosto_non_fa_perdere_il_conto(self):
        for nascosto in NASCOSTI:
            dopo = f'testo = "a{nascosto}b"\n++ nulla\naws = "{CHIAVE_AWS}"\n'
            for opzioni in ((), ("-U0",)):
                with self.subTest(nascosto=repr(nascosto), opzioni=opzioni):
                    diff = _diff_della_casa({}, {"tools/uno.py": dopo}, *opzioni)
                    self.assertIn(nascosto, diff)
                    self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 3, "kind": "chiave AWS"}])

    def test_intestazioni_finte_dietro_un_carattere_nascosto(self):
        # Dietro il carattere nascosto, un file finto: senza nome («/dev/null») o con un nome qualunque.
        for nascosto in NASCOSTI:
            for finto in ("/dev/null", "b/finto.py"):
                trappola = nascosto.join(["a = 1", "diff --git a/f b/f", "--- a/f", f"+++ {finto}", "@@ -0,0 +1,0 @@"])
                prima = {"tools/uno.py": "a = 0\nb = 2\nc = 3\n"}
                dopo = {"tools/uno.py": f'{trappola}\nb = 2\nc = 3\naws = "{CHIAVE_AWS}"\n'}
                with self.subTest(nascosto=repr(nascosto), finto=finto):
                    diff = _diff_della_casa(prima, dopo, "-U0")
                    self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 4, "kind": "chiave AWS"}])
                    letto_come_prima = find_secrets(_come_prima(diff))
                    self.assertTrue(letto_come_prima, "spezzato male, il diff deve dare almeno l'allarme")

    def test_diff_spezzato_male_da_l_allarme_e_non_passa(self):
        for nascosto in NASCOSTI:
            dopo = f'testo = "a{nascosto}b"\n++ nulla\naws = "{CHIAVE_AWS}"\n'
            with self.subTest(nascosto=repr(nascosto)):
                trovati = find_secrets(_come_prima(_diff_della_casa({}, {"tools/uno.py": dopo}, "-U0")))
                self.assertIn({"file": "tools/uno.py", "line": 2, "kind": DIFF_NON_LEGGIBILE}, trovati)

    def test_finto_file_nascosto_non_fa_sparire_il_file_cattivo(self):
        # Dietro il carattere nascosto, un finto «Binary files … differ» che nomina un altro file cambiato nello stesso
        # lavoro: _diff_leggibile non deve mettere al posto del file cattivo il diff dell'altro.
        finto = "Binary files a/tools/altro.py and b/tools/altro.py differ"
        for nascosto in NASCOSTI:
            dopo = {"tools/altro.py": "a = 1\nb = 2\n",
                    "tools/cattivo.py": f'x = 1{nascosto}{finto}\naws = "{CHIAVE_AWS}"\n'}
            with self.subTest(nascosto=repr(nascosto)):
                diff = _diff_della_casa({"tools/altro.py": "a = 1\n"}, dopo, "-U0")
                self.assertIn("+++ b/tools/cattivo.py\n", diff)
                self.assertEqual(workspace.codice_nascosto(diff), [])
                self.assertEqual(find_secrets(diff), [{"file": "tools/cattivo.py", "line": 2, "kind": "chiave AWS"}])

    def test_file_nascosto_vero_con_a_capo_di_windows(self):
        diff = "diff --git a/t.py b/t.py\r\nBinary files a/t.py and b/t.py differ\r\n"
        self.assertEqual(workspace.codice_nascosto(diff), ["t.py"])

    def test_file_con_a_capo_di_windows_resta_come_prima(self):
        dopo = f'uno = 1\r\naws = "{CHIAVE_AWS}"\r\n'
        diff = _diff_della_casa({}, {"tools/uno.py": dopo}, "-U0")
        self.assertNotIn("\r", diff)
        self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 2, "kind": "chiave AWS"}])

    def test_riga_tolta_con_il_numero_vecchio_sottinteso(self):
        # «@@ -3 +2,0 @@»: il pezzo ha una riga vecchia anche se il numero non c'è.
        diff = _diff_della_casa({"tools/uno.py": "a = 1\nb = 2\nc = 3\n"}, {"tools/uno.py": "a = 1\nb = 2\n"}, "-U0")
        self.assertRegex(diff, r"\n@@ -3 \+2,0 @@[^\n]*\n-c = 3\n")
        self.assertEqual(find_secrets(diff), [])

    def test_numero_vecchio_sottinteso_e_righe_nuove_dopo(self):
        diff = _diff_della_casa({"tools/uno.py": "a = 1\n"}, {"tools/uno.py": f'b = 1\n++ nulla\naws = "{CHIAVE_AWS}"\n'},
                                "-U0")
        self.assertIn("@@ -1 +1,3 @@\n", diff)
        self.assertEqual(find_secrets(diff), [{"file": "tools/uno.py", "line": 3, "kind": "chiave AWS"}])

    def test_righe_fuori_dai_pezzi_danno_l_allarme_e_si_leggono_lo_stesso(self):
        # Senza riga «@@» git non scrive mai righe «+»: allarme, ma le chiavi si cercano comunque, riga per riga.
        diff = f'+++ b/tools/uno.py\n+aws = "{CHIAVE_AWS}"\n+gh = "{TOKEN_GITHUB}"\n'
        self.assertEqual(find_secrets(diff), [
            {"file": "tools/uno.py", "line": 0, "kind": DIFF_NON_LEGGIBILE},
            {"file": "tools/uno.py", "line": 0, "kind": "chiave AWS"},
            {"file": "tools/uno.py", "line": 1, "kind": DIFF_NON_LEGGIBILE},
            {"file": "tools/uno.py", "line": 1, "kind": "token GitHub"},
        ])

    def test_pezzo_tagliato_in_fondo_da_l_allarme(self):
        diff = '--- /dev/null\n+++ b/uno.py\n@@ -0,0 +1,3 @@\n+a = 1\n'
        self.assertEqual(find_secrets(diff), [{"file": "uno.py", "line": 2, "kind": DIFF_NON_LEGGIBILE}])

    def test_pezzo_che_non_si_sa_contare_da_l_allarme(self):
        for intestazione in ("@@@ -1,1 -1,1 +1,2 @@@", "@@ -a +b @@"):
            with self.subTest(intestazione=intestazione):
                diff = f"--- a/uno.py\n+++ b/uno.py\n{intestazione}\n"
                self.assertEqual(find_secrets(diff), [{"file": "uno.py", "line": 0, "kind": DIFF_NON_LEGGIBILE}])


if __name__ == "__main__":
    unittest.main()
