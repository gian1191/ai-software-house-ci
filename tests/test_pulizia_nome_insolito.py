"""K60: la pulizia copia, ricontrolla e cancella sempre lo stesso ramo.

Un nome scritto in modo insolito («heads/ai/x», «/ai/x», «origin/ai/x») non si tocca: niente fetch, niente tag,
niente push. `main`, `sviluppo` e simili rispondono con una frase chiara, senza copia e senza errori.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import pulizia_rami_remoti as remoti
from tools import pulizia_sessioni_inutili as inutili

INSOLITI = ("heads/ai/x", "/ai/x", "origin/ai/x")
PROTETTI = ("main", "sviluppo", "heads/main")


class Registro:
    """Un `esegui` finto che ricorda ogni comando e risponde sempre bene."""

    def __init__(self):
        self.chiamate = []

    def __call__(self, comando, **_):
        self.chiamate.append(list(comando))
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _fatti(ramo):
    return lambda _nome: {"cartella": False, "rif": f"refs/heads/{ramo}", "ramo": ramo, "sha": "abc", "in_main": True}


class TogliFintoTest(unittest.TestCase):
    def test_nome_insolito_non_lancia_niente(self):
        for ramo in INSOLITI:
            esegui = Registro()
            riga = remoti.togli(esegui, Path("."), ramo, "abc", "prova")
            self.assertEqual(riga, f"Non tolgo il ramo {ramo} su GitHub: nome non riconosciuto.", ramo)
            self.assertEqual(esegui.chiamate, [], ramo)

    def test_protetto_risponde_senza_copia(self):
        for ramo in PROTETTI:
            esegui = Registro()
            riga = remoti.togli(esegui, Path("."), ramo, "abc", "prova")
            self.assertEqual(riga, f"Non tolgo il ramo {ramo} su GitHub: è protetto.", ramo)
            self.assertEqual(esegui.chiamate, [], ramo)

    def test_nome_normale_fa_il_giro_di_oggi(self):
        esegui = Registro()
        remoti.togli(esegui, Path("."), "ai/x", "abc", "prova")
        self.assertEqual(esegui.chiamate[0][:3], ["git", "fetch", "-q"])

    def test_sessioni_nome_insolito_non_lancia_niente(self):
        for ramo in INSOLITI:
            esegui = Registro()
            nota = inutili._togli({"session": "s"}, Path("."), _fatti(ramo), esegui)
            self.assertIn(f"Non tolgo il ramo {ramo} su GitHub: nome non riconosciuto.", nota, ramo)
            self.assertEqual(esegui.chiamate, [], ramo)

    def test_sessioni_protetto_risponde(self):
        for ramo in PROTETTI:
            esegui = Registro()
            nota = inutili._togli({"session": "s"}, Path("."), _fatti(ramo), esegui)
            self.assertIn(f"Non tolgo il ramo {ramo} su GitHub: è protetto.", nota, ramo)
            self.assertEqual(esegui.chiamate, [], ramo)

    def test_sessioni_nome_normale_si_toglie(self):
        esegui = Registro()
        nota = inutili._togli({"session": "s"}, Path("."), _fatti("ai/x"), esegui)
        self.assertEqual(nota, " [ramo ai/x a abc]")
        self.assertEqual(esegui.chiamate[0], ["git", "branch", "-D", "ai/x"])
        self.assertEqual(esegui.chiamate[1][-1], "refs/heads/ai/x")

    def test_sessioni_ramo_non_in_main_resta_senza_frase(self):
        esegui = Registro()
        fatti = lambda _n: {"cartella": False, "rif": "r", "ramo": "heads/ai/x", "sha": "abc", "in_main": False}  # noqa: E731
        self.assertEqual(inutili._togli({"session": "s"}, Path("."), fatti, esegui), " [ramo heads/ai/x a abc]")
        self.assertEqual(esegui.chiamate, [])


def _git(cartella, *args):
    return subprocess.run(["git", *args], cwd=str(cartella), capture_output=True, text=True, check=False)


class TogliGitVeroTest(unittest.TestCase):
    """Con i due rami «heads/ai/x» e «ai/x» su un archivio finto, dopo la pulizia ci sono ancora tutti e due."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.origine, self.lavoro = base / "origine.git", base / "lavoro"
        _git(base, "init", "-q", "--bare", "-b", "main", str(self.origine))
        _git(base, "clone", "-q", str(self.origine), str(self.lavoro))
        _git(self.lavoro, "-c", "user.name=p", "-c", "user.email=p@p", "-c", "commit.gpgsign=false",
             "commit", "-q", "--allow-empty", "-m", "uno")
        self.sha = _git(self.lavoro, "rev-parse", "HEAD").stdout.strip()
        for ramo in ("main", "heads/ai/x", "ai/x"):
            _git(self.lavoro, "push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        _git(self.lavoro, "fetch", "-q", "origin")

    def esegui(self, comando, cwd=None, **_):
        return subprocess.run(comando, cwd=str(cwd or self.lavoro), capture_output=True, text=True, check=False)

    def rami(self):
        uscita = _git(self.lavoro, "ls-remote", "--heads", "origin").stdout
        return {riga.split("\t")[1].removeprefix("refs/heads/") for riga in uscita.splitlines()}

    def controlla(self):
        self.assertTrue({"heads/ai/x", "ai/x"} <= self.rami())
        self.assertEqual(_git(self.lavoro, "ls-remote", "--tags", "origin").stdout.strip(), "")

    def test_togli_non_cancella_il_ramo_simile(self):
        riga = remoti.togli(self.esegui, self.lavoro, "heads/ai/x", self.sha, "prova")
        self.assertIn("nome non riconosciuto", riga)
        self.controlla()

    def test_sessioni_non_cancellano_il_ramo_simile(self):
        _git(self.lavoro, "branch", "heads/ai/x", self.sha)
        _git(self.lavoro, "branch", "ai/x", self.sha)
        nota = inutili._togli({"session": "s"}, self.lavoro, _fatti("heads/ai/x"), self.esegui)
        self.assertIn("nome non riconosciuto", nota)
        self.controlla()
        locali = _git(self.lavoro, "for-each-ref", "--format=%(refname)", "refs/heads").stdout.split()
        self.assertTrue({"refs/heads/heads/ai/x", "refs/heads/ai/x"} <= set(locali), locali)


if __name__ == "__main__":
    unittest.main()
