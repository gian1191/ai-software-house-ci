"""B96: la ricerca delle chiavi dimenticate riconosce tutte le forme di chiave che il progetto usa.

Le chiavi sono finte e si compongono a pezzi: nel sorgente non c'è mai una chiave intera.
"""
import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import start_house as sh
from tools.workspace import copri_segreti, find_secrets, find_secrets_testo

FINTA = "FINTA" + "x9Zk2" * 8  # 45 lettere finte, senza ripetizioni da segnaposto
AWS = "AK" + "IA" + "ABCDEFGH23456789"

# Una riga per ogni forma: (nome della forma, riga del file, pezzo che non deve mai uscire intero).
FORME = [
    ("chiave OpenAI", 'chiave = "sk' + "-" + FINTA + '"', "sk-" + FINTA),
    ("chiave Anthropic", 'k = "sk' + "-ant-api03-" + FINTA + '"', "sk-ant-api03-" + FINTA),
    ("chiave AWS", "aws = " + AWS, AWS),
    ("chiave Google", 'g = "AI' + "za" + FINTA[:35] + '"', "AIza" + FINTA[:35]),
    ("token GitHub vecchio", 't = "gh' + "p_" + FINTA[:36] + '"', "ghp_" + FINTA[:36]),
    ("token GitHub nuovo", 't = "github' + "_pat_11" + FINTA + '"', "github_pat_11" + FINTA),
    ("token Telegram", 'BOT = "123456789:' + "AA" + FINTA[:33] + '"', "123456789:AA" + FINTA[:33]),
    ("token Sonar", 's = "sq' + "p_" + "0a1b2c3d4e" * 4 + '"', "sqp_" + "0a1b2c3d4e" * 4),
    ("indirizzo git con segreto", "origin = https://x-access-token:" + FINTA + "@github.com/g/r.git", FINTA),
    ("indirizzo database con password", 'DB = "postgresql://langgraph:' + FINTA + '@localhost:5432/lg"', FINTA),
    ("chiave privata", "-----BEGIN OPENSSH " + "PRIVATE KEY-----", None),
    ("intestazione Bearer", 'h = {"Authorization": "Bear' + "er " + FINTA + '"}', FINTA),
    ("riga .env senza virgolette", "FREELLMAPI_API_KEY=freellmapi-" + FINTA, "freellmapi-" + FINTA),
    ("export senza virgolette", "export SONAR_TOKEN=" + FINTA + "1", FINTA + "1"),
    ("valore tra virgolette", 'password = "' + FINTA + '"', FINTA),
]

# Parole che somigliano a una chiave ma non lo sono.
INNOCUE = [
    "import sk-learn",
    "pip install sk-learn-extra",
    "token = None",
    "self.token = compute_token_from_the_request(request)",
    'h = {"Authorization": f"Bearer {token}"}',
    'url = "https://github.com/gian1191/ai-software-house.git"',
    "API_TOKEN = os.environ.get('API_TOKEN')",
    "SECRET_PATTERNS = [",
    "PASSWORD_MIN_LENGTH = 12",
    'DB = "postgresql://utente:${DB_PASSWORD}@localhost/lg"',
    "ora = '12:30:45'",
    'return f"postgresql://{user}:{password}@localhost:5432/{db}"',  # come in orchestrator.py
]

# Il tipo che il controllo deve dire per ogni forma: senza una forma sua, una chiave verrebbe
# presa da una forma più generica (sk-ant- da sk-) e nessuna prova se ne accorgerebbe.
TIPI = {
    "chiave OpenAI": "chiave OpenAI o simile",
    "chiave Anthropic": "chiave Anthropic",
    "chiave AWS": "chiave AWS",
    "chiave Google": "chiave Google",
    "token GitHub vecchio": "token GitHub",
    "token GitHub nuovo": "token GitHub",
    "token Telegram": "token Telegram",
    "token Sonar": "token Sonar",
    "indirizzo git con segreto": "indirizzo con dentro un segreto",
    "indirizzo database con password": "indirizzo con dentro un segreto",
    "chiave privata": "chiave privata",
    "intestazione Bearer": "intestazione Bearer",
    "riga .env senza virgolette": "valore senza virgolette dato a un nome da segreto",
    "export senza virgolette": "valore senza virgolette dato a un nome da segreto",
    "valore tra virgolette": "valore assegnato a un nome da segreto",
}


def diff_di(righe: list[str], nome: str = "tools/nuovo.py") -> str:
    corpo = "".join("+" + r + "\n" for r in righe)
    return f"+++ b/{nome}\n@@ -0,0 +1,{len(righe)} @@\n" + corpo


class FormeTest(unittest.TestCase):
    def test_ogni_forma_trovata_con_file_e_riga(self):
        for nome, riga, _ in FORME:
            with self.subTest(forma=nome):
                trovati = find_secrets(diff_di(["x = 1", riga], "config/prod.py"))
                self.assertEqual(len(trovati), 1, trovati)
                self.assertEqual(trovati[0]["file"], "config/prod.py")
                self.assertEqual(trovati[0]["line"], 2)

    def test_ogni_forma_col_suo_tipo(self):
        self.assertEqual(set(TIPI), {nome for nome, _, _ in FORME})
        for nome, riga, _ in FORME:
            with self.subTest(forma=nome):
                trovati = find_secrets(diff_di([riga]))
                self.assertEqual([t["kind"] for t in trovati], [TIPI[nome]])

    def test_la_chiave_non_esce_mai_intera(self):
        for nome, riga, chiave in FORME:
            with self.subTest(forma=nome):
                uscita = repr(find_secrets(diff_di([riga])))
                if chiave:
                    self.assertNotIn(chiave, uscita)
                    self.assertNotIn(chiave[4:], uscita)

    def test_parole_innocue_non_segnalate(self):
        for riga in INNOCUE:
            with self.subTest(riga=riga):
                self.assertEqual(find_secrets(diff_di([riga])), [])


class RegistroTest(unittest.TestCase):
    def test_registro_con_una_chiave_segnalato(self):
        registro = "test_a ... ok\nFAIL: test_b\nAssertionError: " + FORME[6][1] + "\nRan 2 tests\n"
        trovati = find_secrets_testo(registro)
        self.assertEqual(trovati, [{"file": "registro", "line": 3, "kind": "token Telegram"}])

    def test_registro_pulito(self):
        self.assertEqual(find_secrets_testo("Ran 2 tests\nOK\n", "log delle prove"), [])
        self.assertEqual(find_secrets_testo(""), [])

    def test_copri_segreti_lascia_quattro_lettere(self):
        for nome, riga, chiave in FORME:
            with self.subTest(forma=nome):
                coperto = copri_segreti("prima\n" + riga + "\ndopo")
                self.assertTrue(coperto.startswith("prima\n") and coperto.endswith("\ndopo"))
                if chiave:
                    self.assertNotIn(chiave, coperto)
                    self.assertIn(chiave[:4] + "…", coperto)
                else:
                    self.assertNotIn("PRIVATE KEY", coperto)

    def test_copri_segreti_non_tocca_il_resto(self):
        testo = "\n".join(INNOCUE)
        self.assertEqual(copri_segreti(testo), testo)


def coppie():
    """(nome della forma, riga con il valore finto, riga con la chiave, la chiave, che cosa divide le due)."""
    for nome, riga, chiave in FORME:
        if chiave:  # la chiave privata non ha un valore: non può essere finta
            senza_virgolette = nome in ("riga .env senza virgolette", "export senza virgolette")
            yield nome, riga.replace(chiave, chiave[:-7] + "EXAMPLE"), riga, chiave, " # " if senza_virgolette else " ; "


class TuttaLaRigaTest(unittest.TestCase):
    """G39c: sulla riga si guardano tutti i valori, non solo il primo."""

    def test_un_valore_finto_non_copre_una_chiave(self):
        for nome, finta, vera, _, fra in coppie():
            for riga in (finta + fra + vera, vera + fra + finta, finta + fra + finta + fra + vera):
                with self.subTest(forma=nome, riga=riga):
                    self.assertEqual([t["kind"] for t in find_secrets(diff_di([riga]))], [TIPI[nome]])
                    self.assertEqual([t["kind"] for t in find_secrets_testo(riga)], [TIPI[nome]])

    def test_solo_valori_finti_non_segnalati(self):
        for nome, finta, _, _, fra in coppie():
            for riga in (finta, finta + fra + finta):
                with self.subTest(forma=nome, riga=riga):
                    self.assertEqual(find_secrets(diff_di([riga])), [])
                    self.assertEqual(copri_segreti(riga), riga)

    def test_si_copre_ogni_chiave_e_solo_quella(self):
        for nome, finta, vera, chiave, fra in coppie():
            coperta = vera.replace(chiave, chiave[:4] + "…")
            for riga, attesa in ((finta + fra + vera, finta + fra + coperta), (vera + fra + finta, coperta + fra + finta),
                                 (vera + fra + vera, coperta + fra + coperta)):
                with self.subTest(forma=nome, riga=riga):
                    self.assertEqual(copri_segreti(riga), attesa)

    def test_una_chiave_dentro_un_valore_finto(self):
        riga = "UN_TOKEN=your-value-1/ALTRO_TOKEN=" + FINTA
        self.assertEqual([t["kind"] for t in find_secrets_testo(riga)], [TIPI["export senza virgolette"]])
        self.assertEqual(copri_segreti(riga), "UN_TOKEN=your-value-1/ALTRO_TOKEN=FINT…")

    def test_una_chiave_attaccata_a_un_valore_finto(self):
        finta, vera = "sk" + "-your-key-xxxx-example-", "sk" + "-" + FINTA
        self.assertEqual([t["kind"] for t in find_secrets_testo(finta + vera)], [TIPI["chiave OpenAI"]])
        self.assertEqual(copri_segreti(finta + vera), finta + "sk-F…")


class GitignoreTest(unittest.TestCase):
    def test_file_con_chiavi_ignorati(self):
        # Un deposito git nuovo con il solo .gitignore del progetto: le regole di chi sta intorno non contano.
        regole = (Path(__file__).resolve().parent.parent / ".gitignore").read_text()
        with tempfile.TemporaryDirectory() as cartella:
            subprocess.run(["git", "init", "-q", cartella], check=True)
            (Path(cartella) / ".gitignore").write_text(regole)
            for nome in ("telegram.env", "config/prod.env", "credentials.json", "credentials-gcp.json"):
                with self.subTest(file=nome):
                    self.assertEqual(subprocess.run(["git", "check-ignore", "-q", nome], cwd=cartella).returncode, 0)
            self.assertEqual(subprocess.run(["git", "check-ignore", "-q", ".env.example"], cwd=cartella).returncode, 1)


class PostgresTest(unittest.TestCase):
    def controlla(self, indirizzo: str, password: str):
        with mock.patch.object(sh, "database_url", return_value=indirizzo):
            uscita = io.StringIO()
            with redirect_stdout(uscita), mock.patch.object(sh, "check_chromadb", return_value="c"), \
                    mock.patch.object(sh, "check_freellmapi", return_value="f"), \
                    mock.patch.object(sh, "check_claude", return_value="c"), \
                    mock.patch.object(sh, "check_claude_code", return_value="c"):
                self.assertFalse(sh.preflight({"mobile": {"enabled": False}}))
            with self.assertRaises(Exception) as errore:
                sh.check_postgres()
        testo = uscita.getvalue()
        self.assertIn("PostgreSQL", testo)
        self.assertIn("DATABASE_URL", testo)
        for dove in (testo, str(errore.exception), repr(errore.exception)):
            self.assertNotIn(password, dove)
        self.assertIsNone(errore.exception.__cause__)
        self.assertTrue(errore.exception.__suppress_context__)

    def test_password_con_percento_non_stampata(self):
        self.controlla("postgresql" + "://langgraph:" + "pa%ss-FINTA9" + "@localhost:1/langgraph", "pa%ss-FINTA9")

    def test_password_con_spazi_non_stampata(self):
        self.controlla("postgresql://langgraph:pa ss FINTA9@localhost:1/langgraph", "pa ss FINTA9")


if __name__ == "__main__":
    unittest.main()
