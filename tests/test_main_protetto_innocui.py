"""Ordine K71 (sessione L97): il guardiano non ferma più i comandi innocui che per caso nominano un ramo principale.

Per ogni comando che ora passa c'è accanto il gemello pericoloso, che resta fermo. In fondo una prova con git vero:
gli invii che ora passano non toccano main e sviluppo.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

# gli otto comandi di «Da dove viene» dell'ordine
OTTO = ("git branch -f ai/z origin/main", "git branch -c main ai/copia",
        "git push origin 'refs/heads/ai/*:refs/heads/ai/*'", "git push --prune origin ai/x",
        "git log --oneline > /tmp/x/.git/config.txt", "git commit -m 'scrivo > .git/config nel messaggio'",
        "git -c push.autoSetupRemote=true push origin ai/x", "git config branch.ai/x.description 'il mio lavoro'")
# i gemelli pericolosi scritti nel criterio di accettazione
GEMELLI = ("git branch -f main ai/x", "git branch -m ai/x sviluppo", "git push origin 'refs/heads/*:refs/heads/*'",
           "git push --prune origin", "git log --oneline > .git/config", "git -c push.default=upstream push",
           "git config branch.ai/x.merge refs/heads/main")


class Base(unittest.TestCase):
    def fermati(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                risultato = mp.decidi(c, ramo)
                self.assertTrue(risultato and risultato[0] == "blocca", c)

    def liberi(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, ramo), c)


class TestCriterio(Base):
    def test_gli_otto_comandi_passano(self):
        self.liberi(OTTO)

    def test_i_gemelli_restano_fermi(self):
        self.fermati(GEMELLI)

    def test_da_evento(self):
        # Il ramo «di adesso» è quello della cartella dell'evento: qui una cartella finta sul ramo ai/x, non il posto
        # dove girano le prove. Quel posto può essere main (la copia pubblica dopo una promozione) o
        # cartella-condivisa (il Mac): lì «git commit» è fermato, ed è giusto così.
        with tempfile.TemporaryDirectory() as finta:
            _git(finta, "init", "-q", "-b", "ai/x", ".")
            _git(finta, "-c", "user.email=prova@example.com", "-c", "user.name=Prova", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--allow-empty", "-m", "primo")
            self.assertEqual(_git(finta, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip(), "ai/x")
            for c in OTTO:
                with self.subTest(c):
                    self.assertIsNone(mp.da_evento({"tool_input": {"command": c}, "cwd": finta}), c)
        for c in GEMELLI:
            with self.subTest(c):
                risultato = mp.da_evento({"tool_input": {"command": c}, "cwd": "."})
                self.assertEqual(risultato and risultato[0], "blocca", c)


class TestRamiScritti(Base):
    """Punto 1: si guarda solo il ramo che viene scritto. Spostare (-m) toglie il ramo da dove era: lì contano tutti e due."""

    def test_forza_guarda_il_primo_nome(self):
        self.liberi(("git branch -f ai/z origin/main", "git branch -f ai/z sviluppo", "git branch --force ai/z main",
                     "git branch -qf ai/z refs/heads/main", "git branch -f ai/z HEAD"))
        self.fermati(("git branch -f main ai/x", "git branch -f sviluppo", "git branch --force sviluppo ai/x",
                      "git branch -qf heads/main HEAD", "git branch -f cartella-condivisa ai/x"))

    def test_copia_guarda_l_ultimo_nome(self):
        self.liberi(("git branch -c main ai/copia", "git branch -C sviluppo ai/copia", "git branch --copy main ai/c",
                     "git branch -c ai/copia"))
        self.fermati(("git branch -c ai/x main", "git branch -C ai/x sviluppo", "git branch -c sviluppo",
                      "git branch --copy ai/x heads/main"))

    def test_sposta_guarda_tutti_e_due(self):
        self.liberi(("git branch -m ai/x ai/y", "git branch -M ai/vecchio ai/nuovo"))
        self.fermati(("git branch -m ai/x sviluppo", "git branch -M main vecchio", "git branch --move sviluppo x",
                      "git branch -m main", "git branch -fm ai/x main"))


class TestInviiConAsterisco(Base):
    """Punto 2: asterisco e --prune liberi solo quando ogni destinazione resta sotto refs/heads/ai/."""

    def test_sotto_ai_passano(self):
        self.liberi(("git push origin 'refs/heads/ai/*:refs/heads/ai/*'", "git push origin 'refs/heads/ai/*'",
                     "git push --prune origin 'refs/heads/ai/*:refs/heads/ai/*'", "git push --prune origin ai/x",
                     "git push --prune origin ai/x:refs/heads/ai/y", "git push --prune origin ai/x ai/y",
                     "git push origin \"refs/heads/ai/*:refs/heads/ai/*\"",
                     "git push origin 'refs/heads/ai/*' && ls '*'"))

    def test_fuori_da_ai_fermi(self):
        self.fermati(("git push origin 'refs/heads/*:refs/heads/*'", "git push origin 'refs/heads/ai/*:refs/heads/*'",
                      "git push origin 'refs/heads/*'", "git push origin 'ai/*:ai/*'", "git push --prune origin",
                      "git push --prune origin ai/x sviluppo", "git push --prune origin ai/x:", "git push --prune origin :",
                      "git push --prune origin 'refs/heads/ai/*:refs/heads/AI/*'", "git push --pr origin",
                      "git push --prune origin HEAD", "git push origin 'refs/heads/ai/*:refs/heads/ai/*' main",
                      "git push --mirror origin 'refs/heads/ai/*'", "git push --all origin",
                      "git push origin 'refs/heads/ai/?:refs/heads/ai/?'", "git push origin 'refs/heads/ai/$X'"))


class TestAsteriscoSenzaApici(Base):
    """Giudizi della PR 979: senza apici l'asterisco lo allarga la shell prima di git, con i nomi dei file della
    cartella. Un file chiamato `refs/heads/ai/x:main` fa diventare l'invio `refs/heads/ai/x:main`: dritto in main.

    Rimedio prudente (giudizio bis): l'asterisco di un invio è libero solo nel caso stretto che chiede K71. Il comando
    è una riga sola, non ha nessun `#` e ogni `*` sta in una parola scritta tutta fra apici (`'refs/heads/ai/*'`).
    In ogni altro caso è fermo, con il motivo «scrivi il comando in chiaro»: niente conto degli apici, che i commenti
    possono ingannare."""

    NUDI = ("git push origin refs/heads/ai/*", "git push --prune origin refs/heads/ai/*",
            "git push origin refs/heads/ai/x*", "git push origin refs/heads/ai/*:refs/heads/ai/*",
            "git push --prune origin refs/heads/ai/*:refs/heads/ai/*", "git push origin \"refs/heads/ai/\"*",
            "git push origin 'refs/heads/ai/'*", "git push origin ai/x; git push origin refs/heads/ai/*",
            "ls *.txt; git push origin 'refs/heads/ai/*'", "sh -c \"git push origin refs/heads/ai/*\"",
            "C='git push origin refs/heads/ai/*'; $C", "git push origin 'refs/heads/ai/*' refs/heads/ai/*",
            # le quattro righe della tabella del giudizio bis: un apostrofo in un commento prima e uno dopo
            "# carico l'ultimo lavoro\ngit push origin refs/heads/ai/*\n# fatto, è l'ultimo",
            "git fetch # l'ultimo\ngit push origin refs/heads/ai/*\ngit status # com'è",
            "echo a #\"\ngit push origin refs/heads/ai/*\n#\"",
            "true # x'\ngit push origin refs/heads/ai/x*\ntrue # '")

    # fuori dal caso stretto anche l'asterisco tra apici è fermo: più righe, un `#`, apici a metà parola, `\\`,
    # un testo annidato (`sh -c`, `eval`)
    FUORI_DAL_CASO_STRETTO = (
        "git fetch\ngit push origin 'refs/heads/ai/*'", "git push origin 'refs/heads/ai/*'\n",
        "git push origin 'refs/heads/ai/*'\r", "git push origin 'refs/heads/ai/*' # nota",
        "git push origin 'refs/heads/ai/#*'", "echo a#b; git push origin 'refs/heads/ai/*'",
        "git push origin refs/heads/ai/\\*", "git push origin refs/heads/ai/'*'", "git push origin 'refs/heads/ai/'*''",
        "git push origin 'refs/heads/ai/*';", "git push origin x'refs/heads/ai/*'",
        "echo \\' 'refs/heads/ai/*' \\'; git push origin 'refs/heads/ai/*'",
        "echo 'a b' && git push origin 'refs/heads/ai/*'", "git push origin \"refs/heads/ai/*$X\"",
        "git push origin \"refs/heads/ai/*\\\"\"", "sh -c \"git push origin 'refs/heads/ai/*'\"",
        "eval \"git push origin 'refs/heads/ai/*'\"", "bash -c 'git push origin \"refs/heads/ai/*\"'")

    # gli stessi commenti che ingannano la lettura pulita nascondevano anche `$`, `?` e `{` (fermi solo da qui)
    COMMENTI_CON_ALTRI_PEZZI = ("# l'\nC=:main; git push origin ai/x$C\n# '", "# l'\ngit push origin ai/x$C\n# '",
                                "# l'\ngit push origin refs/heads/ai/x?main\n# '",
                                "# l'\ngit push origin refs/heads/ai/x[:]main\n# '",
                                "# l'\ngit push origin refs/heads/ai/x{:main,}\n# '",
                                "# l'\n(git push origin refs/heads/ai/*)\n# '",
                                "# l'\ngit -C . push origin refs/heads/ai/*\n# '",
                                "sh <<EOF\n# l'\ngit push origin refs/heads/ai/*\n# '\nEOF")

    def test_senza_apici_fermo_con_il_motivo_chiaro(self):
        for c in self.NUDI + self.COMMENTI_CON_ALTRI_PEZZI:
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CHIARO), c)

    def test_fuori_dal_caso_stretto_fermo(self):
        # quasi sempre con il motivo «scrivi il comando in chiaro»; due (`# nota` e `x'…'`) li ferma prima, come su
        # sviluppo, il motivo «mai pubblicare tutti i rami», perché `#` e `xrefs/…` non sono destinazioni sotto ai/
        self.fermati(self.FUORI_DAL_CASO_STRETTO)
        chiari = [c for c in self.FUORI_DAL_CASO_STRETTO if mp.decidi(c, "ai/x")[1] == mp.MOTIVO_CHIARO]
        self.assertEqual(len(chiari), len(self.FUORI_DAL_CASO_STRETTO) - 2)

    def test_il_caso_stretto_passa(self):
        self.liberi(("git push origin 'refs/heads/ai/*'", "git push origin \"refs/heads/ai/*\"",
                     "git push origin 'refs/heads/ai/*:refs/heads/ai/*'", "git push origin 'refs/heads/ai/x*'",
                     "git fetch && git push origin 'refs/heads/ai/*'", "git push origin 'refs/heads/ai/*' && ls '*'"))

    def test_finito_un_testo_annidato_si_torna_al_giudizio_di_prima(self):
        # dentro un testo annidato (`eval`, `sh -c`, `$(…)`) l'asterisco è sempre fermo; finito il testo annidato,
        # il comando di fuori torna libero. Se il `finally` di `_decidi` non rimettesse il valore di prima, l'invio
        # dopo resterebbe fermo
        self.liberi(("echo $(date) && git push origin 'refs/heads/ai/*'",))
        # giudizio ter: con un esecutore nel comando (`eval`, `sh -c`) la rete di sicurezza ferma l'invio nel dubbio
        self.fermati(("eval git push origin 'refs/heads/ai/*'", "eval true; eval git push origin 'refs/heads/ai/*'",
                      "eval true; git push origin 'refs/heads/ai/*'",
                      "sh -c true && git push origin 'refs/heads/ai/*'"))
        stato = {"variabili": {}, "annidati": [], "corpi": [], "prima": [], "ramo": "ai/x", "ramo_di": None,
                 "dove": {"git": False, "ganci": False}, "stella_nuda": False}
        self.assertIsNone(mp._decidi("true", stato, 1))
        self.assertIs(stato["stella_nuda"], False)
        self.assertEqual(mp._decidi("git push origin 'refs/heads/ai/*'", stato, 1), ("blocca", mp.MOTIVO_CHIARO))
        self.assertIs(stato["stella_nuda"], False)

    def test_un_testo_ricopiato_in_un_file_resta_fermo(self):
        # giudizio ter: `echo` e `printf` tolgono gli apici quando scrivono il file; la shell che lo legge (o `watch`,
        # che usa `sh -c`) allarga l'asterisco. Su `sviluppo` sono fermi, e lo restano
        self.fermati(("echo git push origin 'refs/heads/ai/*' > p.sh && sh p.sh",
                      "echo git push origin 'refs/heads/ai/*' > p.sh && bash p.sh",
                      "echo git push origin 'refs/heads/ai/*' > p.sh && zsh p.sh",
                      "echo git push origin 'refs/heads/ai/*' > p.sh && sh < p.sh",
                      "echo git push origin 'refs/heads/ai/*' >> p.sh && sh p.sh",
                      "echo git push origin 'refs/heads/ai/*' > p.sh; source p.sh",
                      "printf %s git\\ push\\ origin\\ 'refs/heads/ai/*' > p.sh && sh p.sh",
                      "watch git push origin 'refs/heads/ai/*'",
                      "watch -n 1 git push origin 'refs/heads/ai/*'",
                      "git push origin 'refs/heads/ai/*' && echo git push origin 'refs/heads/ai/*' > p.sh && sh p.sh",
                      "echo git push origin ai/x:main > p.sh && sh p.sh"))
        # il caso stretto di K71, senza nessun esecutore, passa ancora
        self.liberi(("git push origin 'refs/heads/ai/*'", "git push origin 'refs/heads/ai/*:refs/heads/ai/*'"))

    def test_due_punti_di_fila_non_sono_sotto_ai(self):
        # giudizio ter, nota 2: `..` esce dalla cartella `ai/`
        self.assertFalse(mp._sotto_ai("refs/heads/ai/*:refs/heads/ai/../main"))
        self.assertFalse(mp._sotto_ai("refs/heads/ai/../*"))
        self.assertTrue(mp._sotto_ai("refs/heads/ai/*:refs/heads/ai/*"))
        self.fermati(("git push origin 'refs/heads/ai/*:refs/heads/ai/../main'", "git push origin 'refs/heads/ai/../*'",
                      "git push --prune origin ai/x:ai/../main"))

    def test_asterisco_fermo_con_sinistra_vuota_o_cancella(self):
        # giudizio ter, nota 3: con la sinistra vuota o con `--delete`/`-d` l'asterisco resta fermo come su `sviluppo`
        self.fermati(("git push origin ':refs/heads/ai/*'", "git push --delete origin 'refs/heads/ai/*'",
                      "git push -d origin 'refs/heads/ai/*'", "git push origin --delete 'refs/heads/ai/*'",
                      "git push --del origin 'refs/heads/ai/x*'"))
        self.liberi(("git push --delete origin ai/x", "git push origin :ai/x"))

    def test_la_shell_allarga_l_asterisco_con_il_nome_del_file(self):
        # quello che il guardiano vuole evitare, visto davvero: la shell trasforma l'asterisco nel nome con i due
        # punti, e git lo leggerebbe «da ai/x verso main». Anche con gli apostrofi nei commenti (giudizio bis)
        with tempfile.TemporaryDirectory() as finta:
            os.makedirs(os.path.join(finta, "refs", "heads", "ai"))
            Path(finta, "refs", "heads", "ai", "x:main").write_text("")
            nudo = subprocess.run(["sh", "-c", "echo refs/heads/ai/*"], cwd=finta, capture_output=True, text=True)
            commenti = subprocess.run(["sh", "-c", "# carico l'ultimo lavoro\necho refs/heads/ai/*\n# è l'ultimo"],
                                      cwd=finta, capture_output=True, text=True)
            tra_apici = subprocess.run(["sh", "-c", "echo 'refs/heads/ai/*'"], cwd=finta, capture_output=True,
                                       text=True)
            self.assertEqual(nudo.stdout.strip(), "refs/heads/ai/x:main")
            self.assertEqual(commenti.stdout.strip(), "refs/heads/ai/x:main")
            self.assertEqual(tra_apici.stdout.strip(), "refs/heads/ai/*")
            for comando in ("git push origin refs/heads/ai/*",
                            "# carico l'ultimo lavoro\ngit push origin refs/heads/ai/*\n# è l'ultimo"):
                evento = {"tool_input": {"command": comando}, "cwd": finta}
                self.assertEqual(mp.da_evento(evento), ("blocca", mp.MOTIVO_CHIARO))

    def test_stella_libera(self):
        self.assertTrue(mp._stella_libera("git push origin 'refs/heads/ai/*' \"x*\""))
        self.assertTrue(mp._stella_libera("git status"))
        self.assertFalse(mp._stella_libera("git push origin refs/heads/ai/*"))
        self.assertFalse(mp._stella_libera("echo 'a' * \"b\""))
        self.assertFalse(mp._stella_libera("git push origin \\*"))
        self.assertFalse(mp._stella_libera("echo \"it's *\""))
        self.assertFalse(mp._stella_libera("# l'\ngit push origin 'refs/heads/ai/*'"))
        self.assertFalse(mp._stella_libera("git push origin 'refs/heads/ai/*' #"))
        self.assertFalse(mp._stella_libera(None))

    def test_stella_sicura_solo_senza_asterischi_nudi(self):
        self.assertTrue(mp._stella_sicura("refs/heads/ai/*", stella_nuda=False))
        self.assertFalse(mp._stella_sicura("refs/heads/ai/*", stella_nuda=True))
        self.assertFalse(mp._stella_sicura("refs/heads/ai/*"))


class TestFileSorvegliato(Base):
    """Punto 3: il file sorvegliato si riconosce dal nome intero dell'ultimo pezzo."""

    def test_nomi_simili_passano(self):
        self.liberi(("git log > /tmp/x/.git/config.txt", "git log > .git/config.json", "echo x > .git/config.bak",
                     "cat .git/config > /tmp/config.txt", "python3 -c \"open('.git/config.txt', 'w')\"",
                     "python3 -c \"print(open('/tmp/.git/config.json').read())\""))

    def test_il_file_vero_resta_fermo(self):
        self.fermati(("git log > .git/config", "echo x >> .git/config.worktree", "echo x > ~/.gitconfig",
                      "python3 -c \"open('.git/config', 'w')\"", "python3 -c \"open('.git/config.worktree', 'a')\"",
                      "cd .git && echo x > config"))


class TestMessaggi(Base):
    """Punto 4: il testo dopo -m, --message, -F di git commit e git tag non si giudica."""

    def test_i_messaggi_passano(self):
        self.liberi(("git commit -m 'scrivo > .git/config nel messaggio'", "git commit -am 'x > .git/config'",
                     "git commit --message='x > .git/config'", "git commit --message 'x >> .git/config'",
                     "git commit -m \"x > .git/config\"", "git tag -a v1 -m 'x > .git/config'",
                     "git tag -m 'x > ~/.gitconfig' v2", "git commit -F msg.txt", "git commit -qm 'x > .git/config'"))

    def test_le_scritture_vere_restano_ferme(self):
        self.fermati(("git commit -m x > .git/config", "git commit -m 'x' >> .git/config",
                      "git commit -m \"$(echo x > .git/config)\"", "git commit -m \"`echo x > .git/config`\"",
                      "git commit -m x; echo y > .git/config", "git tag -m x v1 > .git/config",
                      "git commit -mx>.git/config"))


class TestChiaviAperte(Base):
    """Punto 5: dentro le famiglie vietate si aprono solo push.autoSetupRemote e branch.<nome>.description."""

    def test_le_due_chiavi_passano(self):
        self.liberi(("git -c push.autoSetupRemote=true push origin ai/x", "git -c push.autosetupremote=true push -u origin ai/x",
                     "git config push.autoSetupRemote true", "git config --global push.autoSetupRemote true",
                     "git config set push.autoSetupRemote true", "git config branch.ai/x.description 'il mio lavoro'",
                     "git config --add branch.ai/x.description altro", "git -c branch.ai/x.description=x status"))

    def test_le_altre_restano_ferme(self):
        self.fermati(("git -c push.default=upstream push", "git -c push.autoSetupRemoteX=true push origin ai/x",
                      "git -c push.autoSetupRemote.x=true push", "git config push.default upstream",
                      "git config branch.ai/x.merge refs/heads/main", "git config branch.ai/x.remote origin",
                      "git config branch.ai/x.pushRemote origin", "git config branch.ai/x.description.x y",
                      "git config --rename-section branch.ai.description remote.origin",
                      "git config --rename-section branch.a.description branch.b.description",
                      "git config push.autoSetupRemote remote.origin.push", "git config branch.description x",
                      "git -c branch.ai/x.merge=refs/heads/main push"))


def _git(cartella, *argomenti):
    ambiente = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *argomenti], cwd=str(cartella), capture_output=True, text=True, check=False,
                          env=ambiente)


class TestGitVero(unittest.TestCase):
    """Su un archivio finto: quello che ora passa non tocca main e sviluppo, né sull'origine né nella copia."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        self.origine, self.lavoro = base / "o.git", base / "lavoro"
        _git(base, "init", "-q", "--bare", "-b", "riposo", str(self.origine))
        _git(base, "init", "-q", "-b", "main", str(self.lavoro))
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(self.lavoro, "config", chiave, valore)
        _git(self.lavoro, "remote", "add", "origin", str(self.origine))
        _git(self.lavoro, "commit", "-q", "--allow-empty", "-m", "primo")
        for ramo in ("main", "sviluppo", "riposo", "ai/vecchio"):
            _git(self.lavoro, "push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        _git(self.lavoro, "branch", "-q", "sviluppo")
        _git(self.lavoro, "checkout", "-q", "-b", "ai/x")
        _git(self.lavoro, "commit", "-q", "--allow-empty", "-m", "lavoro")

    def rami(self, cartella):
        uscita = _git(cartella, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads").stdout
        return dict(riga.split(" ") for riga in uscita.splitlines())

    def principali(self, cartella):
        rami = self.rami(cartella)
        return {r: rami.get(r) for r in ("refs/heads/main", "refs/heads/sviluppo")}

    def test_gli_invii_liberi_non_toccano_i_principali(self):
        for comando in ("git push origin 'refs/heads/ai/*:refs/heads/ai/*'", "git push --prune origin ai/x",
                        "git push --prune origin 'refs/heads/ai/*:refs/heads/ai/*'",
                        "git -c push.autoSetupRemote=true push origin ai/x"):
            with self.subTest(comando):
                self.assertIsNone(mp.decidi(comando, "ai/x"))
                prima = self.principali(self.origine)
                subprocess.run(comando, shell=True, cwd=str(self.lavoro), capture_output=True, text=True, check=False,
                               env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
                self.assertEqual(self.principali(self.origine), prima)
        self.assertIn("refs/heads/ai/x", self.rami(self.origine))  # gli invii sono andati davvero

    def test_i_rami_liberi_non_toccano_i_principali(self):
        prima = self.principali(self.lavoro)
        for comando in ("git branch -f ai/z main", "git branch -c main ai/copia", "git branch -C sviluppo ai/copia2",
                        "git config branch.ai/x.description prova"):
            with self.subTest(comando):
                self.assertIsNone(mp.decidi(comando, "ai/x"))
                self.assertEqual(_git(self.lavoro, *comando.split()[1:]).returncode, 0, comando)
                self.assertEqual(self.principali(self.lavoro), prima)
        self.assertIn("refs/heads/ai/copia", self.rami(self.lavoro))


if __name__ == "__main__":
    unittest.main()
