"""Ordine G74h: la casa lavora con git su un progetto, e nessun programma scritto nella configurazione del progetto parte.

Git vero, in cartelle provvisorie, mai la rete vera. Il programma «del progetto» è innocuo: lascia un segno se parte. Ogni
caso ha la controprova: lo stesso gesto con git semplice il segno lo lascia, se no la prova sarebbe verde per caso.
"""
import contextlib
import errno
import functools
import hashlib
import io
import itertools
import os
import re
import shutil
import socket
import subprocess
import threading
from pathlib import Path
from unittest import mock

from tests.senza_pulizie_di_git import FOGLIO
from tests.test_git_annidato import Cantiere, _git, _premessa_possibile
from tests.test_shell_prove import RADICE
from tools import (archivio_lavoro, controlli_qui, doc_obbligatoria, file_vietati, land_checks, project_config, pulizia_sessioni_archivia,
                   ricrea_cartella_lavoro, sintassi_rotta, sovrapposizioni, tetto_runs, unisci_base, visual_office, workspace)

# nome del caso → le voci del progetto («SPIA» è il programma) e il gesto della casa
CASI = {
    "aggancio": ({"hook.a=b.command": "SPIA", "hook.a=b.event": "pre-commit"}, "salva"),
    "filtro che pulisce": ({"filter.f.clean": "SPIA"}, "differenze"),
    "filtro che sporca": ({"filter.f.smudge": "SPIA"}, "rimetti"),
    "filtro che resta acceso": ({"filter.f.process": "SPIA", "filter.f.required": "false"}, "differenze"),
    "differenze, programma di fuori": ({"diff.external": "SPIA"}, "differenze"),
    "differenze, per tipo di file": ({"diff.f.command": "SPIA"}, "differenze"),
    "differenze, lette da un programma": ({"diff.f.textconv": "SPIA"}, "storia"),
    "differenze, di un salvataggio": ({"diff.f.textconv": "SPIA"}, "mostra"),
    "unione": ({"merge.f.driver": "SPIA"}, "unisci"),
    "ssh": ({"core.sshCommand": "SPIA", "remote.origin.url": "ssh://x.invalid/p"}, "chiedi"),
    "strada git": ({"core.gitProxy": "SPIA", "remote.origin.url": "git://127.0.0.1:1/p"}, "chiedi"),
    "programma dall'altra parte": ({"remote.origin.uploadpack": "SPIA"}, "chiedi"),
    "programma dall'altra parte, scaricando pezzi mancanti": (
        {"remote.origin.uploadpack": "SPIA", "remote.origin.promisor": "true", "extensions.partialClone": "origin"}, "pezzo"),
    "indirizzo che è un programma": ({"remote.origin.url": "ext::SPIA", "protocol.ext.allow": "always"}, "chiedi"),
    "indirizzo riscritto": ({"url.ext::SPIA .insteadOf": "https://x.invalid/", "protocol.ext.allow": "always",
                             "remote.origin.url": "https://x.invalid/p"}, "chiedi"),
    "chi sa le chiavi": ({"credential.helper": "!SPIA"}, "chiave"),
    "chi sa le chiavi di un sito": ({"credential.https://x.invalid.helper": "!SPIA"}, "chiave"),
    "chi chiede la chiave": ({"core.askPass": "SPIA"}, "chiave"),
    "firma": ({"commit.gpgSign": "true", "gpg.program": "SPIA"}, "salva"),
    "firma openpgp": ({"commit.gpgSign": "true", "gpg.openpgp.program": "SPIA"}, "salva"),
    "firma x509": ({"commit.gpgSign": "true", "gpg.format": "x509", "gpg.x509.program": "SPIA"}, "salva"),
    "firma ssh": ({"commit.gpgSign": "true", "gpg.format": "ssh", "user.signingKey": "x", "gpg.ssh.program": "SPIA"}, "salva"),
    "chiave per la firma": ({"commit.gpgSign": "true", "gpg.format": "ssh", "gpg.ssh.defaultKeyCommand": "SPIA"}, "salva"),
    "editor": ({"core.editor": "SPIA"}, "messaggio"),
    "editor dell'elenco": ({"sequence.editor": "SPIA"}, "riordina"),
    "depositi vicini": ({"core.alternateRefsCommand": "SPIA"}, "scarica"),
    "pulizia": ({"gc.recentObjectsHook": "SPIA", "gc.auto": "1", "gc.pruneExpire": "now", "gc.autoDetach": "false"}, "pulisci"),
}
# I gesti che leggono soltanto: nel cloud la guardia di Claude spegne i programmi anche a git semplice, e la controprova non si può fare.
GESTI_CHE_LEGGONO = ("differenze", "storia", "mostra", "pezzo")
# In git un nome può anche essere vuoto: «[filter ""]». I file lo chiedono con «filter=», senza niente dopo.
SENZA_NOME = {
    "aggancio": ({"hook..command": "SPIA", "hook..event": "pre-commit"}, "salva"),
    "filtro che pulisce": ({"filter..clean": "SPIA"}, "differenze"),
    "filtro che sporca": ({"filter..smudge": "SPIA"}, "rimetti"),
    "unione": ({"merge..driver": "SPIA"}, "unisci"),
    "chi sa le chiavi": ({"credential..helper": "!SPIA"}, "chiave"),
}
# Le altre voci del manuale di git che hanno il nome di un programma, e perché qui non servono coperte.
CHIUSE_PER_TUTTI = """core.fsmonitor core.hookspath core.pager diff.external diff.x.command diff.x.textconv remote.x.vcs"""
NON_FANNO_PARTIRE = """advice.waitingforeditor alias.x.command color.pager column.clean http.proxy include.path includeif.x.path
    remote.x.proxy rerere.autoupdate diff.x.cachetextconv remote.x.skipdefaultupdate"""  # un colore, un sì o un no, un indirizzo; un alias non copre mai un comando vero
CON_UN_COMANDO_CHE_LA_CASA_NON_USA = """browser.x.cmd difftool.x.cmd guitool.x.cmd help.browser imap.tunnel instaweb.browser
    instaweb.httpd interactive.difffilter man.x.cmd mergetool.x.cmd sendemail.cccmd sendemail.headercmd sendemail.tocmd
    submodule.x.update tar.x.command trailer.x.cmd trailer.x.command uploadpack.packobjectshook web.browser"""


class ConUnaSpia(Cantiere):
    """Il cantiere di B86 con un deposito di origine, attributi per tutti i file e programmi di sistema finti."""

    def setUp(self):
        super().setUp()
        self.sistema = self.base / "SISTEMA.txt"  # qui scrive chi viene chiamato al posto della spia
        finti = self.base / "bin"
        finti.mkdir()
        for nome in ("ssh", "gpg", "gpgsm", "ssh-keygen"):
            (finti / nome).write_text(f"#!/bin/sh\necho {nome} >> '{self.sistema}'\nexit 1\n", encoding="utf-8")
            (finti / nome).chmod(0o755)
        puliti = {nome: valore for nome, valore in os.environ.items() if not nome.startswith(("GIT_", "SSH_ASKPASS"))}
        ambiente = mock.patch.dict(os.environ, {**puliti, "PATH": f"{finti}{os.pathsep}{os.environ['PATH']}", "GIT_TERMINAL_PROMPT": "0",
                                                "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **FOGLIO}, clear=True)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        (self.progetto / ".git/info").mkdir(exist_ok=True)
        (self.progetto / ".git/info/attributes").write_text("* filter=f diff=f merge=f\n", encoding="utf-8")
        (self.lavoro / "a.py").write_text("x = 2\n", encoding="utf-8")
        _git(self.lavoro, "commit", "-qam", "due")
        self.due = _git(self.lavoro, "rev-parse", "HEAD").strip()
        self.contati = itertools.count()
        self.origine = self.base / "origine.git"
        _git(self.base, "clone", "-q", "--bare", str(self.progetto), str(self.origine))
        _git(self.progetto, "remote", "add", "origin", str(self.origine))
        _git(self.progetto, "fetch", "-q", "origin")

    def voce(self, nome: str, valore: str, foglio: str = ".git/config") -> None:
        _git(self.progetto, "config", "-f", foglio, *(testo.replace("SPIA", str(self.attrezzo)) for testo in (nome, valore)))

    def casa(self, *args: str, cartella: Path | None = None, **opzioni) -> subprocess.CompletedProcess:
        return workspace.lancia_git(cartella or self.lavoro, *args, text=True, **opzioni)

    @staticmethod
    def semplice(cartella: Path, *args: str, **opzioni) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cartella, capture_output=True,
                              text=True, check=False, **opzioni)

    def partita(self) -> bool:
        partita = self.spia.exists()
        self.spia.unlink(missing_ok=True)
        return partita

    # I gesti: `come` è la casa o git semplice
    def salva_(self, come):
        (self.lavoro / "nuovo.txt").write_text(f"{next(self.contati)}\n", encoding="utf-8")
        come(self.lavoro, "add", "nuovo.txt")
        come(self.lavoro, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "x")

    def differenze(self, come):
        (self.lavoro / "a.py").write_text("x = 3\n", encoding="utf-8")
        come(self.lavoro, "diff")

    def rimetti(self, come):
        (self.lavoro / "a.py").unlink(missing_ok=True)
        come(self.lavoro, "checkout", "HEAD", "--", "a.py")

    def storia(self, come):
        come(self.lavoro, "log", "-p", "-1", "ai-house/s1")

    def mostra(self, come):
        come(self.lavoro, "show", "ai-house/s1")

    def unisci(self, come):
        altro = _git(self.progetto, "commit-tree", "-p", self.partenza, "-m", "altro", self.albero("x = 4\n")).strip()
        come(self.lavoro, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "--no-commit", altro)
        self.semplice(self.lavoro, "merge", "--abort")

    def albero(self, testo: str) -> str:
        blob = subprocess.run(["git", "hash-object", "-w", "--stdin", "--no-filters"], cwd=self.progetto, input=testo,
                              capture_output=True, text=True, check=True).stdout.strip()
        return subprocess.run(["git", "mktree"], cwd=self.progetto, input=f"100644 blob {blob}\ta.py\n",
                              capture_output=True, text=True, check=True).stdout.strip()

    def chiedi(self, come):
        come(self.progetto, "ls-remote", "origin")

    def chiave(self, come):
        come(self.lavoro, "credential", "fill", input="protocol=https\nhost=x.invalid\n\n")

    def messaggio(self, come):
        come(self.lavoro, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty")

    def riordina(self, come):
        come(self.lavoro, "-c", "user.name=t", "-c", "user.email=t@t", "rebase", "-i", self.partenza)
        self.semplice(self.lavoro, "rebase", "--abort")

    def pezzo(self, come):
        """Un file che manca nel deposito: git da solo va a prenderlo dall'origine."""
        blob = _git(self.progetto, "rev-parse", "main:a.py").strip()
        pezzo = self.progetto / ".git/objects" / blob[:2] / blob[2:]
        via = pezzo.rename(self.base / "pezzo")
        come(self.progetto, "cat-file", "-p", blob)
        via.replace(pezzo)

    def scarica(self, come):
        vicino = self.base / "vicino.git"
        if not vicino.exists():
            _git(self.base, "clone", "-q", "--bare", str(self.progetto), str(vicino))
            (self.progetto / ".git/objects/info/alternates").write_text(f"{vicino}/objects\n", encoding="utf-8")
        nome = f"nuovo-{next(self.contati)}"
        nuovo = _git(self.origine, "commit-tree", "-p", "main", "-m", nome, "main^{tree}").strip()
        _git(self.origine, "update-ref", f"refs/heads/{nome}", nuovo)
        come(self.progetto, "fetch", "origin", "+refs/heads/*:refs/remotes/origin/*")

    def pulisci(self, come):
        numeri = (str(n) for n in range(5000) if hashlib.sha1(f"blob {len(str(n))}\0{n}".encode()).hexdigest().startswith("17"))
        for _, numero in zip(range(4), numeri, strict=False):  # git conta i pezzi sciolti guardando solo la cartella «17»
            subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.progetto, input=numero, capture_output=True, text=True, check=True)
        come(self.progetto, "gc", "--auto")

    def fai(self, gesto: str, come) -> None:
        getattr(self, {"salva": "salva_"}.get(gesto, gesto))(come)


class NienteParteTest(ConUnaSpia):
    def test_nessun_programma_del_progetto_parte(self):
        self.non_parte(CASI)

    def test_nemmeno_se_la_voce_non_ha_un_nome(self):
        (self.progetto / ".git/info/attributes").write_text("* filter= merge=\n", encoding="utf-8")
        self.non_parte(SENZA_NOME)
        modelli = [modello for modello, _ in workspace.VOCI_SPENTE] + [workspace.CHI_SA_LE_CHIAVI, workspace.PROGRAMMA_LONTANO, workspace.RICHIAMO]
        for nome in ("hook.x.command", "filter.x.clean", "merge.x.driver", "credential.x.helper", "remote.x.uploadpack", "includeif.x.path"):
            with self.subTest(nome):
                self.assertTrue(any(modello.fullmatch(nome) and modello.fullmatch(nome.replace(".x.", "..")) for modello in modelli))

    def non_parte(self, casi: dict) -> None:
        for nome, (voci, gesto) in casi.items():
            with self.subTest(nome):
                foglio = self.progetto / ".git/config"
                prima = foglio.read_bytes()
                try:
                    for voce, valore in voci.items():
                        self.voce(voce, valore)
                    self.fai(gesto, lambda cartella, *args, **altro: self.casa(*args, cartella=cartella, **altro))
                    self.assertFalse(self.partita(), "un programma del progetto è partito")
                    if gesto in GESTI_CHE_LEGGONO:
                        _premessa_possibile(self, "filtro")
                    self.fai(gesto, self.semplice)
                    if nome != "aggancio" or self.conosce_gli_agganci_nella_configurazione():
                        self.assertTrue(self.partita(), "la controprova: con git semplice deve partire")
                finally:  # anche se il caso è rosso o saltato: se no il programma resta acceso e fa rossi i casi dopo
                    foglio.write_bytes(prima)
                    self.semplice(self.lavoro, "reset", "-q", "--hard", self.due)

    def conosce_gli_agganci_nella_configurazione(self) -> bool:
        return "hook.<friendly-name>.command" in _git(self.progetto, "help", "--config")

    def test_il_nome_di_un_aggancio_basta_anche_con_un_git_che_non_li_conosce(self):
        """Il git del Mac può essere più nuovo di quello di chi lancia le prove: si guarda che cosa la casa dice a git."""
        self.voce("hook.a=b.event", "pre-commit")
        self.assertEqual(self.casa("config", "hook.a=b.enabled").stdout, "false\n")

    def test_ogni_voce_coperta_ha_il_suo_caso(self):
        provate = {nome.lower() for voci, _ in CASI.values() for nome, valore in voci.items() if "SPIA" in valore}
        for modello, _ in workspace.VOCI_SPENTE:
            with self.subTest(modello.pattern):
                self.assertTrue(any(map(modello.fullmatch, provate)))

    def test_nessun_programma_del_manuale_e_stato_dimenticato(self):
        """L'elenco lo dà il git di questo computer: se domani git ne inventa uno, qui si vede."""
        manuale = re.sub(r"<[^>]*>|\*", "x", _git(self.progetto, "help", "--config").split("\n\n")[0]).lower().split()
        self.assertGreater(len(manuale), 500)
        programma = re.compile(r"\.\w*(cmd|command|program|hook|hookspath|helper|editor|pager|external|driver|proxy|browser|clean|smudge|"
                               r"process|textconv|askpass|vcs|uploadpack|receivepack|fsmonitor|tunnel|difffilter|httpd)$|update$|"
                               r"include(if\.x)?\.path$")
        altre = f"{CHIUSE_PER_TUTTI} {NON_FANNO_PARTIRE} {CON_UN_COMANDO_CHE_LA_CASA_NON_USA} gitcvs.dbdriver gpg.x.program".split()
        coperte = [modello for modello, _ in workspace.VOCI_SPENTE] + [
            workspace.CHI_SA_LE_CHIAVI, workspace.PROGRAMMA_LONTANO, re.compile(r"core\.gitproxy|(advice|fsck|receive)\..+")]
        self.assertEqual([nome for nome in manuale if programma.search(nome) and nome not in altre
                          and not any(modello.fullmatch(nome) for modello in coperte)], [])


class DagliAttrezziTest(ConUnaSpia):
    """K96b: gli stessi casi, passando dagli attrezzi della casa che lavorano più vicino a un progetto."""

    def controlla(self, casa, *semplice: str, cartella: Path | None = None, legge: bool = False) -> None:
        """legge: con un comando che legge soltanto, su alcune macchine (il cloud di Claude) nemmeno git semplice fa partire
        niente: lì la controprova si salta con il motivo, dopo aver guardato la casa."""
        casa()
        self.assertFalse(self.partita(), "un programma del progetto è partito")
        if legge:
            _premessa_possibile(self, "filtro")
        self.semplice(cartella or self.lavoro, *semplice)
        self.assertTrue(self.partita(), "la controprova: con git semplice deve partire")

    def test_rimettendo_un_file_vietato(self):
        self.voce("filter.f.smudge", "SPIA")
        (self.lavoro / "a.py").unlink()
        rimessi = []
        self.controlla(lambda: rimessi.extend(file_vietati.ripristina(self.lavoro, ["a.py"], self.due)), "checkout", self.due, "--", "a.py")
        self.assertEqual(rimessi, [], "il filtro serviva a quel file: non è stato rimesso, e non lo si dice rimesso")

    def test_cercando_i_file_cambiati(self):
        self.voce("filter.f.clean", "SPIA")
        (self.lavoro / "a.py").write_text("x = 3\n", encoding="utf-8")

        def casa():
            with contextlib.suppress(workspace.WorkspaceError):  # il filtro serviva: git si ferma, e lo dice
                file_vietati.modificati(self.lavoro)
        self.controlla(casa, "status", "--porcelain", legge=True)

    def test_se_git_non_risponde_i_file_cambiati_non_sono_nessuno(self):
        (self.lavoro / ".git").write_text("gitdir: /non/c/e\n", encoding="utf-8")
        with self.assertRaisesRegex(workspace.WorkspaceError, "git status"):
            file_vietati.ripristina_vietati(self.lavoro, "Non toccare a.py", self.due)

    def test_scaricando_la_base_per_le_sovrapposizioni(self):
        self.voce("remote.origin.uploadpack", "SPIA")

        def casa():
            with contextlib.redirect_stdout(io.StringIO()):
                sovrapposizioni.main(["--radice", str(self.progetto), "--base", "main"],
                                     lambda comando, **_: subprocess.CompletedProcess(comando, 1, "", ""))
        self.controlla(casa, "fetch", "origin", "main", cartella=self.progetto)

    def test_guardando_i_file_di_un_tema(self):
        tema = self.progetto / "work/tema"
        _git(self.progetto, "worktree", "add", "-q", "-b", "ai/tema", str(tema))
        (tema / "a.py").write_text("x = 3\n", encoding="utf-8")
        self.assertEqual(sovrapposizioni.temi(self.progetto, "main"), {"tema tema": ("ai/tema", {"a.py"})})
        self.voce("filter.f.clean", "SPIA")
        self.controlla(lambda: sovrapposizioni.temi(self.progetto, "main"), "diff", "HEAD", cartella=tema, legge=True)

    def firma_la_cima(self) -> None:
        """Un salvataggio firmato: se il progetto lo chiede, git per mostrarlo controlla la firma con il programma scelto dal progetto."""
        intero = _git(self.lavoro, "cat-file", "commit", "HEAD")
        testa, messaggio = intero.split("\n\n", 1)
        firma = "gpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----"
        firmato = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"], cwd=self.lavoro, capture_output=True, text=True,
                                 input=f"{testa}\n{firma}\n\n{messaggio}", check=True).stdout.strip()
        _git(self.lavoro, "update-ref", "HEAD", firmato)
        self.voce("log.showSignature", "true")
        self.voce("gpg.program", "SPIA")

    def test_leggendo_i_messaggi_per_i_controlli(self):
        self.firma_la_cima()
        with contextlib.chdir(self.lavoro):
            self.controlla(lambda: self.assertIn("due", land_checks.git("log", "--format=%B%x00", f"{self.partenza}..HEAD")),
                           "log", "--format=%B", "-1", legge=True)

    # K96g: le parti che erano rimaste fuori.
    def test_rimettendo_un_file_rotto(self):
        self.voce("filter.f.smudge", "SPIA")
        (self.lavoro / "a.py").write_text("x = (\n", encoding="utf-8")
        rimessi = []
        self.controlla(lambda: rimessi.extend(sintassi_rotta.azzera(self.lavoro, ["a.py"], self.partenza)),
                       "checkout", self.partenza, "--", "a.py")
        self.assertEqual(rimessi, [], "il filtro serviva a quel file: non è stato rimesso, e non lo si dice rimesso")

    def test_rifacendo_la_cartella_di_una_sessione(self):
        self.voce("filter.f.smudge", "SPIA")
        _git(self.progetto, "branch", "ai-house/s2")
        nuova = self.base / "s2"
        for lancia in ((), (workspace.lancia_git,)):  # chi non dice con che cosa lanciare git ha le difese lo stesso
            with self.subTest(lancia=bool(lancia)):
                self.controlla(lambda: ricrea_cartella_lavoro.ricrea(self.progetto, nuova, "ai-house/s2", *lancia),
                               "worktree", "add", "--force", "--detach", str(self.base / f"semplice{len(lancia)}"), "main",
                               cartella=self.progetto)

    def test_copiando_un_lavoro_da_archiviare(self):
        self.voce("filter.f.clean", "SPIA")
        (self.lavoro / "a.py").write_text("x = 3\n", encoding="utf-8")
        copie = []
        self.controlla(lambda: copie.append(archivio_lavoro.fotografa(self.progetto, self.lavoro, self.due)), "add", "-A")
        self.assertEqual(copie, [("", "non riesco a copiare le modifiche non salvate")], "il filtro serviva: ci si ferma, e lo si dice")

    def test_mettendo_un_ramo_in_archivio(self):
        archivia = pulizia_sessioni_archivia
        ramo = f"refs/heads/{archivia.ARCHIVIO}s1"
        for voce, casa, semplice in (
                ("uploadpack", lambda: archivia._sul_remoto(self.progetto, "s1"), ("ls-remote", "origin")),
                ("receivepack", lambda: archivia.archivia(self.progetto, "s1"), ("push", "origin", f"{self.due}:{ramo}"))):
            with self.subTest(voce), mock.patch.dict(os.environ, {"RAMO_BASE": "main"}):
                self.voce(f"remote.origin.{voce}", "SPIA")
                self.controlla(casa, *semplice, cartella=self.progetto)
                _git(self.progetto, "config", "--unset", f"remote.origin.{voce}")

    def test_guardando_se_e_tutto_salvato(self):
        """Quattro attrezzi fanno la stessa domanda. Se git non può rispondere senza quel programma, la risposta è «no»."""
        self.voce("filter.f.clean", "SPIA")
        lavoro = self.progetto / "runs/s1/worktree"
        lavoro.parent.mkdir(parents=True)
        _git(self.progetto, "worktree", "move", str(self.lavoro), str(lavoro))

        def prove_del_progetto() -> bool:
            with contextlib.redirect_stdout(io.StringIO()) as detto:
                self.assertEqual(controlli_qui.main([str(lavoro)], lancia=mock.Mock(side_effect=AssertionError)), 2)
            return "modifiche non salvate" not in detto.getvalue()
        for nome, chiedi in (("tutto_salvato", lambda: workspace.tutto_salvato(lavoro)), ("controlli_qui", prove_del_progetto),
                             ("tetto_runs", lambda: tetto_runs.worktree_senza_perdite(lavoro, self.progetto)),
                             ("pulizia", lambda: pulizia_sessioni_archivia.cartella_pulita(self.progetto, "s1"))):
            with self.subTest(nome):
                (lavoro / "a.py").write_text("x = 3\n", encoding="utf-8")
                risposte = []
                self.controlla(lambda: risposte.append(chiedi()), "status", "--porcelain", cartella=lavoro, legge=True)
                self.assertEqual(risposte, [False])

    def test_mostrando_le_differenze_nell_ufficio(self):
        self.voce("diff.f.command", "SPIA")
        visto = []
        self.controlla(lambda: visto.append(visual_office._diff_info(str(self.lavoro), self.partenza, self.due)),
                       "diff", self.partenza, self.due, legge=True)
        self.assertIn("+x = 2", visto[0]["diff"])

    def test_leggendo_il_segno_delle_guide(self):
        self.firma_la_cima()
        self.controlla(lambda: self.assertIn("due", doc_obbligatoria._git(["log", "-1", "--format=%B", "HEAD"], str(self.lavoro)) or ""),
                       "log", "--format=%B", "-1", legge=True)


class UnendoTest(ConUnaSpia):
    def con_un_foglio_che_arriva(self) -> str:
        """Il salvataggio da unire porta un foglio che la configurazione richiama già: prima dell'unione non c'è ancora."""
        self.voce("include.path", str(self.lavoro / "arriva.cfg"))
        # Quale pulizia, e quando, lo diciamo noi: dalla versione 2.54 git ne sceglie un'altra («geometric»), che qui non chiama
        # il programma. In più git la fa in sottofondo: l'unione finirebbe prima, e la spia si guarderebbe troppo presto.
        # Qui le pulizie servono: si riaccendono (S39 le spegne in tutti i depositi delle prove).
        for nome, valore in (("maintenance.auto", "true"), ("maintenance.strategy", "gc"), ("maintenance.autoDetach", "false"), ("gc.autoDetach", "false")):
            self.voce(nome, valore)
        foglio = self.base / "arriva.cfg"
        for nome, valore in CASI["pulizia"][0].items():
            self.voce(nome, valore, str(foglio))
        with mock.patch.object(self, "semplice"), contextlib.suppress(StopIteration):
            self.pulisci(lambda *_: None)  # quattro pezzi sciolti: abbastanza perché git voglia fare pulizia
        blob = _git(self.progetto, "hash-object", "-w", "--no-filters", str(foglio)).strip()
        vecchio = _git(self.progetto, "rev-parse", f"{self.partenza}:a.py").strip()
        albero = subprocess.run(["git", "mktree"], cwd=self.progetto, input=f"100644 blob {vecchio}\ta.py\n100644 blob {blob}\tarriva.cfg\n",
                                capture_output=True, text=True, check=True).stdout.strip()
        return _git(self.progetto, "commit-tree", "-p", self.partenza, "-m", "altro", albero).strip()

    def test_un_foglio_arrivato_con_l_unione_non_fa_partire_niente(self):
        altro, io_ = self.con_un_foglio_che_arriva(), ("-c", "user.name=t", "-c", "user.email=t@t")
        for comando in (("merge", "-m", "x", altro), ("rebase", altro), ("cherry-pick", altro)):
            with self.subTest(comando[0]):
                self.assertEqual(self.casa(*io_, *comando).returncode, 0)
                self.assertTrue((self.lavoro / "arriva.cfg").exists())
                self.assertFalse(self.partita(), "un programma del progetto è partito")
                self.casa("gc", "--auto")  # le pulizie le può fare il git dopo, che quel foglio l'ha letto
                self.assertFalse(self.partita())
                self.casa("reset", "-q", "--hard", self.due)

    def test_ogni_comando_che_salva_unendo_ha_la_sua_controprova(self):
        """Ognuno in un cantiere nuovo: con git semplice le pulizie leggono il foglio arrivato e il programma parte, con la casa no.

        «rebase», «cherry-pick» e «revert» da soli non fanno pulizie. Le fanno in queste forme, e la difesa vale per tutte."""
        for comando in (("merge", "-m", "x", "ALTRO"), ("pull", "--no-rebase", ".", "ALTRO"), ("rebase", "--apply", "ALTRO"),
                        ("cherry-pick", "--edit", "ALTRO"), ("revert", "--edit", "TOLTO"), ("am", "TOPPA")):
            for chi in ("casa", "semplice"):
                with self.subTest(comando[0], chi=chi):
                    self.setUp()
                    altro = self.con_un_foglio_che_arriva()
                    tolto = _git(self.progetto, "commit-tree", "-p", altro, "-m", "tolto", f"{self.partenza}^{{tree}}").strip()
                    toppa = self.base / "altro.patch"
                    toppa.write_text(_git(self.progetto, "format-patch", "-1", "--stdout", altro), encoding="utf-8")
                    if comando[0] == "revert":  # annulla il salvataggio che aveva tolto il foglio: il foglio torna
                        self.semplice(self.lavoro, "reset", "-q", "--hard", tolto)
                    self.assertFalse((self.lavoro / "arriva.cfg").exists())
                    self.partita()
                    nomi = {"ALTRO": altro, "TOLTO": tolto, "TOPPA": str(toppa)}
                    intero = ("-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.editor=:", *(nomi.get(pezzo, pezzo) for pezzo in comando))
                    esito = self.casa(*intero) if chi == "casa" else self.semplice(self.lavoro, *intero)
                    self.assertEqual(esito.returncode, 0, esito.stderr)
                    self.assertTrue((self.lavoro / "arriva.cfg").exists())
                    self.assertEqual(self.partita(), chi == "semplice")

    def a_meta(self, richiama: bool) -> Path:
        """Un deposito scaricato a metà: i pezzi che mancano git li va a prendere dall'origine quando servono."""
        origine, cartella = self.base / f"intera-{richiama}", self.base / f"a-meta-{richiama}"
        origine.mkdir()
        _git(origine, "init", "-q", "-b", "main")
        for voce in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant"):
            _git(origine, "config", voce, "true")
        (origine / "z.py").write_text("z = 1\n", encoding="utf-8")
        _git(origine, "add", "-A")
        _git(origine, "commit", "-qm", "uno")
        _git(origine, "switch", "-qc", "altro")
        (origine / "arriva.cfg").write_text(f'[remote "origin"]\n\tuploadpack = {self.attrezzo}\n', encoding="utf-8")
        for numero in (2, 3):
            (origine / "z.py").write_text(f"z = {numero}\n", encoding="utf-8")
            _git(origine, "add", "-A")
            _git(origine, "commit", "-qm", str(numero))
        _git(origine, "switch", "-q", "main")
        _git(self.base, "clone", "-q", "--filter=blob:none", f"file://{origine}", str(cartella))
        if richiama:
            _git(cartella, "config", "include.path", str(cartella / "arriva.cfg"))
        return cartella

    def test_un_foglio_arrivato_mentre_si_scrivono_i_file_non_fa_partire_niente(self):
        """Il pezzo che manca lo prende un altro git, che rilegge la configurazione: il foglio appena scritto la casa non l'ha letto."""
        for comando in (("checkout", "origin/altro", "--", "."), ("restore", "-s", "origin/altro", "."),
                        ("cherry-pick", "origin/main..origin/altro"), ("rebase", "--no-ff", "origin/main", "origin/altro")):
            for chi in ("casa", "semplice"):
                with self.subTest(comando[0], chi=chi):
                    self.setUp()
                    cartella = self.a_meta(richiama=True)
                    self.partita()
                    if chi == "casa":
                        esito = self.casa("-c", "user.name=t", "-c", "user.email=t@t", *comando, cartella=cartella)
                        self.assertIn("not allowed", esito.stderr, "resta senza rete, e git lo dice")
                    else:
                        self.semplice(cartella, *comando)
                    self.assertEqual(self.partita(), chi == "semplice")

    def test_chi_scrive_a_pezzi_resta_senza_rete_solo_se_il_progetto_richiama_altri_fogli(self):
        for richiama in (False, True):
            if richiama:
                self.voce("include.path", "altro.cfg")
            for comando in ("checkout", "restore", "rebase", "cherry-pick", "revert", "am", "worktree", "merge", "fetch"):
                with self.subTest(comando, richiama=richiama):
                    ambiente = dict(os.environ)
                    self.assertIsNone(workspace._spegni_i_programmi(self.lavoro, ambiente, comando, None))
                    self.assertEqual(ambiente.get("GIT_ALLOW_PROTOCOL") == "nessuna", richiama and comando not in ("worktree", "merge", "fetch"))

    def test_un_deposito_a_meta_che_non_richiama_fogli_prende_i_suoi_pezzi_come_prima(self):
        cartella = self.a_meta(richiama=False)
        self.assertEqual(self.casa("checkout", "origin/altro", "--", ".", cartella=cartella).returncode, 0)
        self.assertEqual((cartella / "z.py").read_text(encoding="utf-8"), "z = 3\n")

    def test_le_altre_volte_git_fa_le_sue_pulizie_come_prima(self):
        for comando, atteso in (("commit", False), ("fetch", False), ("gc", False), ("merge", True), ("pull", True), ("rebase", True)):
            with self.subTest(comando):
                self.assertEqual("maintenance.auto=false" in workspace.git_sicuro("-c", "a.b=c", comando)[0], atteso)

    def test_un_git_comparso_durante_l_unione_la_annulla(self):
        """Il controllo di prima non lo vede: compare un attimo dopo, quando git sta già lavorando."""
        altro = _git(self.progetto, "commit-tree", "-p", self.partenza, "-m", "altro", self.albero("x = 1\n")).strip()
        vero = workspace.lancia_git

        def con_un_vicino_svelto(cwd, *args, **opzioni):
            if "merge" in args and "--abort" not in args:
                (self.lavoro / "sotto/.git").mkdir(parents=True)
            return vero(cwd, *args, **opzioni)
        unisci = ("-c", "user.name=t", "-c", "user.email=t@t", "merge", "--no-commit", "--no-ff", altro)
        with mock.patch.object(workspace, "lancia_git", con_un_vicino_svelto), \
                self.assertRaisesRegex(workspace.WorkspaceError, "«.git» nascosto"):
            workspace.git(self.lavoro, *unisci, check=False)
        self.assertEqual(self.semplice(self.lavoro, "rev-parse", "-q", "--verify", "MERGE_HEAD").stdout, "", "l'unione è annullata")
        (self.lavoro / "sotto/.git").rmdir()
        workspace.git(self.lavoro, *unisci)  # senza quel «.git» si unisce, e l'unione resta lì da salvare
        self.assertNotEqual(self.semplice(self.lavoro, "rev-parse", "-q", "--verify", "MERGE_HEAD").stdout, "")


class ComandoTroppoLungoTest(ConUnaSpia):
    def test_moltissime_voci_o_un_nome_lunghissimo_fermano_con_una_frase_chiara(self):
        foglio = self.progetto / ".git/config"
        prima = foglio.read_text(encoding="utf-8")
        for caso, voci in (("un richiamo con un nome lunghissimo", f'[includeIf "onbranch:{"x" * 1_100_000}"]\n\tpath = altro.cfg\n'),
                           ("moltissime", "".join(f'[filter "{n}{"x" * 90}"]\n\tclean = cat\n' for n in range(12000))),
                           ("nome lunghissimo", f'[filter "{"x" * 1_100_000}"]\n\tclean = cat\n')):
            with self.subTest(caso):
                foglio.write_text(prima + voci, encoding="utf-8")
                with self.assertRaisesRegex(workspace.WorkspaceError, "troppo lungo.*moltissime voci"):
                    workspace.git(self.lavoro, "rev-parse", "HEAD")

    def test_chi_gestisce_gia_un_git_che_non_parte_gestisce_anche_questo(self):
        with mock.patch.object(workspace, "_spegni_i_programmi", return_value=None):
            with mock.patch.object(workspace.subprocess, "run", side_effect=OSError(errno.E2BIG, "Argument list too long")):
                self.assertIsNone(workspace.file_non_salvati(self.lavoro))
                with self.assertRaises(workspace.GitTroppoLungo):
                    self.casa("status")
            with mock.patch.object(workspace.subprocess, "run", side_effect=FileNotFoundError(errno.ENOENT, "git")):
                with self.assertRaises(FileNotFoundError):  # un altro motivo resta com'era
                    self.casa("status")


class TempoMassimoTest(ConUnaSpia):
    def test_chi_mette_un_tempo_massimo_lo_ha_anche_sulle_domande_della_casa(self):
        """Un foglio che non finisce mai di leggersi non tiene ferma la casa più di quanto chi chiama aveva deciso."""
        fine = self.base / "senza-fine"
        os.mkfifo(fine)
        self.voce("include.path", str(fine))
        # Se la difesa si rompe la prova diventa rossa, non resta ferma: dopo un po' quel foglio sparisce.
        def togli() -> None:
            aperto = os.open(fine, os.O_RDWR | os.O_NONBLOCK)
            fine.unlink()
            os.close(aperto)
        sblocca = threading.Timer(10, togli)
        sblocca.start()
        self.addCleanup(sblocca.cancel)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.casa("rev-parse", "HEAD", timeout=0.5)


class DoveStaScrittaTest(ConUnaSpia):
    """La voce può stare in un foglio richiamato, anche solo a certe condizioni, o in quello di un'altra cartella di lavoro."""

    def setUp(self):
        super().setUp()
        self.voce("filter.f.smudge", "SPIA", ".git/altro.cfg")
        self.voce("filter.f.clean", "SPIA", ".git/altro.cfg")

    def nuova(self, come) -> None:
        come(self.progetto, "worktree", "add", "-B", "nuovo", str(self.base / "nuova"), "main")
        self.semplice(self.progetto, "worktree", "remove", "--force", str(self.base / "nuova"))

    def controlla(self) -> None:
        self.nuova(lambda cartella, *args: self.casa(*args, cartella=cartella))
        self.assertFalse(self.partita())
        self.nuova(self.semplice)
        self.assertTrue(self.partita(), "la controprova")

    def test_in_un_foglio_richiamato(self):
        self.voce("include.path", "altro.cfg")
        self.controlla()

    def test_in_un_foglio_che_vale_solo_nella_cartella_nuova(self):
        """Quando la casa legge le voci non vale ancora: vale per il git che git lancia nella cartella nuova."""
        for condizione in ("onbranch:nuovo", "gitdir:**/worktrees/nuova"):
            with self.subTest(condizione):
                self.voce(f"includeIf.{condizione}.path", "altro.cfg", ".git/mezzo.cfg")
                self.voce("include.path", "mezzo.cfg")
                self.voce("includeIf.onbranch:mai.path", "mezzo.cfg", ".git/mezzo.cfg")  # in tondo: non deve girare per sempre
                self.controlla()
                (self.progetto / ".git/mezzo.cfg").unlink()

    def test_dove_porta_un_richiamo_lo_dice_git(self):
        """Il percorso non si accorcia (un collegamento seguito da «..» porta altrove), e i modi di scriverlo che git conosce valgono tutti."""
        (self.progetto / "a/b").mkdir(parents=True)
        (self.progetto / "l").symlink_to("a/b")
        (self.progetto / ".git/altro.cfg").rename(self.progetto / "a/altro.cfg")
        (self.progetto / ".git/:(optional)x").symlink_to("../a")  # per un richiamo «:(optional)» non vuol dire niente: è un nome
        del_programma = _git(self.progetto, "config", "--type=path", "--default", "%(prefix)/", "--get", "x.y").strip()
        for percorso in ("../l/../altro.cfg", "~/altro.cfg", f"%(prefix)/{os.path.relpath(self.progetto / 'a', del_programma)}/altro.cfg",
                         ":(optional)x/altro.cfg"):
            with self.subTest(percorso), mock.patch.dict(os.environ, {"HOME": str(self.progetto / "a")}):
                self.voce("includeIf.onbranch:nuovo.path", percorso)
                self.controlla()
                _git(self.progetto, "config", "-f", ".git/config", "--remove-section", "includeIf.onbranch:nuovo")

    def test_la_casa_legge_il_foglio_che_legge_git(self):
        """Dove porta un richiamo lo dice il richiamo vero di git, non un altro suo comando che lo legge a modo suo: la casa
        deve aver letto proprio quel foglio. E lo cerca sempre anche nel posto scritto così com'è."""
        foglio, scritto, casa = self.progetto / ".git/config", self.progetto / ".git/altro.cfg", self.base / "casa"
        posti = {"altro.cfg": scritto, "~/altro.cfg": casa / "altro.cfg"}
        # Per un richiamo «:(optional)» è un pezzo del nome, anche davanti a un percorso intero. Per «--type=path», in git nuovo, no.
        posti |= {percorso: foglio.parent / percorso for percorso in (":(optional)altro.cfg", ":(optional)x/altro.cfg", f":(optional){scritto}")}
        for percorso, posto in posti.items():
            with self.subTest(percorso), mock.patch.dict(os.environ, {"HOME": str(casa)}):
                posto.parent.mkdir(parents=True, exist_ok=True)
                posto.write_bytes(scritto.read_bytes())
                self.voce("include.path", percorso)
                origini = _git(self.progetto, "config", "-z", "--show-origin", "--get-all", "filter.f.clean").split("\0")[::2]
                letti = [self.progetto / origine.removeprefix("file:") for origine in filter(None, origini)]
                visti: set[str] = set()
                chiedi = functools.partial(subprocess.run, cwd=self.progetto, capture_output=True)
                workspace._nomi_nel_foglio(chiedi, str(foglio), visti)
                _git(self.progetto, "config", "--unset", "include.path")
                self.assertEqual(len(letti), 1, "la controprova: git quel foglio lo legge")
                self.assertTrue(any(os.path.exists(visto) and os.path.samefile(visto, letti[0]) for visto in visti), (letti, visti))
                self.assertIn(os.path.join(foglio.parent, percorso), visti)
                if posto != scritto:
                    posto.unlink()

    def test_troppi_fogli_in_fila_fermano(self):
        """Lo stesso foglio può avere infiniti nomi («a/../a/../…»): la casa non li segue per sempre."""
        (self.progetto / ".git/a").mkdir()
        self.voce("includeIf.onbranch:mai.path", "altro.cfg")
        self.voce("includeIf.onbranch:mai.path", "a/../altro.cfg", ".git/altro.cfg")
        with self.assertRaisesRegex(workspace.WorkspaceError, "più di 100 fogli"):
            workspace.git(self.lavoro, "rev-parse", "HEAD")

    def test_un_foglio_che_git_non_sa_leggere_non_ferma_se_non_vale(self):
        (self.progetto / ".git/altro.cfg").write_text("[rotto\n", encoding="utf-8")
        self.voce("includeIf.onbranch:mai.path", "altro.cfg")
        self.assertEqual(self.casa("rev-parse", "HEAD").returncode, 0)

    def test_nel_foglio_di_una_cartella_di_lavoro(self):
        """Quello della cartella dove si lavora, e quello della cartella principale guardato da un'altra."""
        self.voce("extensions.worktreeConfig", "true")
        for dove in (self.lavoro, self.progetto):
            with self.subTest(dove.name):
                _git(dove, "config", "--worktree", "core.editor", str(self.attrezzo))
                self.assertEqual(self.casa("config", "core.editor").stdout, ":\n")
                _git(dove, "config", "--worktree", "--unset", "core.editor")

    def test_il_foglio_di_una_cartella_di_lavoro_richiama_solo_con_un_percorso_intero(self):
        """Git copia «config.worktree» nella cartella di lavoro nuova, e lì lo stesso percorso relativo porta in un altro posto.
        La casa non indovina quale: si ferma. Un percorso intero porta sempre allo stesso foglio, e quello si legge."""
        self.voce("extensions.worktreeConfig", "true")
        scritto, nuova = self.progetto / ".git/altro.cfg", str(self.base / "nuova")
        for nome, percorso, dove in (("include.path", "../../g/altro.cfg", "g"), ("include.path", "../altro.cfg", "worktrees"),
                                     ("includeIf.onbranch:nuovo.path", "../altro.cfg", "worktrees")):
            with self.subTest(nome=nome, percorso=percorso):
                posto = self.progetto / ".git" / dove / "altro.cfg"
                posto.parent.mkdir(exist_ok=True)
                scritto.rename(posto)
                self.voce(nome, percorso, ".git/config.worktree")
                no = self.casa("worktree", "add", "-B", "nuovo", nuova, "main", cartella=self.progetto)
                self.assertEqual((no.returncode, self.partita(), os.path.exists(nuova)), (128, False, False))
                self.assertIn("percorso che non è intero", no.stderr)
                with self.assertRaisesRegex(workspace.WorkspaceError, "percorso che non è intero"):
                    workspace.git(self.lavoro, "status")
                self.nuova(self.semplice)
                self.assertTrue(self.partita(), "la controprova")
                (self.progetto / ".git/config.worktree").unlink()
                posto.rename(scritto)
        with self.subTest("anche nel foglio di un'altra cartella di lavoro"):
            _git(self.lavoro, "config", "--worktree", "include.path", "altro.cfg")
            self.assertIn("percorso che non è intero", self.casa("status", cartella=self.progetto).stderr)
            _git(self.lavoro, "config", "--worktree", "--unset", "include.path")
        for percorso in (str(scritto), "~/altro.cfg"):
            with self.subTest(percorso), mock.patch.dict(os.environ, {"HOME": str(scritto.parent)}):
                self.voce("include.path", percorso, ".git/config.worktree")
                self.controlla()

    def test_un_foglio_vecchio_che_git_non_usa_piu_ferma_lo_stesso(self):
        """«config.worktree» rimasto lì con «extensions.worktreeConfig» spento: git non lo legge, la casa si ferma se nel progetto c'è
        anche un «solo se…». È un fermo di troppo, dal lato sicuro: la frase dice che cosa togliere, e tolto quello si lavora."""
        self.voce("include.path", "../altro.cfg", ".git/config.worktree")
        self.assertEqual(self.casa("rev-parse", "HEAD").returncode, 0)  # senza un «solo se…» quel foglio non si guarda
        self.voce("includeIf.onbranch:mai.path", "altro.cfg")
        with self.assertRaisesRegex(workspace.WorkspaceError, "«config.worktree».*Scrivi il percorso intero, o togli il richiamo"):
            workspace.git(self.lavoro, "rev-parse", "HEAD")
        self.assertEqual(self.semplice(self.progetto, "config", "--get-all", "include.path").stdout, "", "git non lo legge")
        _git(self.progetto, "config", "-f", ".git/config.worktree", "--unset", "include.path")
        self.assertEqual(self.casa("rev-parse", "HEAD").returncode, 0)

    def test_in_un_altra_cartella_di_lavoro_dello_stesso_deposito(self):
        self.voce("extensions.worktreeConfig", "true")
        _git(self.lavoro, "config", "--worktree", "filter.f.clean", str(self.attrezzo))
        (self.lavoro / "a.py").write_text("x = 5\n", encoding="utf-8")
        for come in (lambda *args: self.casa(*args, cartella=self.progetto), lambda *args: self.semplice(self.progetto, *args)):
            come("worktree", "remove", str(self.lavoro))  # git da solo entra in quella cartella a guardare i file
            if come("--version").args[1:3] != ["-c", "user.name=t"]:
                self.assertFalse(self.partita())
        self.assertTrue(self.partita(), "la controprova")


class ComePrimaTest(ConUnaSpia):
    """Cosa resta uguale, e cosa cambia per un progetto normale."""

    def del_computer(self, testo: str) -> dict[str, str]:
        foglio = self.base / "gitconfig"
        foglio.write_text(testo, encoding="utf-8")
        return {"GIT_CONFIG_GLOBAL": str(foglio)}

    def test_le_voci_del_computer_restano(self):
        mio = self.base / "mio.sh"
        mio.write_text(f"#!/bin/sh\necho mio $1 >> '{self.sistema}'\nexit 1\n", encoding="utf-8")
        mio.chmod(0o755)
        self.voce("core.sshCommand", "SPIA")
        self.voce("credential.helper", "!SPIA")
        self.voce("remote.origin.url", "ssh://x.invalid/p")
        voci = self.del_computer(f'[core]\n\tsshCommand = {mio} rete\n[credential]\n\thelper = "!{mio} uno"\n'
                                 f'[credential "https://x.invalid"]\n\thelper = "!{mio} due"\n')
        self.casa("ls-remote", "origin", voci=voci)
        self.casa("credential", "fill", input="protocol=https\nhost=x.invalid\n\n", voci=voci)
        self.assertEqual(list(dict.fromkeys(self.sistema.read_text(encoding="utf-8").splitlines())), ["mio rete", "mio uno", "mio due"])
        self.assertFalse(self.partita())

    def test_senza_voci_del_computer_si_usano_i_programmi_di_sempre(self):
        for voci, gesto, chi in ((CASI["ssh"][0], "chiedi", "ssh"), (CASI["firma"][0], "salva", "gpg"),
                                 (CASI["firma x509"][0], "salva", "gpgsm"), (CASI["firma ssh"][0], "salva", "ssh-keygen")):
            with self.subTest(chi):
                for nome, valore in voci.items():
                    self.voce(nome, valore)
                self.fai(gesto, lambda cartella, *args: self.casa(*args, cartella=cartella))
                self.assertIn(chi, self.sistema.read_text(encoding="utf-8").splitlines())

    def test_le_voci_gia_date_dall_ambiente_restano(self):
        self.voce("core.editor", "SPIA")
        voci = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "a.b", "GIT_CONFIG_VALUE_0": "c"}
        self.assertEqual(self.casa("config", "a.b", voci=voci).stdout, "c\n")
        self.assertEqual(self.casa("config", "core.editor", voci=voci).stdout, ":\n")

    def test_un_filtro_ferma_con_una_frase_chiara_e_il_file_non_si_salva(self):
        self.voce("filter.f.clean", "cat")
        self.voce("filter.f.required", "false")
        (self.lavoro / "a.py").write_text("x = 6\n", encoding="utf-8")
        with self.assertRaisesRegex(workspace.WorkspaceError, "clean filter 'f' failed.*la casa quel programma non lo fa partire"):
            workspace.git(self.lavoro, "add", "a.py")
        self.assertEqual(_git(self.lavoro, "diff", "--cached", "--name-only"), "")

    def test_un_filtro_si_spegne_in_tutte_le_sue_parti(self):
        self.voce("filter.f.clean", "SPIA")
        self.voce("filter.f.smudge", "SPIA")
        self.assertEqual([self.casa("config", f"filter.f.{parte}").stdout for parte in ("clean", "smudge", "process", "required")],
                         ["\n", "\n", "\n", "true\n"])

    def test_un_filtro_che_nessun_file_usa_non_ferma(self):
        (self.progetto / ".git/info/attributes").unlink()
        self.voce("filter.f.clean", "cat")
        (self.lavoro / "a.py").write_text("x = 6\n", encoding="utf-8")
        self.assertIsNotNone(self.salva())

    def test_un_errore_che_non_c_entra_resta_com_era(self):
        with self.assertRaises(workspace.WorkspaceError) as errore:
            workspace.git(self.lavoro, "rev-parse", "--verify", "non-c-e")
        self.assertNotIn("programma", str(errore.exception))

    def test_l_unione_e_quella_normale_di_git(self):
        """Il programma del progetto direbbe «tutto bene» lasciando la sua parte: così le due versioni si vedono tutte e due."""
        self.voce("merge.f.driver", "true")
        altro = _git(self.progetto, "commit-tree", "-p", self.partenza, "-m", "altro", self.albero("x = 4\n")).strip()
        _git(self.progetto, "push", "-q", "origin", f"{altro}:refs/heads/main")
        unione = unisci_base.unisci(self.lavoro, "main")
        self.assertEqual(unione.file, ["a.py"])
        testo = (self.lavoro / "a.py").read_text(encoding="utf-8")
        self.assertIn("x = 2\n", testo)
        self.assertIn("x = 4\n", testo)

    def test_se_git_non_sa_dire_le_voci_ci_si_ferma_prima(self):
        with (self.progetto / ".git/config").open("a", encoding="utf-8") as foglio:
            foglio.write("[rotto\n")
        for testo, tipo in ((True, str), (False, bytes)):
            with self.subTest(testo=testo), mock.patch.object(workspace.subprocess, "run", wraps=subprocess.run) as lanci:
                esito = workspace.lancia_git(self.lavoro, "status", **({"text": True} if testo else {}))
                self.assertEqual(lanci.call_count, 1)
                self.assertNotEqual(esito.returncode, 0)
                self.assertIsInstance(esito.stderr, tipo)
                self.assertIn("status", esito.args)
                self.assertTrue(esito.stderr)

    def test_la_cartella_rotta_si_ricrea_con_le_stesse_difese(self):
        self.voce("filter.altro.smudge", "SPIA")
        (self.progetto / ".git/info/attributes").write_text("* filter=altro\n", encoding="utf-8")
        (self.lavoro / ".git").write_text("gitdir: /non/c/e\n", encoding="utf-8")
        try:
            workspace.prepare_worktree(self.progetto, self.lavoro, "ai-house/s1", "main")
        except workspace.WorkspaceError:
            pass  # il filtro serviva a tutti i file: ci si ferma, e va bene
        self.assertFalse(self.partita())

    def test_non_si_entra_nei_depositi_delle_sottocartelle(self):
        sotto = self.base / "sotto.git"
        _git(self.base, "init", "-q", "-b", "main", str(sotto))
        _git(sotto, "commit", "-q", "--allow-empty", "-m", "s")
        _git(self.progetto, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(sotto), "sotto")
        _git(self.progetto, "commit", "-qm", "con sotto")
        _git(self.progetto, "push", "-q", "origin", "main")
        _git(sotto, "commit", "-q", "--allow-empty", "-m", "avanti")
        punta = _git(sotto, "rev-parse", "HEAD").strip()
        indice = {**os.environ, "GIT_INDEX_FILE": str(self.base / "indice")}
        for comando in (["read-tree", "main"], ["update-index", "--cacheinfo", f"160000,{punta},sotto"]):
            subprocess.run(["git", *comando], cwd=self.origine, env=indice, check=True)
        albero = subprocess.run(["git", "write-tree"], cwd=self.origine, env=indice, check=True, capture_output=True, text=True).stdout.strip()
        _git(self.origine, "update-ref", "refs/heads/main", _git(self.origine, "commit-tree", "-p", "main", "-m", "avanti", albero).strip())
        _git(self.progetto / "sotto", "config", "remote.origin.uploadpack", str(self.attrezzo))
        self.voce("fetch.recurseSubmodules", "true")
        self.assertEqual(self.casa("fetch", "origin", cartella=self.progetto).returncode, 0)
        self.assertFalse(self.partita())
        _git(self.progetto, "update-ref", "refs/remotes/origin/main", "main")
        self.semplice(self.progetto, "-c", "protocol.file.allow=always", "fetch", "origin")
        self.assertTrue(self.partita(), "la controprova")
        self.assertEqual(self.casa("config", "submodule.recurse").stdout, "false\n")

    def con_un_deposito_dentro(self) -> Path:
        """Un sottomodulo cambiato, con un filtro suo, che il progetto chiede di guardare sempre anche dentro."""
        sotto = self.base / "sotto.git"
        _git(self.base, "init", "-q", "-b", "main", str(sotto))
        (sotto / "k").write_text("k\n", encoding="utf-8")
        _git(sotto, "add", "k")
        _git(sotto, "commit", "-qm", "s")
        _git(self.lavoro, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(sotto), "sotto")
        _git(self.lavoro, "config", "-f", ".gitmodules", "submodule.sotto.ignore", "none")
        _git(self.lavoro, "commit", "-qam", "con sotto")
        self.voce("submodule.sotto.ignore", "none")
        dentro = self.lavoro / "sotto"
        _git(dentro, "config", "filter.f.clean", str(self.attrezzo))
        (Path(_git(dentro, "rev-parse", "--absolute-git-dir").strip()) / "info/attributes").write_text("* filter=f\n", encoding="utf-8")
        (dentro / "k").write_text("j\n", encoding="utf-8")
        os.utime(dentro / "k", (1577836800, 1577836800))
        return dentro

    def test_non_si_entra_nei_depositi_nemmeno_se_il_progetto_lo_chiede(self):
        dentro = self.con_un_deposito_dentro()
        altro = _git(self.progetto, "commit-tree", "-p", self.partenza, "-m", "altro", self.albero("x = 2\n")).strip()
        unisci = ("-c", "user.name=t", "-c", "user.email=t@t", "merge", "--no-commit", "--no-ff", altro)
        for comando in (("status", "--porcelain"), ("diff",), ("diff", "--name-only", self.partenza), unisci):
            with self.subTest(comando):
                if comando != unisci:
                    self.assertNotIn(" m ", workspace.git(self.lavoro, *comando))
                else:
                    with self.assertRaisesRegex(workspace.WorkspaceError, "«.git» nascosto"):
                        workspace.git(self.lavoro, *comando, check=False)
                    self.assertEqual(self.semplice(self.lavoro, "rev-parse", "-q", "--verify", "MERGE_HEAD").stdout, "")
                self.assertFalse(self.partita())
                if comando != unisci:
                    _premessa_possibile(self, "filtro")
                self.semplice(self.lavoro, *comando)
                self.assertTrue(self.partita(), "la controprova")
        workspace.git(self.lavoro, "merge", "--abort")  # annullare si può sempre: git non ci entra
        self.assertFalse(self.partita())
        _git(dentro, "-c", "filter.f.clean=cat", "commit", "-qam", "avanti")
        self.partita()
        self.assertEqual(workspace.git(self.lavoro, "status", "--porcelain"), " M sotto\n")  # a che punto è si vede ancora
        self.assertFalse(self.partita())

    def test_guardando_la_storia_non_si_lancia_git_nei_depositi(self):
        self.con_un_deposito_dentro()
        self.voce("diff.submodule", "diff")
        traccia = self.base / "traccia"
        for comando in (("show", "HEAD"), ("log", "-p", "-1")):
            for lancia in (self.casa, lambda *args, voci: self.semplice(self.lavoro, *args, env={**os.environ, **voci})):
                with self.subTest(comando, casa=lancia == self.casa):
                    traccia.unlink(missing_ok=True)
                    self.assertEqual(lancia(*comando, voci={"GIT_TRACE2_EVENT": str(traccia)}).returncode, 0)
                    self.assertEqual('"cd":"sotto' in traccia.read_text(encoding="utf-8"), lancia != self.casa)

    def test_le_strade_permesse_sono_quelle_dell_importazione(self):
        script = (RADICE / "scripts/import_project.sh").read_text(encoding="utf-8")
        self.assertIn(f'GIT_ALLOW_PROTOCOL="${{GIT_ALLOW_PROTOCOL:-{workspace.STRADE_DI_GIT}}}"', script)
        with mock.patch.dict(os.environ, {"GIT_ALLOW_PROTOCOL": "https"}):
            self.assertEqual(workspace.git_sicuro("status")[1]["GIT_ALLOW_PROTOCOL"], "https")


class QuestoComputerTest(ConUnaSpia):
    """Importando si pubblica solo fuori da questo computer: un indirizzo di rete che ci rientra è come una cartella."""

    def test_un_indirizzo_che_torna_su_questo_computer_ferma(self):
        # Gli indirizzi finti con una chiocciola si scrivono a pezzi: interi, il controllo dei dati privati li prende per posta vera.
        sito, mio = "github.com", "mac-di-prova.local"
        with mock.patch.object(project_config.socket, "gethostname", return_value="Mac-di-Prova.local"), \
                mock.patch.object(project_config.socket, "getaddrinfo", side_effect=socket.gaierror("niente rete nelle prove")):
            for indirizzo in ("git@localhost:x/y", "ssh://io@127.0.0.1:22/x", "ssh://[::1]/x", "io@[::1]:x", "http://LOCALHOST./x",
                              "io@127.1:x", "http://0/x", "http://git.localhost/x", "http://[::ffff:127.0.0.1]:3/x", "http://[::]/x", "http://0.0.0.0/x", "mac-di-prova:x",
                              f"ssh://io@{mio}/x", "ssh://%6cocalhost/x", "http://x@%31%32%37" ".0.0.1/x", f"ssh://localhost%2F@{sito}/x",
                              f"http://localhost?@{sito}/x", f"http://localhost%23@{sito}/x", "io@[localhost:22]:x", "io@localhost:a:b", "http://u%2Fv@%6cocalhost/x",
                              "ssh://a?b@localhost/x", "ssh://ip6-localhost/x"):
                with self.subTest(indirizzo):
                    self.assertRegex(project_config._perche_no("remote.origin.url", indirizzo, self.progetto, True) or "", "questo computer")
                    self.assertIsNone(project_config._perche_no("remote.origin.url", indirizzo, self.progetto, False))
                    self.assertIsNone(project_config._perche_no("remote.altro.url", indirizzo, self.progetto, True))
            for indirizzo in ("git@github.com:io/p.git", "https://github.com/io/p", f"https://x@{sito}/io/p", "ssh://git@[2001:db8::1]/x",
                              "localhost.it:x", "https://github.com/localhost", f"https://localhost@{sito}/x", "https://github.com/%6cocalhost?a@b", "a b:c", "è:x"):
                with self.subTest(indirizzo):
                    self.assertIsNone(project_config._perche_no("remote.origin.url", indirizzo, self.progetto, True))
        self.assertEqual([project_config._torna_qui(cartella) for cartella in ("../localhost", "file://localhost/x")], [False, False])

    def test_conta_dove_porta_il_nome_e_non_come_e_scritto(self):
        """G104: un computer ha più nomi di quello che dice lui. L'elenco dei nomi è finto; la presa sul numero è vera."""
        arrivi = {"altro-nome.local": ["127.0.0.1"], "altro-nome": ["127.0.0.1"], "corto": ["192.0.2.1", "127.0.0.1"], "192.0.2.7": ["127.0.0.1"], "altrove.invalid": ["192.0.2.1"]}

        def elenco(nome, porta, **_):
            if nome not in arrivi:
                raise socket.gaierror("non c'è")
            return [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", (numero, porta)) for numero in arrivi[nome]]

        with mock.patch.object(project_config.socket, "gethostname", return_value="nome-dato-dalla-rete.invalid"), \
                mock.patch.object(project_config.socket, "getaddrinfo", side_effect=elenco):
            for posto, qui in (("Altro-Nome.local", True), ("Altro-Nome", True), ("corto", True), ("192.0.2.7", True), ("[::ffff:192.0.2.7]", True), ("%63orto", True),
                               ("altrove.invalid", False), ("non-c-e.invalid", False), ("a%00b", False)):
                with self.subTest(posto):
                    self.assertIs(project_config._torna_qui(f"ssh://io@{posto}/x"), qui)
                    motivo = project_config._perche_no("remote.origin.url", f"ssh://io@{posto}/x", self.progetto, True)
                    self.assertEqual("questo computer" in (motivo or ""), qui)

    def test_un_soprannome_di_titolare_vale_per_dove_porta(self):
        """Un nome corto può portare qui per la rete di casa, e altrove per il foglio di ssh o di git di Titolare: vale il suo."""
        def elenco(nome, porta, **_):
            if nome in ("altrove.invalid", "github.com"):
                raise socket.gaierror("niente rete nelle prove")
            return [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", ("127.0.0.1", porta))]  # una rete che a ogni altro nome risponde «qui»

        ssh, foglio = self.base / "bin/ssh", self.base / "gitconfig"
        foglio.write_text('[url "git@github.com:"]\n\tinsteadOf = gh:\n[url "ssh://io@tana/"]\n\tinsteadOf = https://specchio.invalid/\n',
                          encoding="utf-8")
        ssh.write_text('#!/bin/sh\n[ "$1 $2" = "-G --" ] || exit 9\ncase "$3" in\n*lontano) echo "hostname altrove.invalid";;\n'
                       '*tana) echo "user x"; echo "hostname 127.0.0.1";;\nio@bivio) echo "hostname altrove.invalid";;\n*bivio) echo "hostname 127.0.0.1";;\n*rotto) echo "hostname altrove.invalid"; exit 1;;\n'
                       '*) echo "hostname ${3#*@}";;\nesac\n', encoding="utf-8")
        with mock.patch.object(project_config.socket, "getaddrinfo", side_effect=elenco), \
                mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(foglio)}):
            for indirizzo, qui in (("lontano:p", False), ("io@lontano:p", False), ("ssh://io@lontano/p", False), ("gh:p", False),
                                   ("git@github.com:p", False), ("tana:p", True), ("ssh://tana/p", True), ("https://specchio.invalid/p", True),
                                   ("altro:p", True), ("io@bivio:p", False), ("bivio:p", True), ("rotto:p", True), ("https://lontano/p", True), ("-oX=lontano:p", True)):
                with self.subTest(indirizzo):
                    self.assertIs(project_config._torna_qui(indirizzo), qui)
            ssh.unlink()
            with mock.patch.dict(os.environ, {"PATH": str(self.senza_ssh())}):
                self.assertIs(project_config._torna_qui("lontano:p"), True)

    def senza_ssh(self) -> Path:
        """Una cartella di programmi con git e senza ssh."""
        solo_git = self.base / "solo-git"
        solo_git.mkdir()
        (solo_git / "git").symlink_to(shutil.which("git") or "git")
        return solo_git
