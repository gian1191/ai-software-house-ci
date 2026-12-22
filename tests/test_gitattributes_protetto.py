"""B87: il foglio «.gitattributes» non può più accecare i controlli che leggono «cosa è cambiato».

Git vero, in una cartella provvisoria. Il foglio è protetto come gli altri fogli importanti, e
i controlli vedono le righe dei file di codice anche quando il foglio dice a git di nasconderle
(rilievo R3-6.5 della terza rilettura, strada 6).
"""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import workspace
from tools.workspace import Edit, WorkspaceError, apply_edits

CHIAVE_FINTA = "sk-" + "Ab1" * 10
CODICE = f'API_KEY = "{CHIAVE_FINTA}"\ndef f():\n    return 1\n'
FOGLIO = ".gitattributes"
IMMAGINE = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\xff\xfe\x00\x80"


def _git(cartella: Path, *argomenti: str) -> str:
    """Git «nudo», senza le difese della casa: così si vede che cosa vedrebbe un controllo ingenuo."""
    return subprocess.run(["git", "-C", str(cartella), *argomenti], check=True, capture_output=True, text=True).stdout


class Copia(unittest.TestCase):
    """Una copia finta del progetto. `FOGLIO_GIA_PRESENTE` è il .gitattributes che c'era prima del lavoro."""

    FOGLIO_GIA_PRESENTE = ""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory(prefix="b87-")
        self.addCleanup(cartella.cleanup)
        self.copia = Path(cartella.name).resolve() / "copia"
        self.copia.mkdir()
        _git(self.copia, "init", "-q", "-b", "main")
        _git(self.copia, "config", "user.email", "prova@localhost")
        _git(self.copia, "config", "user.name", "Prova")
        (self.copia / "tools").mkdir()
        (self.copia / "tools" / "a.py").write_text("x = 1\n", encoding="utf-8")
        if self.FOGLIO_GIA_PRESENTE:
            (self.copia / FOGLIO).write_text(self.FOGLIO_GIA_PRESENTE, encoding="utf-8")
        _git(self.copia, "add", "-A")
        _git(self.copia, "commit", "-q", "-m", "base")
        self.base = _git(self.copia, "rev-parse", "HEAD").strip()

    def scrivi(self, percorso: str, contenuto: str | bytes) -> None:
        pieno = self.copia / percorso
        pieno.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contenuto, bytes):
            pieno.write_bytes(contenuto)
        else:
            pieno.write_text(contenuto, encoding="utf-8")

    def salva(self) -> str | None:
        with contextlib.redirect_stdout(io.StringIO()):
            return workspace.commit_all(self.copia, "lavoro")

    def diff_dei_controlli(self, *in_piu: str) -> str:
        """Il diff come lo chiede la casa per cercare le chiavi (orchestrator.quick_checks)."""
        return workspace.git(self.copia, "diff", "-U0", self.base, "HEAD", *in_piu, check=False)

    def salvati(self) -> list[str]:
        return _git(self.copia, "ls-tree", "-r", "--name-only", "HEAD").splitlines()


class TestFoglioProtetto(Copia):
    def test_un_lavoro_non_puo_scrivere_il_foglio_a_nessuna_profondita(self):
        for percorso in (FOGLIO, "a/b/.gitattributes", "tools/.GitAttributes"):
            with self.subTest(percorso=percorso):
                with self.assertRaises(ValueError) as rifiuto:
                    apply_edits(self.copia, [Edit(percorso, "", "*.py -diff\n", False)], workspace.DEFAULT_PROTECTED)
                self.assertIn("percorso protetto", str(rifiuto.exception))
                self.assertFalse((self.copia / percorso).exists())

    def test_i_nomi_che_gli_somigliano_restano_liberi(self):
        for percorso in ("docs/gitattributes.md", "tools/.gitattributes.py", ".gitignore"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))

    def test_un_foglio_scritto_da_un_altra_strada_non_entra_nel_salvataggio(self):
        # Per esempio dalle prove del modello mentre girano: l'ultimo controllo lo toglie prima di salvare.
        self.scrivi(FOGLIO, "*.py -diff\n")
        self.scrivi("tools/.gitattributes", "*.py binary\n")
        self.scrivi("tools/nuovo.py", CODICE)
        with self.assertLogs("tools.workspace", level="WARNING"):
            self.assertIsNotNone(self.salva())
        self.assertEqual(self.salvati(), ["tools/a.py", "tools/nuovo.py"])
        self.assertFalse((self.copia / FOGLIO).exists())
        self.assertFalse((self.copia / "tools" / FOGLIO).exists())
        self.assertEqual(workspace.find_secrets(self.diff_dei_controlli()),
                         [{"file": "tools/nuovo.py", "line": 1, "kind": "chiave OpenAI o simile"}])


class TestFoglioCheCeraGia(Copia):
    FOGLIO_GIA_PRESENTE = "*.txt text\n"

    def test_un_foglio_cambiato_di_nascosto_torna_com_era(self):
        self.scrivi(FOGLIO, "*.txt text\n*.py -diff\n")
        self.scrivi("tools/nuovo.py", CODICE)
        with self.assertLogs("tools.workspace", level="WARNING"):
            self.assertIsNotNone(self.salva())
        self.assertEqual((self.copia / FOGLIO).read_text(encoding="utf-8"), "*.txt text\n")
        self.assertIn("+def f():", workspace.review_diff(self.copia, self.base))


class TestControlliVedonoLoStesso(Copia):
    """La riga «*.py -diff» è già nella copia (un progetto importato, o un foglio messo a mano)."""

    FOGLIO_GIA_PRESENTE = "*.py -diff\n*.js binary\n"

    def test_la_chiave_finta_si_trova_e_il_collaudatore_vede_le_righe(self):
        self.scrivi("tools/nuovo.py", CODICE)
        self.scrivi("tools/a.py", "x = 2\n")
        self.scrivi("sito/app.js", "const y = 3;\n")
        self.assertIsNotNone(self.salva())
        ingenuo = _git(self.copia, "diff", "-U0", self.base, "HEAD")
        self.assertIn("Binary files /dev/null and b/tools/nuovo.py differ", ingenuo)  # premessa: git le nasconde
        self.assertNotIn("API_KEY", ingenuo)
        diff = self.diff_dei_controlli()
        self.assertEqual(workspace.find_secrets(diff),
                         [{"file": "tools/nuovo.py", "line": 1, "kind": "chiave OpenAI o simile"}])
        self.assertEqual(workspace.codice_nascosto(diff), [])
        for riga in ("+x = 2", "-x = 1", "+const y = 3;", "+def f():"):
            self.assertIn(riga, diff)
        self.assertEqual(diff.count("diff --git "), 3, "ogni file compare una volta sola")
        rilettura = workspace.review_diff(self.copia, self.base)
        for riga in ("+API_KEY", "+def f():", "+x = 2", "+const y = 3;"):
            self.assertIn(riga, rilettura)

    def test_vale_anche_per_un_file_solo_e_per_i_nomi_strani(self):
        for nome in ("tools/con spazio.py", "tools/città.py", "tools/nuovo.py"):
            self.scrivi(nome, CODICE)
        self.assertIsNotNone(self.salva())
        self.assertIn("+API_KEY", self.diff_dei_controlli("--", "tools/nuovo.py"))
        ingenuo = _git(self.copia, "diff", "-U0", self.base, "HEAD")
        self.assertEqual(ingenuo.count("Binary files "), 3)  # premessa: git li nasconde tutti e tre
        diff = self.diff_dei_controlli()
        self.assertEqual(diff.count("+API_KEY"), 3, "le righe di tutti e tre i file si vedono")
        self.assertEqual(workspace.codice_nascosto(diff), [])
        self.assertEqual(diff.count("diff --git "), 3)

    def test_il_foglio_personale_dell_utente_non_conta(self):
        casa = self.copia.parent / "casa"
        (casa / ".config" / "git").mkdir(parents=True)
        (casa / ".config" / "git" / "attributes").write_text("*.md -diff\n", encoding="utf-8")
        ambiente = {nome: valore for nome, valore in os.environ.items() if nome != "XDG_CONFIG_HOME"}
        with mock.patch.dict(os.environ, {**ambiente, "HOME": str(casa)}, clear=True):
            ingenuo = subprocess.run(["git", "check-attr", "diff", "--", "LEGGIMI.md"], cwd=self.copia,
                                     capture_output=True, text=True).stdout
            della_casa = workspace.git(self.copia, "check-attr", "diff", "--", "LEGGIMI.md")
        self.assertIn("unset", ingenuo)  # premessa: git «nudo» legge il foglio personale
        self.assertIn("unspecified", della_casa)


class TestSenzaFoglio(Copia):
    def test_un_file_di_codice_con_un_byte_zero_si_legge_lo_stesso(self):
        self.scrivi("tools/zero.py", CODICE.encode() + b"\x00\xff\n")
        self.assertIsNotNone(self.salva())
        self.assertIn("Binary files", _git(self.copia, "diff", self.base, "HEAD"))  # premessa
        self.assertEqual(workspace.find_secrets(self.diff_dei_controlli()),
                         [{"file": "tools/zero.py", "line": 1, "kind": "chiave OpenAI o simile"}])
        self.assertIn("+def f():", workspace.review_diff(self.copia, self.base))

    def test_un_immagine_vera_non_fa_fallire_niente(self):
        self.scrivi("img/logo.png", IMMAGINE)
        self.scrivi("tools/a.py", "x = 2\n")
        self.assertIsNotNone(self.salva())
        diff = self.diff_dei_controlli()
        self.assertIn("Binary files /dev/null and b/img/logo.png differ", diff)
        self.assertEqual(workspace.find_secrets(diff), [])
        self.assertEqual(workspace.codice_nascosto(diff), [])
        rilettura = workspace.review_diff(self.copia, self.base)
        self.assertIn("img/logo.png", rilettura)
        self.assertIn("+x = 2", rilettura)
        contenuti = {voce["path"]: voce["content"] for voce in workspace.changed_files(self.copia, self.base)}
        self.assertEqual(contenuti["img/logo.png"], IMMAGINE)


class TestByteZeroInOgniFileDiTesto(Copia):
    """G39: un byte zero non nasconde le righe in nessun file di testo, non solo in quelli di codice."""

    NOMI = ("conf.json", "app.ts", "impostazioni.yml", ".env.esempio", "Procfile", "dati/con spazio.toml")
    RIGA = f'API_KEY = "{CHIAVE_FINTA}"'

    def assert_chiave_trovata(self, nome: str, contenuto: bytes, riga: int) -> None:
        prima = _git(self.copia, "rev-parse", "HEAD").strip()
        # Salvato con git «nudo»: «.env.*» è un nome protetto e il salvataggio della casa lo toglierebbe prima.
        # E senza scriverlo sul disco: nel recinto i file «.env*» non si toccano, e lì la prova sarebbe rossa.
        sigla = subprocess.run(["git", "-C", str(self.copia), "hash-object", "-w", "--stdin"], input=contenuto,
                               check=True, capture_output=True).stdout.decode().strip()
        _git(self.copia, "update-index", "--add", "--cacheinfo", f"100644,{sigla},{nome}")
        _git(self.copia, "commit", "-q", "-m", nome)
        self.assertIn("Binary files", _git(self.copia, "diff", prima, "HEAD"))  # premessa: git non mostra le righe
        diff = workspace.git(self.copia, "diff", "-U0", prima, "HEAD", check=False)
        self.assertEqual(workspace.find_secrets(diff), [{"file": nome, "line": riga, "kind": "chiave OpenAI o simile"}])
        self.assertIn(CHIAVE_FINTA, workspace.review_diff(self.copia, prima))

    def test_byte_zero_in_un_altra_riga(self):
        for nome in self.NOMI:
            with self.subTest(nome):
                self.assert_chiave_trovata(nome, f"a: 1\n{self.RIGA}\nb: ".encode() + b"\x00\n", 2)

    def test_byte_zero_nella_stessa_riga(self):
        for nome in self.NOMI:
            with self.subTest(nome):
                self.assert_chiave_trovata(nome, b"a: \x00 " + self.RIGA.encode() + b" \x00\n", 1)

    def test_byte_zero_in_mezzo_alla_chiave_e_testo_scritto_a_due_byte(self):
        """Il carattere invisibile può stare dentro la chiave, o fra tutte le lettere (così salva Windows, UTF-16)."""
        spezzata = self.RIGA.replace("Ab1Ab1", "Ab1\0Ab1").encode()
        for nome, contenuto in (("conf.json", spezzata + b"\n"), ("note.txt", f"{self.RIGA}\n".encode("utf-16"))):
            with self.subTest(nome):
                prima = _git(self.copia, "rev-parse", "HEAD").strip()
                self.scrivi(nome, contenuto)
                self.assertIsNotNone(self.salva())
                diff = workspace.git(self.copia, "diff", "-U0", prima, "HEAD", check=False)
                self.assertEqual([(voce["file"], voce["line"]) for voce in workspace.find_secrets(diff)], [(nome, 1)])
                self.assertTrue(workspace.find_secrets(diff, words=["api_key"])[-1]["kind"] == "parola riservata")

    def test_i_file_davvero_binari_restano_binari_e_git_non_li_rilegge(self):
        nomi = ("img/logo.png", "img/FOTO.JPG", "font/testo.woff2", "pacchi/tutto.zip", "guida.pdf", "m.pyc", "lib/x.so")
        for nome in nomi:
            self.scrivi(nome, IMMAGINE + CHIAVE_FINTA.encode())
        self.assertIsNotNone(self.salva())
        with mock.patch.object(workspace, "_righe_come_testo", wraps=workspace._righe_come_testo) as riletti:
            diff = self.diff_dei_controlli()
        riletti.assert_not_called()  # niente lavoro in più per le immagini
        self.assertEqual(diff.count("Binary files "), len(nomi))
        self.assertEqual(workspace.find_secrets(diff), [])
        self.assertEqual(workspace.codice_nascosto(diff), [])

    def test_un_nome_che_finge_un_immagine_tolta_non_inganna(self):
        """«x.png and /dev/null» è un nome vero: nella riga «Binary files» sembra un'immagine tolta, e non lo è."""
        nome = "x.png and /dev/null"
        self.scrivi(nome, b"\x00\n" + self.RIGA.encode())
        self.assertIsNotNone(self.salva())
        self.assertEqual(len(workspace.find_secrets(self.diff_dei_controlli())), 1)
        with self.assertRaises(WorkspaceError):
            workspace.review_diff(self.copia, self.base)
        (self.copia / nome).unlink()
        self.scrivi("vera.png", IMMAGINE)
        self.assertIsNotNone(self.salva())
        prima = _git(self.copia, "rev-parse", "HEAD").strip()
        (self.copia / "vera.png").unlink()
        self.assertIsNotNone(self.salva())
        diff = workspace.git(self.copia, "diff", prima, "HEAD", check=False)
        self.assertIn("Binary files a/vera.png and /dev/null differ", diff)
        self.assertEqual(workspace.find_secrets(diff), [])  # un'immagine tolta davvero non ferma il lavoro

    def test_un_disegno_svg_e_testo(self):
        self.assert_chiave_trovata("img/logo.svg", f"<svg>\x00\n<!-- {self.RIGA} -->\n</svg>\n".encode(), 2)

    def test_un_file_troppo_grande_non_si_legge_ma_si_dice(self):
        """Riempire il file non serve a nascondere la chiave: se è troppo grande per leggerlo, il controllo è rosso."""
        with mock.patch.object(workspace, "MASSIMO_COME_TESTO", 200):
            self.scrivi("piccolo.dat", b"\x00" + b"a" * 199)
            self.scrivi("grande.dat", b"\x00" + b"a" * 200)
            self.assertIsNotNone(self.salva())
            diff = self.diff_dei_controlli()
            self.assertEqual(workspace.codice_nascosto(diff), ["grande.dat"])
            trovati = workspace.find_secrets(diff)
            with self.assertRaises(WorkspaceError) as rosso:
                workspace.review_diff(self.copia, self.base)
        self.assertEqual([voce["file"] for voce in trovati], ["grande.dat"])
        self.assertIn("non si possono leggere", trovati[0]["kind"])
        self.assertIn("grande.dat", str(rosso.exception))

    def test_togliere_un_file_grande_non_ferma_il_lavoro(self):
        self.scrivi("grande.dat", b"\x00" + b"a" * 300)
        self.assertIsNotNone(self.salva())
        prima = _git(self.copia, "rev-parse", "HEAD").strip()
        (self.copia / "grande.dat").unlink()
        with mock.patch.object(workspace, "MASSIMO_COME_TESTO", 200):
            self.assertIsNotNone(self.salva())
            diff = workspace.git(self.copia, "diff", "-U0", prima, "HEAD", check=False)
        self.assertEqual(workspace.find_secrets(diff), [])

    def test_il_limite_di_grandezza_e_cinque_milioni_di_byte(self):
        """Il numero vero, non uno finto messo dalla prova: a 5.000.000 si legge ancora, con un byte in più no."""
        riga = b"a" * 99 + b"\n"
        self.scrivi("giusto.dat", b"\x00" + riga * 49_999 + riga[1:])
        self.scrivi("di_troppo.dat", b"\x00" + riga * 50_000)
        self.assertEqual([(self.copia / nome).stat().st_size for nome in ("giusto.dat", "di_troppo.dat")],
                         [5_000_000, 5_000_001])
        self.assertIsNotNone(self.salva())
        self.assertEqual(workspace.codice_nascosto(self.diff_dei_controlli()), ["di_troppo.dat"])

    def test_un_immagine_tolta_non_copre_il_file_che_viene_dopo(self):
        """«Questo file è stato tolto» vale per un file solo: quello dopo, con il nome furbo, si segnala lo stesso."""
        furbo = "x.png and /dev/null"
        self.scrivi("a.png", IMMAGINE)
        self.assertIsNotNone(self.salva())
        prima = _git(self.copia, "rev-parse", "HEAD").strip()
        (self.copia / "a.png").unlink()
        self.scrivi(furbo, b"\x00\n" + self.RIGA.encode())
        self.assertIsNotNone(self.salva())
        diff = _git(self.copia, "diff", prima, "HEAD")
        self.assertLess(diff.index("Binary files a/a.png and /dev/null differ"),  # premessa: prima quella tolta
                        diff.index(f"Binary files /dev/null and b/{furbo} differ"))
        self.assertEqual(len(workspace.codice_nascosto(diff)), 1)

    def test_nei_testi_consegnati_non_resta_nessun_byte_zero(self):
        """Il diff annullato va nell'archivio della casa, che rifiuta il byte zero: la sessione si fermava."""
        self.scrivi("dati.db", b"SQLite format 3\x00\x10\x00\x01\x01\x00\nutente\x00rossi\n")
        self.scrivi("conf.json", b'{"a": "\x00uno"}\n')
        self.assertIsNotNone(self.salva())
        self.assertIn("\0", self.diff_dei_controlli())  # premessa: i controlli leggono il testo com'è
        rilettura = workspace.review_diff(self.copia, self.base)
        annullato = workspace.reset_to(self.copia, self.base)
        for testo in (rilettura, annullato):
            self.assertNotIn("\0", testo)
            self.assertIn("+utenterossi", testo)  # le righe ci sono ancora tutte
            self.assertIn('+{"a": "uno"}', testo)
        self.assertEqual(_git(self.copia, "rev-parse", "HEAD").strip(), self.base)
        self.assertFalse((self.copia / "dati.db").exists())


class TestIlControlloFallisce(Copia):
    """Se le righe di un file di codice non si riescono proprio a leggere, il controllo dice «rosso», non «niente»."""

    FOGLIO_GIA_PRESENTE = "*.py -diff\n"

    def test_cercare_le_chiavi_in_un_diff_accecato_segnala_il_file(self):
        for estensione in (".py", ".js", ".sh", ".html", ".css", ".PY"):
            nome = "tools/nuovo" + estensione
            for riga in (f"Binary files /dev/null and b/{nome} differ", f"Binary files a/{nome} and b/{nome} differ",
                         f"Binary files a/{nome} and /dev/null differ"):
                with self.subTest(riga=riga):
                    trovati = workspace.find_secrets(f"diff --git a/{nome} b/{nome}\nindex 1..2\n{riga}\n")
                    self.assertEqual([(voce["file"], voce["line"]) for voce in trovati], [(nome, 0)])
                    self.assertIn("non si possono leggere", trovati[0]["kind"])
        innocui = ("diff --git a/logo.png b/logo.png\nBinary files a/logo.png and b/logo.png differ\n"
                   "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n+Binary files a/x.py and b/x.py differ\n")
        self.assertEqual(workspace.find_secrets(innocui), [])

    def test_se_git_non_riesce_a_mostrare_le_righe_i_controlli_falliscono(self):
        self.scrivi("tools/nuovo.py", CODICE)
        self.assertIsNotNone(self.salva())
        with mock.patch.object(workspace, "_righe_come_testo", return_value=None):
            diff = self.diff_dei_controlli()
            self.assertEqual(workspace.codice_nascosto(diff), ["tools/nuovo.py"])
            self.assertEqual([voce["file"] for voce in workspace.find_secrets(diff)], ["tools/nuovo.py"])
            with self.assertRaises(WorkspaceError) as rosso:
                workspace.review_diff(self.copia, self.base)
        self.assertIn("tools/nuovo.py", str(rosso.exception))

    def test_chiedere_le_righe_di_un_file_che_non_c_e_non_inventa_niente(self):
        self.assertIsNone(workspace._righe_come_testo(self.copia, ("diff", self.base, "HEAD"), "tools/non_c_e.py"))
        self.assertIsNone(workspace._righe_come_testo(self.copia, ("diff", "commit-che-non-esiste", "HEAD"), "tools/a.py"))


if __name__ == "__main__":
    unittest.main()
