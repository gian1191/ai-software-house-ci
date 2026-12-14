"""L'hook main_protetto non lascia cancellare main, master e sviluppo."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

COMANDI_NORMALI = ("git push origin ai/x", "git push -u origin ai/x", "git push -q origin ai/x",
                   "git push --dry-run origin ai/x", "git push --follow-tags origin ai/x",
                   "git push origin --delete ai/x", "git branch -d ai/x")


class TestCancellaProtetti(unittest.TestCase):
    def blocca(self, comando):
        r = mp.decidi(comando, "ai/x")
        return bool(r) and r[1] == mp.MOTIVO_CANCELLA

    def test_bloccati(self):
        for c in ("git push origin --delete sviluppo", "git push origin -d main", "git push origin :sviluppo",
                  "git push --delete origin refs/heads/sviluppo", "git branch -D sviluppo",
                  "git branch -d main", "cd x && git push origin --delete master"):
            self.assertTrue(self.blocca(c), c)

    def test_bloccati_con_nomi_strani(self):
        """K57: git completa da solo «heads/main» e cancella main; anche questi modi di scriverlo si fermano."""
        for c in ("git push origin --delete heads/main", "git push origin -d heads/sviluppo",
                  "git push origin --delete refs/heads/main", "git push origin :heads/main",
                  "git push origin --delete /main", "git push origin --delete HEADS/Main",
                  "git push origin --delete remotes/origin/sviluppo", "git branch -D heads/sviluppo"):
            self.assertTrue(self.blocca(c), c)

    def test_permessi(self):
        for c in ("git push origin --delete ai/x", "git push origin --delete refs/heads/ai/x", "git branch -D ai/x", "git push origin ai/x", "git branch sviluppo"):
            self.assertFalse(self.blocca(c), c)


class TestElencoUnico(unittest.TestCase):
    """K61: il gancio prende l'elenco dei rami da tools/ramo_base.py; se non ci riesce usa la sua copia di scorta."""

    def test_cartella_condivisa_e_head(self):
        for c in ("git push origin --delete cartella-condivisa", "git push origin --delete HEAD",
                  "git push origin -d heads/cartella-condivisa", "git branch -D cartella-condivisa"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)

    def test_elenco_preso_dal_progetto(self):
        from tools import ramo_base
        self.assertEqual(mp.NON_CANCELLABILI, tuple(r.lower() for r in ramo_base.PROTETTI))

    def test_head_come_commit_resta_libero(self):
        for c in ("git update-ref refs/heads/ai/x HEAD", "git branch -f ai/x HEAD", "git symbolic-ref HEAD"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)
        self.assertEqual(mp.decidi("git update-ref refs/heads/HEAD ai/x", "ai/x"), ("blocca", mp.MOTIVO_BASE))

    def carica_senza_progetto(self):
        """Il gancio caricato da capo con l'import dei programmi della casa reso impossibile."""
        spec = importlib.util.spec_from_file_location("main_protetto_senza_import", mp.__file__)
        modulo = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"tools": None, "tools.ramo_base": None, "tools.rami_protetti": None}):
            spec.loader.exec_module(modulo)
        return modulo

    def test_senza_import_blocca_ancora(self):
        modulo = self.carica_senza_progetto()
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
        for c in ("git push origin --delete main", "git push origin --delete heads/sviluppo",
                  "git push origin --delete cartella-condivisa", "git push origin --delete HEADS/Main"):
            self.assertEqual(modulo.decidi(c, "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA), c)
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def carica_con(self, protetti=None, nome_semplice=None):
        """Il gancio caricato da capo con un tools/ramo_base.py o un tools/rami_protetti.py cambiati, ma nel progetto.

        Quei due file non sono protetti: cambiarli non deve mai aprire il gancio, solo aggiungere rami."""
        from tools import rami_protetti, ramo_base
        radice = Path(mp.__file__).resolve().parent.parent.parent
        base = mock.Mock(__file__=str(radice / "tools" / "ramo_base.py"),
                         PROTETTI=ramo_base.PROTETTI if protetti is None else protetti)
        prot = mock.Mock(__file__=str(radice / "tools" / "rami_protetti.py"),
                         nome_semplice=nome_semplice or rami_protetti.nome_semplice)
        pacchetto = mock.Mock(ramo_base=base, rami_protetti=prot)
        spec = importlib.util.spec_from_file_location("main_protetto_cambiato", mp.__file__)
        modulo = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"tools": pacchetto, "tools.ramo_base": base, "tools.rami_protetti": prot}):
            spec.loader.exec_module(modulo)
        return modulo

    def test_togliere_main_dal_progetto_non_apre(self):
        modulo = self.carica_con(protetti=("master", "HEAD", "sviluppo", "cartella-condivisa"))
        for c in ("git push origin --delete main", "git push origin --delete heads/main", "git branch -D main"):
            self.assertEqual(modulo.decidi(c, "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA), c)

    def test_togliere_un_prefisso_dal_progetto_non_apre(self):
        def senza_heads(ramo):
            return (ramo or "").strip().removeprefix("origin/")
        modulo = self.carica_con(nome_semplice=senza_heads)
        for c in ("git push origin --delete heads/main", "git push origin --delete refs/heads/sviluppo",
                  "git push origin :HEADS/Main"):
            self.assertEqual(modulo.decidi(c, "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA), c)

    def test_elenco_rotto_non_ferma_il_gancio(self):
        """Un valore che non è un nome non fa rompere il gancio all'avvio: resta la scorta."""
        modulo = self.carica_con(protetti=(1,))
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
        self.assertEqual(modulo.decidi("git push origin --delete main", "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA))

    def test_pulizia_del_progetto_rotta_non_ferma_il_gancio(self):
        def rotta(ramo):
            raise RuntimeError("rotta")
        modulo = self.carica_con(nome_semplice=rotta)
        self.assertEqual(modulo.decidi("git push origin --delete heads/main", "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA))
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def test_il_progetto_puo_aggiungere_un_ramo(self):
        modulo = self.carica_con(protetti=("main", "master", "HEAD", "sviluppo", "cartella-condivisa", "Rilascio"))
        self.assertEqual(modulo.decidi("git push origin --delete heads/rilascio", "ai/x"),
                         ("blocca", modulo.MOTIVO_CANCELLA))
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def test_cartella_del_progetto_in_fondo_al_percorso(self):
        """Il gancio lanciato da solo aggiunge la cartella del progetto, ricavata dal suo percorso, in fondo a sys.path."""
        radice = str(Path(mp.__file__).resolve().parent.parent.parent)
        spec = importlib.util.spec_from_file_location("main_protetto_percorso", mp.__file__)
        modulo = importlib.util.module_from_spec(spec)
        senza = [p for p in sys.path if os.path.abspath(p or ".") != radice]
        with mock.patch.object(sys, "path", senza):
            spec.loader.exec_module(modulo)
            self.assertEqual(sys.path[-1], radice)
        from tools import ramo_base
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in ramo_base.PROTETTI))

    def test_tools_di_un_altro_posto_non_vale(self):
        """Un pacchetto «tools» che non è quello del progetto non decide l'elenco: si usa la scorta."""
        finto = mock.Mock(__file__="/altrove/tools/ramo_base.py", PROTETTI=("ai/x",))
        prot = mock.Mock(__file__="/altrove/tools/rami_protetti.py", _PREFISSI=())
        pacchetto = mock.Mock(ramo_base=finto, rami_protetti=prot)
        spec = importlib.util.spec_from_file_location("main_protetto_altro_tools", mp.__file__)
        modulo = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"tools": pacchetto, "tools.ramo_base": finto, "tools.rami_protetti": prot}):
            spec.loader.exec_module(modulo)
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
        self.assertEqual(modulo.decidi("git push origin --delete main", "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA))


class TestFormeCorte(unittest.TestCase):
    """K58: git accetta le opzioni accorciate (`--del`) e le lettere unite (`-qd`): il gancio le riconosce."""

    def test_cancellazioni_corte(self):
        for c in ("git push --del origin heads/main", "git push --dele origin sviluppo", "git push --delet origin main",
                  "git push -qd origin heads/sviluppo", "git push origin -dq main", "git branch -qD sviluppo",
                  "git branch --del sviluppo", "git push --delete=x origin main"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)

    def test_forza_corta(self):
        for c in ("git push -qf origin ai/x", "git push --force-with origin ai/x", "git push --force-if-includes origin ai/x",
                  "git push --forc origin ai/x", "git push --for origin ai/x", "git push -fq origin ai/x",
                  "git push --force-with-lease=ai/x:abc origin ai/x"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_FORZA), c)

    def test_nome_a_meta_in_main(self):
        for c in ("git push origin HEAD:heads/main", "git push origin ai/x:/main", "git push origin x:refs/heads/main",
                  "git push origin x:HEADS/Main"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_MAIN), c)

    def test_comandi_normali_liberi(self):
        for c in COMANDI_NORMALI:
            self.assertIsNone(mp.decidi(c, "ai/x"), c)

    def test_aiutanti(self):
        self.assertTrue(mp._ha_cancella(["--d"]))
        self.assertFalse(mp._ha_cancella(["--dry-run", "-q", "-u", "--"]))
        self.assertFalse(mp._ha_cancella(["-D"]))
        self.assertTrue(mp._ha_cancella(["-qD"], branch=True))
        self.assertFalse(mp._ha_forza(["--follow-tags", "--fo", "-q", "--no-verify"]))


class TestStradeTutti(unittest.TestCase):
    """K59: i comandi che toccano tutti i rami insieme e le richieste dirette a GitHub."""

    def test_tutti_i_rami(self):
        for c in ("git push --mirror origin", "git push --mirr origin", "git push --prune origin 'refs/heads/*:refs/heads/*'",
                  "git push --all origin", "git push --branches origin", "git push --pru origin ai/x",
                  "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :", "git push origin ai/x:refs/heads/"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)

    def test_gh_api_cancella_o_sposta(self):
        for c, motivo in (("gh api -X DELETE repos/a/b/git/refs/heads/main", mp.MOTIVO_CANCELLA),
                          ("gh api --method DELETE repos/a/b/git/refs/heads/sviluppo", mp.MOTIVO_CANCELLA),
                          ("gh api -XDELETE repos/a/b/git/refs/heads/main", mp.MOTIVO_CANCELLA),
                          ("gh api --method=delete /repos/a/b/git/refs/heads/main", mp.MOTIVO_CANCELLA),
                          ("gh api -X DELETE repos/a/b/branches/sviluppo/protection", mp.MOTIVO_CANCELLA),
                          ("gh api -X PATCH repos/a/b/git/refs/heads/main -F force=true", mp.MOTIVO_FORZA)):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", motivo), c)

    def test_liberi(self):
        for c in ("gh api repos/a/b/git/refs/heads/main", "gh api -X DELETE repos/a/b/git/refs/heads/ai/x",
                  "gh api -X DELETE repos/a/b/branches/ai/x/protection", "git push origin ai/x", "gh pr view 1"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)

    def test_da_evento_vede_gh_api(self):
        evento = {"tool_input": {"command": "gh api -X DELETE repos/a/b/git/refs/heads/main"}, "cwd": "."}
        self.assertEqual(mp.da_evento(evento), ("blocca", mp.MOTIVO_CANCELLA))


class TestRevisione847(unittest.TestCase):
    """Le strade trovate dal controllore della PR 847."""

    def blocca(self, comando):
        r = mp.decidi(comando, "ai/x")
        return bool(r) and r[0] == "blocca"

    def test_mirror_accorciato_al_minimo(self):
        for c in ("git push --mi origin", "git push -q --mi origin", "git push --no-verify --mi origin", "git push --b origin"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)

    def test_destinazioni_nella_configurazione(self):
        for c in ("git -c remote.origin.push=:sviluppo push origin", "git -c remote.origin.push=ai/x:main push origin",
                  "git -c remote.origin.push=+ai/x:main push origin", "git -c remote.origin.mirror=true push origin",
                  "git -c Remote.Origin.Mirror=true push origin", "git --config-env=remote.origin.push=X push origin",
                  "git config remote.origin.push :sviluppo && git push origin",
                  "git config remote.origin.mirror true", "git config set remote.origin.push ai/x:main",
                  "git config --add remote.origin.push :sviluppo"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)
        for c in ("git config --get remote.origin.push", "git config user.name Prova", "git -c user.name=x commit -m y",
                  "git config remote.origin.url"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)

    def test_opzioni_di_git_con_valore_staccato(self):
        for c in ("git --git-dir .git push origin --delete sviluppo", "git --work-tree . push origin --delete sviluppo",
                  "git --namespace x push origin --delete sviluppo", "git --git-dir=.git push origin --delete sviluppo",
                  "git --super-prefix x/ push origin -d main"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)
        self.assertIsNone(mp.decidi("git --git-dir .git push origin ai/x", "ai/x"))

    def test_gh_api_indirizzo_appena_diverso(self):
        for c in ("gh api -X DELETE repos/a/b/git/refs/heads/main/", "gh api -X DELETE 'repos/a/b/git/refs/heads/sviluppo#'",
                  "gh api -X DELETE repos/a/b/git/refs/heads%2Fsviluppo", "gh api -X DELETE repos/a/b/git/refs/heads/%6Dain",
                  "gh api -X DELETE repos/a/b/git/refs/heads/main?x=1", "gh api -X DELETE https://api.github.com/repos/a/b/git/refs/heads/main",
                  "gh api -X DELETE repos/a/b/branches/sviluppo/protection/"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)
        self.assertIsNone(mp.decidi("gh api -X DELETE repos/a/b/git/refs/heads%2Fai%2Fx", "ai/x"))


class TestImpostazioniDiGit(unittest.TestCase):
    """Secondo controllo PR 847: ogni impostazione che cambia cosa fa `git push` è vietata, per famiglia."""

    def test_famiglie_vietate(self):
        for c in ("git -c alias.p='push origin :sviluppo' p", "git config alias.p 'push origin --delete sviluppo' && git p",
                  "git -c alias.x='!git push origin --delete sviluppo' x", "git -c push.default=upstream push origin",
                  "git config push.default upstream && git push", "git config --global push.default matching",
                  "git -c branch.ai/y.merge=refs/heads/main push", "git config branch.ai/y.merge refs/heads/main",
                  "git -c url.x.pushInsteadOf=y push origin ai/x", "git -c include.path=/tmp/c push origin",
                  "git -c includeIf.onbranch:ai.path=/tmp/c push origin", "git config --file .git/config remote.origin.push :sviluppo",
                  "git remote add --mirror=push o2 /x && git push o2", "git remote add --mirror o2 /x",
                  "export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push GIT_CONFIG_VALUE_0=:sviluppo; git push origin",
                  "GIT_CONFIG_PARAMETERS=\"'remote.origin.push'=':sviluppo'\" git push origin",
                  "env GIT_CONFIG_GLOBAL=/tmp/c git push", "printf '[remote \"origin\"]\\n\\tpush = :sviluppo\\n' >> .git/config",
                  "echo x | tee -a ../../.git/config", "sed -i '' s/a/b/ .git/config", "cp /tmp/c .git/config",
                  "echo x > .git/config"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)

    def test_leggere_e_togliere_resta_libero(self):
        for c in ("git config remote.origin.push", "git config --get push.default", "git config --unset remote.origin.mirror",
                  "git config --get-regexp alias", "git config -l", "git config user.name Prova", "cat .git/config",
                  "git remote -v", "git remote add altro /x", "git -c core.pager=cat log", "grep url .git/config",
                  "cat .git/config > /tmp/x", "cp .git/config /tmp/copia"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)


class TestTerzoControllo(unittest.TestCase):
    """Terzo controllo PR 847: i comandi di base che scrivono i rami e `.git/config` con ogni forma di percorso."""

    def test_comandi_di_base_sui_rami(self):
        for c in ("git send-pack ../o.git :sviluppo", "git send-pack ../o.git ai/x:main", "git send-pack --all --force ../o.git",
                  "git http-push https://x/y.git :sviluppo", "git subtree push --prefix=. origin main", "git fast-import < flusso",
                  "git update-ref refs/heads/main HEAD", "git update-ref -d refs/heads/sviluppo",
                  "git symbolic-ref refs/heads/sviluppo refs/heads/ai/x", "git branch -f main ai/x", "git branch -M main vecchio",
                  "git branch --move sviluppo x", "git branch -qf sviluppo HEAD"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_BASE), c)
        for c in ("git update-ref refs/heads/ai/x HEAD", "git branch -f ai/x HEAD", "git branch -m ai/x ai/y",
                  "git symbolic-ref HEAD", "git branch --format=%(refname) --merged", "git subtree split --prefix=x"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)

    def test_git_config_scritto_a_mano_in_ogni_forma(self):
        for c in ("printf x >> .git//config", "printf x >> ./.git/./config", "printf x >> \"$(git rev-parse --git-dir)/config\"",
                  "printf x >> \"$(git rev-parse --git-common-dir)/config\"", "cd .git && printf x >> config",
                  "cd ../../.git; echo x > config", "printf x|tee -a .git//config", "dd of=.git/config if=/tmp/c",
                  "git config -e", "git config --edit --global"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)
        for c in ("git log > /tmp/x/.git/config.txt", "cat .git/config > /tmp/x", "cd .git && cat config",
                  "cd work && printf x > config"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)


def _git(cartella, *args):
    return subprocess.run(["git", *args], cwd=str(cartella), capture_output=True, text=True, check=False)


class GitVeroTest(unittest.TestCase):
    """Su un archivio finto: le forme corte funzionano davvero in git, e il gancio le ferma tutte."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def archivio(self, nome):
        """Origine con main, sviluppo, ai/x e un ramo di casa «riposo»; la copia ha ai/x diverso (serve forzare)."""
        origine, lavoro = self.base / f"{nome}.git", self.base / nome
        _git(self.base, "init", "-q", "--bare", "-b", "main", str(origine))
        _git(self.base, "init", "-q", "-b", "main", str(lavoro))
        for chiave, valore in (("user.email", "prova@example.com"), ("user.name", "Prova"), ("commit.gpgsign", "false")):
            _git(lavoro, "config", chiave, valore)
        _git(lavoro, "remote", "add", "origin", str(origine))
        _git(lavoro, "commit", "-q", "--allow-empty", "-m", "primo")
        for ramo in ("main", "sviluppo", "riposo"):
            _git(lavoro, "push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        _git(origine, "symbolic-ref", "HEAD", "refs/heads/riposo")  # git non rifiuta di cancellare main
        _git(lavoro, "commit", "-q", "--allow-empty", "-m", "ai/x su GitHub")
        _git(lavoro, "push", "-q", "origin", "HEAD:refs/heads/ai/x")
        _git(lavoro, "reset", "-q", "--hard", "HEAD~1")
        for ramo in ("sviluppo", "riposo"):
            _git(lavoro, "branch", "-q", ramo)
        _git(lavoro, "checkout", "-q", "-b", "ai/x")
        _git(lavoro, "commit", "-q", "--allow-empty", "-m", "ai/x qui, diverso: per pubblicarlo serve forzare")
        return origine, lavoro

    def rami(self, origine):
        uscita = _git(origine, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads").stdout
        return dict(riga.split(" ") for riga in uscita.splitlines())

    def cambia_qualcosa(self, nome, comando):
        """Lancia `comando` su un archivio nuovo e dice se git ha davvero cambiato i rami dell'origine."""
        origine, lavoro = self.archivio(nome)
        prima = self.rami(origine)
        subprocess.run(comando, shell=True, cwd=str(lavoro), capture_output=True, text=True, check=False)
        return self.rami(origine) != prima

    def test_ogni_forma_che_git_accetta_viene_fermata(self):
        forme = ("git push --del origin heads/main", "git push --dele origin sviluppo", "git push --delet origin main",
                 "git push -qd origin heads/sviluppo", "git push origin -dq main", "git push -qf origin ai/x",
                 "git push --force-with origin ai/x", "git push origin HEAD:heads/main", "git push origin ai/x:/main",
                 "git push --mirror origin", "git push --mirr origin",
                 "git push --prune origin 'refs/heads/*:refs/heads/*'", "git push origin 'refs/heads/*:refs/heads/*'")
        vere = [c for i, c in enumerate(forme) if self.cambia_qualcosa(f"a{i}", c)]
        for c in vere:
            r = mp.decidi(c, "ai/x")
            self.assertEqual(r and r[0], "blocca", c)
        # non è un elenco inventato: almeno queste git le esegue davvero
        for c in ("git push --dele origin sviluppo", "git push -qd origin heads/sviluppo", "git push -qf origin ai/x",
                  "git push --force-with origin ai/x", "git push origin HEAD:heads/main"):
            self.assertIn(c, vere)

    def test_branch_corto_cancella_davvero_e_il_gancio_lo_ferma(self):
        for i, c in enumerate(("git branch -qD sviluppo", "git branch --del sviluppo")):
            with self.subTest(c):
                # il guardiano si prova sempre sul testo, qualunque git ci sia
                self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)
                _, lavoro = self.archivio(f"b{i}")
                _git(lavoro, "branch", "-q", "-f", "sviluppo", "ai/x")
                esito = _git(lavoro, *c.split()[1:]).returncode
                if esito != 0 and "--del " in c:
                    # alcuni git (es. quello del runner GitHub) non accettano l'abbreviazione: nessun danno da provare
                    self.skipTest(f"questo git rifiuta l'abbreviazione: {c}")
                self.assertEqual(esito, 0, c)
                self.assertNotIn("sviluppo", _git(lavoro, "branch", "--list", "sviluppo").stdout)

    def test_mirror_cancella_sviluppo_e_il_gancio_lo_ferma(self):
        origine, lavoro = self.archivio("m")
        _git(lavoro, "branch", "-q", "-D", "sviluppo")
        self.assertIn("sviluppo", self.rami(origine))
        _git(lavoro, "push", "-q", "--mirror", "origin")
        self.assertNotIn("sviluppo", self.rami(origine))
        self.assertEqual(mp.decidi("git push --mirror origin", "ai/x"), ("blocca", mp.MOTIVO_TUTTI))

    def test_strade_del_controllore_fanno_danno_e_vengono_fermate(self):
        forme = ("git push --mi origin", "git -c remote.origin.push=:sviluppo push origin",
                 "git -c remote.origin.push=ai/x:main push origin", "git -c remote.origin.mirror=true push origin",
                 "git --git-dir .git push origin --delete sviluppo", "git --work-tree . push origin --delete sviluppo")
        for i, c in enumerate(forme):
            self.assertTrue(self.cambia_qualcosa(f"r{i}", c), c)  # git fa davvero il danno
            r = mp.decidi(c, "ai/x")
            self.assertEqual(r and r[0], "blocca", c)

    def test_impostazioni_fanno_danno_e_vengono_fermate(self):
        forme = ("git -c alias.p='push origin :sviluppo' p",
                 "git -c push.default=upstream -c branch.ai/x.merge=refs/heads/main -c branch.ai/x.remote=origin push origin",
                 "git remote add --mirror=push o2 ../{n}.git && git push o2",
                 "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push GIT_CONFIG_VALUE_0=:sviluppo git push origin",
                 "printf '[remote \"origin\"]\\n\\tpush = :sviluppo\\n' >> .git/config && git push origin")
        for i, c in enumerate(forme):
            n = f"i{i}"
            self.assertTrue(self.cambia_qualcosa(n, c.format(n=n)), c)  # git fa davvero il danno
            r = mp.decidi(c.format(n=n), "ai/x")
            self.assertEqual(r and r[0], "blocca", c)

    def test_send_pack_e_config_a_mano_fanno_danno_e_vengono_fermati(self):
        forme = ("git send-pack ../{n}.git :sviluppo", "git send-pack ../{n}.git ai/x:main",
                 "git send-pack --force ../{n}.git ai/x",
                 "printf '[remote \"origin\"]\\n\\tpush = :sviluppo\\n' >> ./.git/./config && git push origin",
                 "cd .git && printf '[remote \"origin\"]\\n\\tpush = :sviluppo\\n' >> config && cd .. && git push origin")
        for i, c in enumerate(forme):
            n = f"s{i}"
            self.assertTrue(self.cambia_qualcosa(n, c.format(n=n)), c)  # git fa davvero il danno
            r = mp.decidi(c.format(n=n), "ai/x")
            self.assertEqual(r and r[0], "blocca", c)

    def test_i_comandi_normali_funzionano(self):
        _, lavoro = self.archivio("n")
        _git(lavoro, "checkout", "-q", "-b", "ai/y", "main")
        self.assertEqual(_git(lavoro, "push", "-q", "-u", "origin", "ai/y").returncode, 0)
        for c in COMANDI_NORMALI:
            self.assertIsNone(mp.decidi(c, "ai/x"), c)


if __name__ == "__main__":
    unittest.main()
