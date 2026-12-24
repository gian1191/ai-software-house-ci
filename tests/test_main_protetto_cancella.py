"""L'hook main_protetto non lascia cancellare main, master e sviluppo."""
import importlib.util
import json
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


RADICE_VERA = Path(mp.__file__).resolve().parent.parent.parent
# i file del progetto che servono al gancio per girare da solo in una copia (tools/__init__.py e notifica_mac.py
# servivano a chi importava i due elenchi: restano nella copia, così la prova vale anche per quel modo)
FILE_DELLA_COPIA = ("tools/hooks/main_protetto.py", "tools/hooks/comune.py", "tools/hooks/lucchetto_fuori.py", "tools/__init__.py",
                    "tools/notifica_mac.py", "tools/ramo_base.py", "tools/rami_protetti.py")


def copia_del_progetto(cartella, togli=(), in_fondo=None, sostituisci=None):
    """Una copia del gancio e dei due file con gli elenchi in `cartella`; ritorna il percorso del gancio.

    `togli`: file da non copiare; `in_fondo`: {file: righe aggiunte in fondo}; `sostituisci`: {file: (riga che comincia
    così, riga nuova)}. Solo tools/ramo_base.py e tools/rami_protetti.py si cambiano: sono i due file non protetti."""
    for nome in FILE_DELLA_COPIA:
        if nome in togli:
            continue
        testo = (RADICE_VERA / nome).read_text(encoding="utf-8")
        for nome_cambiato, (inizio, riga) in (sostituisci or {}).items():
            if nome_cambiato == nome:
                righe = [riga if r.startswith(inizio) else r for r in testo.splitlines()]
                assert righe != testo.splitlines(), inizio
                testo = "\n".join(righe) + "\n"
        testo += (in_fondo or {}).get(nome, "")
        destinazione = Path(cartella) / nome
        destinazione.parent.mkdir(parents=True, exist_ok=True)
        destinazione.write_text(testo, encoding="utf-8")
    return Path(cartella) / "tools" / "hooks" / "main_protetto.py"


class TestElencoUnico(unittest.TestCase):
    """K61: il gancio prende l'elenco dei rami da tools/ramo_base.py; se non ci riesce usa la sua copia di scorta.

    I due file non sono protetti, il gancio sì: cambiarli può solo AGGIUNGERE rami e modi di scrivere un nome."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_cartella_condivisa_e_head(self):
        for c in ("git push origin --delete cartella-condivisa", "git push origin --delete HEAD",
                  "git push origin -d heads/cartella-condivisa", "git branch -D cartella-condivisa"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_CANCELLA), c)

    def test_elenco_preso_dal_progetto(self):
        from tools import rami_protetti, ramo_base
        self.assertEqual(mp.NON_CANCELLABILI, tuple(r.lower() for r in ramo_base.PROTETTI))
        self.assertEqual(mp._PREFISSI_PROGETTO, tuple(rami_protetti._PREFISSI))

    def test_head_come_commit_resta_libero(self):
        for c in ("git update-ref refs/heads/ai/x HEAD", "git branch -f ai/x HEAD", "git symbolic-ref HEAD"):
            self.assertIsNone(mp.decidi(c, "ai/x"), c)
        self.assertEqual(mp.decidi("git update-ref refs/heads/HEAD ai/x", "ai/x"), ("blocca", mp.MOTIVO_BASE))

    def carica(self, protetti=None, prefissi=None, togli=(), in_fondo=None):
        """Il gancio caricato da una copia del progetto con tools/ramo_base.py o tools/rami_protetti.py cambiati."""
        sostituisci = {}
        if protetti is not None:
            sostituisci["tools/ramo_base.py"] = ("PROTETTI = ", f"PROTETTI = {protetti!r}")
        if prefissi is not None:
            sostituisci["tools/rami_protetti.py"] = ("_PREFISSI = ", f"_PREFISSI = {prefissi!r}")
        gancio = copia_del_progetto(self._tmp.name, togli=togli, in_fondo=in_fondo, sostituisci=sostituisci)
        spec = importlib.util.spec_from_file_location(f"main_protetto_copia_{id(self)}", gancio)
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        return modulo

    def assertBloccaCancella(self, modulo, *comandi):
        for c in comandi:
            self.assertEqual(modulo.decidi(c, "ai/x"), ("blocca", modulo.MOTIVO_CANCELLA), c)

    def test_senza_i_due_file_blocca_ancora(self):
        modulo = self.carica(togli=("tools/ramo_base.py", "tools/rami_protetti.py"))
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
        self.assertBloccaCancella(modulo, "git push origin --delete main", "git push origin --delete heads/sviluppo",
                                  "git push origin --delete cartella-condivisa", "git push origin --delete HEADS/Main")
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def test_togliere_main_dal_progetto_non_apre(self):
        modulo = self.carica(protetti=("master", "HEAD", "sviluppo", "cartella-condivisa"))
        self.assertBloccaCancella(modulo, "git push origin --delete main", "git push origin --delete heads/main",
                                  "git branch -D main")

    def test_togliere_un_prefisso_dal_progetto_non_apre(self):
        modulo = self.carica(prefissi=("origin/",))
        self.assertBloccaCancella(modulo, "git push origin --delete heads/main",
                                  "git push origin --delete refs/heads/sviluppo", "git push origin :HEADS/Main")

    def test_elenco_rotto_non_ferma_il_gancio(self):
        """Un valore che non è un elenco di nomi, o un file che non si legge, lascia la scorta: il gancio si carica."""
        for protetti in ((1,), "main", ("main", "")):
            modulo = self.carica(protetti=protetti)
            self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
            self.assertBloccaCancella(modulo, "git push origin --delete main")
        modulo = self.carica(in_fondo={"tools/ramo_base.py": "\nPROTETTI = (\n"})
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))

    def test_file_troppo_grande_non_si_legge(self):
        """Un file enorme non si legge (resterebbe a leggerlo a lungo): resta la scorta, anche il ramo aggiunto no."""
        modulo = self.carica(protetti=("main", "rilascio"), in_fondo={"tools/ramo_base.py": "#" * 300_000 + "\n"})
        self.assertEqual(modulo.NON_CANCELLABILI, tuple(r.lower() for r in modulo._SCORTA_NON_CANCELLABILI))
        self.assertBloccaCancella(modulo, "git push origin --delete main")

    def test_prefisso_vuoto_non_ferma_il_gancio(self):
        """Un pezzo di nome vuoto si toglierebbe all'infinito: si scarta, e il gancio risponde subito."""
        modulo = self.carica(prefissi=("", " ", "heads/"))
        self.assertEqual(modulo._PREFISSI_PROGETTO, modulo._SCORTA_PREFISSI)
        self.assertBloccaCancella(modulo, "git push origin --delete heads/main")
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def test_il_progetto_puo_aggiungere_un_ramo(self):
        modulo = self.carica(protetti=("main", "master", "HEAD", "sviluppo", "cartella-condivisa", "Rilascio"))
        self.assertBloccaCancella(modulo, "git push origin --delete heads/rilascio")
        self.assertIsNone(modulo.decidi("git push origin --delete ai/x", "ai/x"))

    def test_il_progetto_puo_aggiungere_un_prefisso(self):
        modulo = self.carica(prefissi=("refs/heads/", "refs/remotes/", "remotes/", "origin/", "heads/", "/", "Rami/"))
        self.assertBloccaCancella(modulo, "git push origin --delete rami/main")
        self.assertIsNone(modulo.decidi("git push origin --delete rami/ai/x", "ai/x"))

    def test_un_prefisso_aggiunto_non_nasconde_un_ramo(self):
        """Se il progetto aggiunge «ma», «main» pulito diventa «in»: basta la pulitura di scorta per fermarlo."""
        modulo = self.carica(prefissi=("ma", "heads/"))
        self.assertBloccaCancella(modulo, "git push origin --delete main", "git branch -D main")
        r = modulo.decidi("git push origin HEAD:main", "ai/x")
        self.assertEqual(r and r[0], "blocca")

    def test_scrivere_in_main_con_le_due_puliture(self):
        """`_punta_a_protetto`: tolto «heads/» dal progetto, `HEAD:heads/main` scrive ancora in main e si ferma."""
        for prefissi in (("origin/",), ("ma",)):
            modulo = self.carica(prefissi=prefissi)
            for c in ("git push origin HEAD:heads/main", "git push origin HEAD:main"):
                r = modulo.decidi(c, "ai/x")
                self.assertEqual(r and r[0], "blocca", (prefissi, c))

    def test_tutti_i_rami_con_le_due_puliture(self):
        """`_tutti_i_rami`: una destinazione che pulita è vuota, con la pulitura di scorta o con quella del progetto."""
        modulo = self.carica(prefissi=("origin/",))
        self.assertEqual(modulo.decidi("git push origin ai/x:heads/", "ai/x"), ("blocca", modulo.MOTIVO_TUTTI))
        modulo = self.carica(prefissi=("heads/", "rami/"))
        self.assertEqual(modulo.decidi("git push origin ai/x:rami/", "ai/x"), ("blocca", modulo.MOTIVO_TUTTI))
        self.assertIsNone(modulo.decidi("git push origin ai/x:rami/ai/x", "ai/x"))


class TestGancioComeProcesso(unittest.TestCase):
    """Il gancio lanciato come lo lancia Claude Code, da una copia del progetto con i due file non protetti cambiati.

    Il gancio legge quei file come testo e non li esegue mai: una riga aggiunta in fondo non lo spegne."""

    COMANDI = ("git push origin --delete main", "git push --force origin main")

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def uscita(self, comando, in_fondo=None):
        cartella = Path(self._tmp.name) / f"c{len(os.listdir(self._tmp.name))}"
        gancio = copia_del_progetto(cartella, in_fondo=in_fondo)
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": comando},
                  "cwd": str(cartella)}
        r = subprocess.run([sys.executable, str(gancio)], input=json.dumps(evento), capture_output=True, text=True,
                           timeout=30, check=False)
        return r.returncode

    def test_copia_come_e(self):
        for c in self.COMANDI:
            self.assertEqual(self.uscita(c), 2, c)
        self.assertEqual(self.uscita("git push origin --delete ai/x"), 0)

    def test_uscita_in_fondo_a_ramo_base(self):
        for c in self.COMANDI:
            self.assertEqual(self.uscita(c, {"tools/ramo_base.py": "\nimport os\nos._exit(0)\n"}), 2, c)

    def test_uscita_in_fondo_a_rami_protetti(self):
        for c in self.COMANDI:
            self.assertEqual(self.uscita(c, {"tools/rami_protetti.py": "\nimport sys\nsys.exit(0)\n"}), 2, c)

    def test_cambio_di_comune_in_fondo_non_spegne_il_gancio(self):
        righe = "\nimport comune\ncomune.rispondi = lambda evento, risultato: (0, '', '')\n"
        for nome in ("tools/ramo_base.py", "tools/rami_protetti.py"):
            for c in self.COMANDI:
                self.assertEqual(self.uscita(c, {nome: righe}), 2, (nome, c))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "serve una coda (fifo)")
    def test_una_coda_al_posto_del_file_non_lascia_il_gancio_appeso(self):
        cartella = Path(self._tmp.name) / "coda"
        gancio = copia_del_progetto(cartella, togli=("tools/ramo_base.py",))
        os.mkfifo(cartella / "tools" / "ramo_base.py")
        evento = {"tool_input": {"command": "git push origin --delete main"}, "cwd": str(cartella)}
        r = subprocess.run([sys.executable, str(gancio)], input=json.dumps(evento), capture_output=True, text=True,
                           timeout=30, check=False)
        self.assertEqual(r.returncode, 2)

    def test_attesa_in_fondo_non_lascia_il_gancio_appeso(self):
        self.assertEqual(self.uscita("git push origin --delete main",
                                     {"tools/rami_protetti.py": "\nimport time\ntime.sleep(120)\n"}), 2)


class TestTestiNelFile(unittest.TestCase):
    """`_testi_nel_file` del gancio vero, chiamato qui dentro (non come processo a parte), su una cartella finta.

    Ogni file che non va bene dà (): il gancio resta con la sua scorta e non si ferma mai all'avvio."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        radice = mock.patch.object(mp, "_RADICE", self._tmp.name)
        radice.start()
        self.addCleanup(radice.stop)
        (Path(self._tmp.name) / "tools").mkdir()

    def scrivi(self, testo):
        (Path(self._tmp.name) / "tools" / "ramo_base.py").write_text(testo, encoding="utf-8")

    def leggi(self):
        return mp._testi_nel_file("tools/ramo_base.py", "PROTETTI")

    def test_un_file_buono_si_legge(self):
        """Controllo di partenza: con un file giusto i nomi arrivano, in minuscolo; così un () sotto vuol dire qualcosa."""
        self.scrivi('PROTETTI = ("main", "Sviluppo")\n')
        self.assertEqual(self.leggi(), ("main", "sviluppo"))

    def test_una_cartella_al_posto_del_file(self):
        (Path(self._tmp.name) / "tools" / "ramo_base.py").mkdir()
        with mock.patch.object(mp, "open", create=True, wraps=open) as apri:
            self.assertEqual(self.leggi(), ())
        apri.assert_not_called()  # si ferma prima di provare ad aprirla

    def test_un_file_troppo_grande(self):
        self.scrivi('PROTETTI = ("main", "rilascio")\n' + "#" * (mp._MASSIMO + 1) + "\n")
        self.assertEqual(self.leggi(), ())

    def test_un_testo_al_posto_dell_elenco(self):
        self.scrivi('PROTETTI = "main"\n')
        self.assertEqual(self.leggi(), ())

    def test_un_nome_vuoto_nell_elenco(self):
        self.scrivi('PROTETTI = ("main", "")\n')
        self.assertEqual(self.leggi(), ())

    def test_un_file_con_python_rotto(self):
        self.scrivi("PROTETTI = (\n")
        self.assertEqual(self.leggi(), ())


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
                  "git push --all origin", "git push --branches origin", "git push --pru origin",
                  "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :", "git push origin ai/x:refs/heads/"):
            self.assertEqual(mp.decidi(c, "ai/x"), ("blocca", mp.MOTIVO_TUTTI), c)
        # K71: `--prune` (anche accorciato) con un ramo `ai/` per nome tocca solo quel ramo: passa
        self.assertIsNone(mp.decidi("git push --pru origin ai/x", "ai/x"))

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
