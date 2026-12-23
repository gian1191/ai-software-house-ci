import contextlib
import io
import os
import runpy
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tools import controlli_pubblici as cp, promozione_pubblica, qa_tools, sonar_copertura
from tools import promuovi as promuovi_mod

ALBERO = "a" * 40
COMMIT = "b" * 40
VERDE_SCRIPT = f"candidata: {COMMIT}\npr: 7\nCI della copia VERDE\n"
ROSSO_SCRIPT = f"candidata: {COMMIT}\npr: 7\nCI della copia ROSSO\n"


def risponde(rc=0, testo="", errore=""):
    def esegui(cmd, **kw):
        return subprocess.CompletedProcess(cmd, rc, stdout=testo, stderr=errore)
    return esegui


def solleva(cmd, **kw):
    raise OSError("niente")


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.cartella = Path(d.name)
        (self.cartella / "runs").mkdir()
        script = self.cartella / "sync.sh"
        script.write_text("")
        senza = {k: v for k, v in os.environ.items() if k != cp.VARIABILE}
        for toppa in (mock.patch.object(promozione_pubblica, "SCRIPT", script),
                      mock.patch.dict(os.environ, senza, clear=True),
                      mock.patch.dict(cp._PROVATI, clear=True)):
            toppa.start()
            self.addCleanup(toppa.stop)

    def toppa(self, oggetto, nome, **kw):
        t = mock.patch.object(oggetto, nome, **kw)
        finto = t.start()
        self.addCleanup(t.stop)
        return finto


class InterruttoreTest(Base):
    def test_spento_di_default_e_la_variabile_vince(self):
        self.assertFalse(cp.attivi(self.cartella))
        (self.cartella / "runs" / cp.INTERRUTTORE).write_text("1\n")
        self.assertTrue(cp.attivi(self.cartella))
        with mock.patch.dict(os.environ, {cp.VARIABILE: "0"}):
            self.assertFalse(cp.attivi(self.cartella))

    def test_solo_il_repo_della_casa(self):
        with mock.patch.dict(os.environ, {cp.VARIABILE: "1"}):
            self.assertTrue(cp.da_usare("Gian1191/Ai-Software-House"))
            self.assertFalse(cp.da_usare("gian1191/altro-progetto"))
            self.assertFalse(cp.da_usare(None))

    def test_solo_rami_della_casa(self):
        self.assertEqual(cp.ramo_copia("ai-house/X-1"), "casa/X-1")
        for strano in ("main", "sviluppo", "ai-house/-x", "ai-house/a/b"):
            with self.assertRaises(ValueError):
                cp.ramo_copia(strano)


class AlberoTest(Base):
    def test_unisce_il_ramo_sulla_base(self):
        comandi = []

        base = "1" * 40

        def esegui(cmd, **kw):
            comandi.append(cmd[3:])
            uscita = {"rev-parse": COMMIT, "merge-tree": "c" * 40 + "\naltro"}.get(cmd[3], "")
            if cmd[3:] == ["rev-parse", "refs/remotes/origin/sviluppo"]:
                uscita = base
            return subprocess.CompletedProcess(cmd, 0, stdout=uscita, stderr="")
        filtro = self.toppa(cp.promuovi, "albero_filtrato", return_value=ALBERO)
        self.toppa(cp, "CASA", new=self.cartella)
        self.assertEqual(cp.albero("sviluppo", "ai-house/X", esegui), ALBERO)
        filtro.assert_called_with("c" * 40, manifesto_da=base)  # K18: l'elenco dalla base approvata
        self.assertIn(["merge-tree", "--write-tree", base, COMMIT], comandi)
        cp.albero("sviluppo", esegui=esegui)
        filtro.assert_called_with(base)

    def test_git_che_fallisce_si_dice(self):
        with self.assertRaisesRegex(RuntimeError, "conflitto"):
            cp.albero("sviluppo", esegui=risponde(1, "", "conflitto"))

    def test_il_conflitto_dice_tutti_i_file(self):
        uscita = (f"{'c' * 40}\n100644 {'d' * 40} 1\ttools/a.py\n100644 {'d' * 40} 2\ttools/a.py\n"
                  f"100644 {'d' * 40} 1\ttools/tolto.py\n\nCONFLICT (content): Merge conflict in tools/a.py\n"
                  "CONFLICT (modify/delete): tools/tolto.py deleted\n" + "x" * 400)

        def esegui(cmd, **kw):
            rotto = cmd[3] == "merge-tree"
            return subprocess.CompletedProcess(cmd, int(rotto), stdout=uscita if rotto else COMMIT, stderr="")
        self.toppa(cp, "CASA", new=self.cartella)
        with self.assertRaises(cp.ConflittoUnione) as preso:
            cp.albero("sviluppo", "ai-house/X", esegui)
        self.assertEqual(preso.exception.file, ["tools/a.py", "tools/tolto.py"])
        self.assertIn("Merge conflict in tools/a.py", str(preso.exception))

    def test_merge_tree_rotto_senza_conflitto_resta_un_guasto(self):
        def esegui(cmd, **kw):
            rotto = cmd[3] == "merge-tree"
            return subprocess.CompletedProcess(cmd, int(rotto), stdout=COMMIT, stderr="oggetto mancante" if rotto else "")
        self.toppa(cp, "CASA", new=self.cartella)
        with self.assertRaises(RuntimeError) as preso:
            cp.albero("sviluppo", "ai-house/X", esegui)
        self.assertNotIsInstance(preso.exception, cp.ConflittoUnione)


class GateTest(Base):
    def test_solo_l_analisi_di_quel_commit(self):
        self.toppa(sonar_copertura, "carica_token", return_value="t")
        self.toppa(sonar_copertura, "_chiedi", return_value={"pullRequests": [
            {"key": "7", "commit": {"sha": COMMIT}, "status": {"qualityGateStatus": "OK"}}]})
        self.toppa(cp, "problemi_sonar", return_value=None)  # K15: i problemi nuovi si provano nel file del cancello stretto
        self.assertEqual(cp.gate_di(7, COMMIT), "OK")
        self.assertIsNone(cp.gate_di(7, "d" * 40))


class EsameTest(Base):
    def esame(self, rc, testo, voto="OK"):
        return cp.esame(ALBERO, "casa/X", risponde(rc, testo), gate=lambda n, c: voto)

    def test_verde_solo_con_ci_e_gate(self):
        self.assertEqual(self.esame(0, VERDE_SCRIPT), cp.Esito(cp.VERDE, "CI della copia VERDE", 7, True))
        self.assertEqual(self.esame(0, VERDE_SCRIPT, None).stato, cp.ATTESA)
        self.assertEqual(self.esame(0, VERDE_SCRIPT, "ERROR").stato, cp.ROSSO)

    def test_rosso_attesa_e_fermo(self):
        self.assertEqual(self.esame(1, ROSSO_SCRIPT).stato, cp.ROSSO)
        self.assertFalse(self.esame(1, ROSSO_SCRIPT, None).analizzato)
        self.assertEqual(self.esame(3, "un altro giro è già in corso").stato, cp.ATTESA)
        self.assertEqual(self.esame(2, "NON inviato: scanner").stato, cp.FERMO)
        self.assertEqual(self.esame(1, "errore: rete").stato, cp.FERMO)
        self.assertEqual(self.esame(0, "tutto bene").stato, cp.FERMO)

    def test_ingressi_strani_script_assente_o_muto_e_sonar_muto(self):
        self.assertEqual(cp.esame("--help", "casa/X").stato, cp.FERMO)
        self.assertEqual(cp.esame(ALBERO, "main").stato, cp.FERMO)
        self.assertIn("non ha risposto", cp.esame(ALBERO, "casa/X", solleva).motivo)

        def muto(numero, commit):
            raise sonar_copertura.CoperturaNonLetta("Sonar muto")
        self.assertEqual(cp.esame(ALBERO, "casa/X", risponde(0, VERDE_SCRIPT), muto).motivo, "Sonar muto")
        with mock.patch.object(promozione_pubblica, "SCRIPT", self.cartella / "non-c-e"):
            self.assertIn("manca lo script", cp.esame(ALBERO, "casa/X").motivo)


class AttesaTest(Base):
    def test_aspetta_finche_finisce_o_scade(self):
        code = [cp.Esito(cp.ATTESA, "in corso"), cp.Esito(cp.VERDE, "ok")]
        with redirect_stderr(io.StringIO()):
            esito = cp.aspetta(ALBERO, "casa/X", controlla=lambda a, r: code.pop(0), dormi=lambda s: None)
        self.assertEqual(esito.stato, cp.VERDE)
        scaduto = cp.aspetta(ALBERO, "casa/X", attesa=0, controlla=lambda a, r: cp.Esito(cp.ATTESA, "x"))
        self.assertEqual(scaduto.stato, cp.ATTESA)

    def test_per_ramo_e_per_base(self):
        self.toppa(cp, "albero", return_value=ALBERO)
        self.toppa(cp, "guide_mancanti", return_value=[])
        finto = self.toppa(cp, "aspetta", return_value=cp.Esito(cp.VERDE, "ok"))
        self.assertEqual(cp.per_ramo("ai-house/X", "sviluppo").stato, cp.VERDE)
        finto.assert_called_with(ALBERO, "casa/X", cp.SECONDI_ATTESA, titolo="Verde per: un lavoro della casa", guide="nessuna")
        cp.per_base("sviluppo")
        finto.assert_called_with(ALBERO, "sviluppo", 0, titolo="Promozione in main (automatica)")

    def test_un_errore_di_git_ferma(self):
        self.toppa(cp, "albero", side_effect=RuntimeError("conflitto"))
        self.assertEqual(cp.per_ramo("ai-house/X", "sviluppo").stato, cp.FERMO)
        self.assertEqual(cp.per_base("sviluppo").stato, cp.FERMO)


class PuliziaTest(Base):
    def test_elenco_rami_privati_vuoto_non_chiude_niente(self):
        chiusi = []

        def esegui(cmd, **kw):
            if cmd[:3] == ["gh", "pr", "close"]:
                chiusi.append(cmd[3])
            uscita = '[{"headRefName":"casa/a","createdAt":"2020-01-01T00:00:00Z"}]' if cmd[:3] == ["gh", "pr", "list"] else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=uscita, stderr="")
        self.assertEqual(cp.pulisci(esegui, adesso=1893456000), [])
        self.assertEqual(chiusi, [])

    def test_chiude_solo_le_pr_dei_rami_spariti(self):
        elenco = ('[{"headRefName":"sviluppo","createdAt":"2020-01-01T00:00:00Z"},{"headRefName":"casa/vivo","createdAt":"2020-01-01T00:00:00Z"},'
                  '{"headRefName":"casa/morto","createdAt":"2020-01-01T00:00:00Z"},{"headRefName":"casa/nuovo","createdAt":"2020-01-01T01:50:00Z"},'
                  '{"headRefName":"casa/senzadata"}]')
        chiusi = []

        def esegui(cmd, **kw):
            if cmd[:3] == ["gh", "pr", "close"]:
                chiusi.append(cmd[3])
            uscita = elenco if cmd[:3] == ["gh", "pr", "list"] else f"{COMMIT}\trefs/heads/ai-house/vivo"
            return subprocess.CompletedProcess(cmd, 0, stdout=uscita, stderr="")
        adesso = 1577844000  # 2020-01-01 02:00 UTC: «nuovo» ha 10 minuti, «senzadata» non ha data: restano aperte
        self.assertEqual(cp.pulisci(esegui, adesso=adesso), ["casa/morto"])
        self.assertEqual(chiusi, ["casa/morto"])
        self.assertEqual(cp.pulisci(risponde(1)), [])


class SessioniClaudeTest(Base):
    """Ordine S06: anche i rami ai/<nome> delle sessioni di Claude ricevono il verde della copia pubblica."""

    def test_ramo_di_sessione_ha_il_suo_ramo_nella_copia(self):
        self.assertEqual(cp.ramo_copia("ai/l01-colori-ruoli"), "casa/claude-l01-colori-ruoli")
        self.assertEqual(cp.ramo_copia("ai-house/x"), "casa/x")
        for strano in ("main", "sviluppo", "ai/", "ai/-x", "ai/a/b", "ai/a b", "claude/x", "ai"):
            with self.assertRaises(ValueError):
                cp.ramo_copia(strano)

    def _pulizia(self, vivi):
        elenco = ('[{"headRefName":"casa/claude-x","createdAt":"2020-01-01T00:00:00Z"},'
                  '{"headRefName":"casa/vecchio","createdAt":"2020-01-01T00:00:00Z"},'
                  '{"headRefName":"casa/a/b","createdAt":"2020-01-01T00:00:00Z"}]')  # nomi strani: saltati, mai errore
        chiusi, chiesti = [], []

        def esegui(cmd, **kw):
            if cmd[:3] == ["gh", "pr", "close"]:
                chiusi.append(cmd[3])
            if "ls-remote" in cmd:
                chiesti.append(cmd)
            uscita = elenco if cmd[:3] == ["gh", "pr", "list"] else "\n".join(f"{COMMIT}\trefs/heads/{r}" for r in vivi)
            return subprocess.CompletedProcess(cmd, 0, stdout=uscita, stderr="")
        return cp.pulisci(esegui, adesso=1577844000), chiusi, chiesti

    def test_pulisci_lascia_aperta_la_pr_finche_il_ramo_di_sessione_esiste(self):
        chiuse, chiusi, chiesti = self._pulizia(["ai/x", "ai-house/vecchio"])
        self.assertEqual((chiuse, chiusi), ([], []))
        self.assertIn("ai/*", chiesti[0])
        self.assertIn("ai-house/*", chiesti[0])

    def test_pulisci_chiude_la_pr_quando_il_ramo_di_sessione_non_c_e_piu(self):
        chiuse, chiusi, _ = self._pulizia(["ai-house/vecchio"])
        self.assertEqual((chiuse, chiusi), (["casa/claude-x"], ["casa/claude-x"]))

    def test_pulisci_non_chiude_se_c_e_un_ramo_della_casa_con_lo_stesso_nome_nella_copia(self):
        chiuse, chiusi, _ = self._pulizia(["ai-house/claude-x", "ai-house/vecchio"])
        self.assertEqual((chiuse, chiusi), ([], []))

    def test_la_prova_del_verde_si_scrive_anche_per_un_ramo_di_sessione(self):
        self.toppa(cp, "CASA", new=self.cartella)
        cp._PROVATI.update({"ai/l01-colori-ruoli": COMMIT, "ai-house/x": COMMIT, "main": COMMIT})  # K19: sha provato
        cp._scrivi_prova("ai/l01-colori-ruoli")
        cp._scrivi_prova("ai-house/x")
        cp._scrivi_prova("main")
        cartella = self.cartella / "runs" / "verde-pubblico"
        self.assertEqual((cartella / "l01-colori-ruoli.ok").read_text(encoding="utf-8").strip(), COMMIT)
        self.assertEqual((cartella / "x.ok").read_text(encoding="utf-8").strip(), COMMIT)
        self.assertEqual(sorted(p.name for p in cartella.iterdir()), ["l01-colori-ruoli.ok", "x.ok"])

    def test_il_comando_pr_risponde_anche_per_un_ramo_di_sessione(self):
        self.toppa(cp, "per_ramo", return_value=cp.Esito(cp.VERDE, "ok", 7))
        scrive = self.toppa(cp, "_scrivi_prova")
        self.toppa(cp, "_correggi_copertura")
        fuori = io.StringIO()
        with redirect_stdout(fuori), redirect_stderr(io.StringIO()):
            self.assertEqual(cp.main(["x", "pr", "ai/l01-colori-ruoli", "sviluppo"]), 0)
        self.assertEqual(fuori.getvalue().strip(), "True")
        scrive.assert_called_once_with("ai/l01-colori-ruoli")

    def test_albero_accetta_un_ramo_di_sessione(self):
        comandi = []

        def esegui(cmd, **kw):
            comandi.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=ALBERO + "\n", stderr="")
        self.toppa(cp.promuovi, "albero_filtrato", return_value="filtrato")
        self.assertEqual(cp.albero("sviluppo", "ai/l01-colori-ruoli", esegui), "filtrato")
        scarica = "+refs/heads/ai/l01-colori-ruoli:refs/remotes/origin/ai/l01-colori-ruoli"
        self.assertTrue(any(c[-1] == scarica and "fetch" in c for c in comandi))

class NumeroProvatoTest(Base):
    """Ordini K19 e K27: il foglietto del verde porta lo sha scaricato e provato, letto dal riferimento del ramo
    (refs/remotes/origin/<ramo>, mai FETCH_HEAD che un altro controllo può cambiare), mai quello del ramo locale."""

    PROVATO, LOCALE = "e" * 40, "f" * 40

    def git_finto(self, origin_risponde=True, comandi=None):
        def esegui(cmd, **kw):
            args = cmd[3:]
            if comandi is not None:
                comandi.append(args)
            if args[:2] == ["rev-parse", "refs/remotes/origin/ai/x"]:
                uscita = self.PROVATO
            elif args[0] == "rev-parse" and args[1] == "origin/ai/x":
                if not origin_risponde:
                    return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="unknown revision")
                uscita = self.PROVATO
            elif args[0] == "rev-parse" and args[1] == "ai/x":
                uscita = self.LOCALE
            elif args[0] == "merge-tree":
                uscita = "c" * 40
            else:
                uscita = "d" * 40
            return subprocess.CompletedProcess(cmd, 0, stdout=uscita, stderr="")
        return esegui

    def setUp(self):
        super().setUp()
        self.toppa(cp, "CASA", new=self.cartella)
        self.toppa(cp.promuovi, "albero_filtrato", return_value=ALBERO)
        self.prove = self.cartella / "runs" / "verde-pubblico"

    def test_con_origin_muto_e_ramo_locale_diverso_vale_lo_sha_provato(self):
        cp.albero("sviluppo", "ai/x", self.git_finto(origin_risponde=False))
        cp._scrivi_prova("ai/x")
        self.assertEqual((self.prove / "x.ok").read_text(encoding="utf-8").strip(), self.PROVATO)

    def test_senza_sha_ricordato_nessuna_prova(self):
        cp._scrivi_prova("ai/x")
        self.assertFalse(self.prove.exists())

    def test_caso_normale_come_oggi(self):
        cp.albero("sviluppo", "ai/x", self.git_finto())
        cp._scrivi_prova("ai/x")
        self.assertEqual((self.prove / "x.ok").read_text(encoding="utf-8").strip(), self.PROVATO)

    def test_nessun_comando_legge_fetch_head(self):
        comandi = []
        cp.albero("sviluppo", "ai/x", self.git_finto(comandi=comandi))
        self.assertFalse([c for c in comandi if any("FETCH_HEAD" in a for a in c)])
        self.assertIn(["fetch", "--quiet", "--no-write-fetch-head", "origin",
                       "+refs/heads/ai/x:refs/remotes/origin/ai/x"], comandi)
        self.assertIn(["fetch", "--quiet", "--no-write-fetch-head", "origin",
                       "+refs/heads/sviluppo:refs/remotes/origin/sviluppo"], comandi)
        self.assertEqual(cp._PROVATI["ai/x"], self.PROVATO)

    def test_se_il_foglietto_non_si_scrive_il_controllo_non_si_rompe(self):
        """Ordine S15: disco pieno o git che non risponde mentre si scrive la prova non devono fermare il controllo."""
        from tools import verde_pubblico_prova
        for errore in (OSError("disco pieno"), subprocess.SubprocessError("git muto")):
            with self.subTest(errore=errore):
                cp._PROVATI["ai/x"] = self.PROVATO
                scrivi = self.toppa(verde_pubblico_prova, "scrivi", side_effect=errore)
                cp._scrivi_prova("ai/x")  # non alza niente
                scrivi.assert_called_once_with(self.cartella, "x", self.PROVATO)


LUCCHETTO = ("error: cannot lock ref 'refs/remotes/origin/sviluppo': is at 1111111 but expected 2222222\n"
             " ! 2222222..1111111  sviluppo   -> origin/sviluppo  (unable to update local ref)\n")
LUCCHETTO_FILE = ("error: Unable to create '/casa/.git/refs/remotes/origin/sviluppo.lock': File exists.\n"
                  "Another git process seems to be running in this repository\n")

CONSIGLI = ("\nAnother git process seems to be running in this repository, e.g.\n"
            "an editor opened by 'git commit'. Please make sure all processes\n"
            "are terminated then try again. If it still fails, a git process\n"
            "may have crashed in this repository earlier:\n"
            "remove the file manually to continue.\n")
CONSIGLI = (CONSIGLI * 2)[:400]  # 400 caratteri di consigli, come quelli veri di git e anche di più
LUCCHETTO_LUNGO = "Unable to create '/x/y.lock': File exists.\n" + CONSIGLI


class FetchInsiemeTest(Base):
    """Ordine K33: due controlli partiti insieme non si fermano perché git ha la base «bloccata»."""

    def setUp(self):
        super().setUp()
        self.toppa(cp, "CASA", new=self.cartella)
        self.toppa(cp.promuovi, "albero_filtrato", return_value=ALBERO)
        self.dormito = []
        self.toppa(cp, "_aspetta", side_effect=self.dormito.append)

    def git_finto(self, errori):
        """`errori`: testi d'errore dati, uno per volta, ai primi `fetch`; poi i `fetch` riescono."""
        errori, comandi = list(errori), []

        def esegui(cmd, **kw):
            args = cmd[3:]
            comandi.append(args)
            if args[0] == "fetch" and errori:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr=errori.pop(0))
            return subprocess.CompletedProcess(cmd, 0, stdout="d" * 40, stderr="")
        esegui.comandi = comandi
        return esegui

    def fetch(self, esegui):
        return [c for c in esegui.comandi if c[0] == "fetch"]

    def test_base_bloccata_si_riprova_una_volta(self):
        for errore in (LUCCHETTO, LUCCHETTO_FILE):
            with self.subTest(errore=errore[:30]):
                self.dormito.clear()
                esegui = self.git_finto([errore])
                self.assertEqual(cp.albero("sviluppo", "ai/x", esegui), ALBERO)
                self.assertEqual(self.dormito, [2])
                self.assertEqual(len(self.fetch(esegui)), 3)  # base due volte, poi il ramo

    def test_due_volte_bloccata_vale_come_oggi(self):
        esegui = self.git_finto([LUCCHETTO, LUCCHETTO])
        with self.assertRaisesRegex(RuntimeError, "cannot lock ref"):
            cp.albero("sviluppo", "ai/x", esegui)
        self.assertEqual(self.dormito, [2])
        self.assertEqual(len(self.fetch(esegui)), 2)

    def test_due_volte_bloccata_risponde_attesa(self):
        esegui = self.git_finto([LUCCHETTO, LUCCHETTO])
        vero = cp.albero
        self.toppa(cp, "albero", side_effect=lambda base, ramo=None: vero(base, ramo, esegui))
        self.assertEqual(cp.per_ramo("ai/x", "sviluppo", attesa=0).stato, cp.FERMO)  # stampato come «Attesa»

    def test_un_errore_diverso_non_si_riprova(self):
        esegui = self.git_finto(["fatal: could not read from remote repository\n"])
        with self.assertRaisesRegex(RuntimeError, "could not read"):
            cp.albero("sviluppo", "ai/x", esegui)
        self.assertEqual(self.dormito, [])
        self.assertEqual(len(self.fetch(esegui)), 1)

    def test_ogni_fetch_non_scrive_l_appunto_comune(self):
        esegui = self.git_finto([LUCCHETTO])
        cp.albero("sviluppo", "ai/x", esegui)
        cp.albero("main", None, esegui)
        self.assertEqual(len(self.fetch(esegui)), 4)
        for comando in self.fetch(esegui):
            self.assertIn("--no-write-fetch-head", comando)

    def test_lucchetto_con_tanti_consigli_si_riprova_una_volta(self):
        """Ordine K37: «porta occupata» si decide sul testo intero di git, prima del taglio a 300 caratteri."""
        self.assertEqual(len(CONSIGLI), 400)
        esegui = self.git_finto([LUCCHETTO_LUNGO])
        self.assertEqual(cp.albero("sviluppo", "ai/x", esegui), ALBERO)
        self.assertEqual(self.dormito, [2])
        self.assertEqual(len(self.fetch(esegui)), 3)  # base due volte, poi il ramo

    def test_solo_i_consigli_non_si_riprova(self):
        esegui = self.git_finto([CONSIGLI])
        with self.assertRaises(RuntimeError):
            cp.albero("sviluppo", "ai/x", esegui)
        self.assertEqual(self.dormito, [])
        self.assertEqual(len(self.fetch(esegui)), 1)

    def test_nel_messaggio_resta_il_taglio(self):
        esegui = self.git_finto([LUCCHETTO_LUNGO, LUCCHETTO_LUNGO])
        with self.assertRaises(RuntimeError) as errore:
            cp.albero("sviluppo", "ai/x", esegui)
        self.assertLessEqual(len(str(errore.exception)), len("git fetch non riuscito: ") + 300)


class ElencoApprovatoTest(Base):
    """Ordine K18: l'elenco dei file pubblici lo decide la base già approvata, mai il lavoro da provare."""

    FRASE = "questo lavoro cambia l'elenco dei file pubblici: uso quello approvato"

    def g(self, cartella, *argomenti):
        return subprocess.run(["git", "-C", str(cartella), "-c", "user.name=t", "-c", "user.email=t@t.t", *argomenti],
                              capture_output=True, text=True, check=True).stdout.strip()

    def scrivi(self, nome, testo):
        percorso = self.casa / nome
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(testo, encoding="utf-8")

    def setUp(self):
        super().setUp()
        origine, self.casa = self.cartella / "origine.git", self.cartella / "casa"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "sviluppo", str(origine)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "sviluppo", str(self.casa)], check=True)
        self.g(self.casa, "remote", "add", "origin", str(origine))
        self.scrivi(promuovi_mod.MANIFESTO, "tools/\n")
        self.scrivi("tools/a.py", "x = 1\n")
        self.g(self.casa, "add", "-A")
        self.g(self.casa, "commit", "-qm", "base")
        self.g(self.casa, "push", "-q", "origin", "sviluppo")
        self.g(self.casa, "checkout", "-qb", "ai/allarga")
        self.scrivi("segreto.txt", "chiave\n")
        self.scrivi(promuovi_mod.MANIFESTO, "tools/\nsegreto.txt\n")
        self.g(self.casa, "add", "-A")
        self.g(self.casa, "commit", "-qm", "allarga l'elenco")
        self.g(self.casa, "push", "-q", "origin", "ai/allarga")
        self.g(self.casa, "checkout", "-q", "sviluppo")
        self.g(self.casa, "checkout", "-qb", "ai/normale")
        self.scrivi("tools/b.py", "y = 2\n")
        self.g(self.casa, "add", "-A")
        self.g(self.casa, "commit", "-qm", "normale")
        self.g(self.casa, "push", "-q", "origin", "ai/normale")
        self.g(self.casa, "checkout", "-q", "sviluppo")
        self.toppa(cp, "CASA", new=self.casa)

    def albero(self, *argomenti):
        errori = io.StringIO()
        with redirect_stderr(errori):
            risultato = cp.albero(*argomenti)
        return risultato, errori.getvalue()

    def come_oggi(self, ramo=None):
        """Il risultato di prima dell'ordine: l'elenco letto dall'albero stesso."""
        intero = "origin/sviluppo"
        if ramo:
            intero = self.g(self.casa, "merge-tree", "--write-tree", intero, f"origin/{ramo}").splitlines()[0]
        with contextlib.chdir(self.casa):
            return promuovi_mod.albero_filtrato(intero)

    def test_un_lavoro_che_allarga_l_elenco_non_manda_il_file_in_pubblico(self):
        risultato, errori = self.albero("sviluppo", "ai/allarga")
        self.assertNotIn("segreto.txt", self.g(self.casa, "ls-tree", "-r", "--name-only", risultato).split())
        self.assertIn(self.FRASE, errori)

    def test_un_lavoro_normale_resta_come_oggi(self):
        risultato, errori = self.albero("sviluppo", "ai/normale")
        self.assertEqual(risultato, self.come_oggi("ai/normale"))
        self.assertIn("tools/b.py", self.g(self.casa, "ls-tree", "-r", "--name-only", risultato).split())
        self.assertNotIn(self.FRASE, errori)

    def test_senza_ramo_resta_come_oggi(self):
        risultato, errori = self.albero("sviluppo")
        self.assertEqual(risultato, self.come_oggi())
        self.assertNotIn(self.FRASE, errori)

    def test_la_base_puo_essere_solo_un_ramo_approvato(self):
        """Correzione del controllore (PR 823): con base = un altro lavoro l'elenco tornerebbe a deciderlo un lavoro."""
        for base, ramo in (("ai/allarga", "ai/normale"), ("ai/allarga", "ai/allarga"), ("ai/allarga", None),
                           ("ai-house/x", "ai/normale")):
            with self.subTest(base=base, ramo=ramo), self.assertRaisesRegex(ValueError, "base"):
                cp.albero(base, ramo, esegui=solleva)  # si ferma prima di chiedere qualunque cosa a git
        self.assertEqual(cp.per_ramo("ai/normale", "ai/allarga", attesa=0).stato, cp.FERMO)
        self.assertEqual(cp.per_base("ai/allarga").stato, cp.FERMO)
        for base in cp.BASI_APPROVATE:
            self.g(self.casa, "push", "-q", "origin", "sviluppo:" + base)
            self.assertNotIn("segreto.txt", self.g(self.casa, "ls-tree", "-r", "--name-only",
                                                   self.albero(base, "ai/allarga")[0]).split())

    def test_due_controlli_insieme_non_si_scambiano_il_numero(self):
        """Ordine K27: mentre un controllo scarica ai/allarga, il vicino scarica ai/normale nella stessa cartella."""
        def esegui(cmd, **kw):
            r = subprocess.run(cmd, **kw)
            if "fetch" in cmd and cmd[-1].startswith("+refs/heads/ai/allarga:"):
                self.g(self.casa, "fetch", "-q", "origin", "ai/normale")  # il vicino: ora FETCH_HEAD è suo
            return r

        with redirect_stderr(io.StringIO()):
            cp.albero("sviluppo", "ai/allarga", esegui)
        vero = self.g(self.casa, "ls-remote", "origin", "refs/heads/ai/allarga").split()[0]
        vicino = self.g(self.casa, "rev-parse", "origin/ai/normale")
        self.assertEqual(self.g(self.casa, "rev-parse", "FETCH_HEAD"), vicino)  # lo scambio è davvero avvenuto
        self.assertEqual(cp._PROVATI["ai/allarga"], vero)
        with redirect_stderr(io.StringIO()):
            cp.albero("sviluppo", "ai/normale")
        self.assertEqual((cp._PROVATI["ai/allarga"], cp._PROVATI["ai/normale"]), (vero, vicino))

    def test_promuovi_legge_l_elenco_da_dove_gli_si_dice(self):
        intero = self.g(self.casa, "merge-tree", "--write-tree", "origin/sviluppo", "origin/ai/allarga").splitlines()[0]
        with contextlib.chdir(self.casa):
            stretto = promuovi_mod.albero_filtrato(intero, manifesto_da="origin/sviluppo")
            largo = promuovi_mod.albero_filtrato(intero)
        self.assertNotIn("segreto.txt", self.g(self.casa, "ls-tree", "-r", "--name-only", stretto).split())
        self.assertIn("segreto.txt", self.g(self.casa, "ls-tree", "-r", "--name-only", largo).split())


class ComandoTest(Base):
    def lancia(self, *argomenti):
        fuori = io.StringIO()
        with redirect_stdout(fuori), redirect_stderr(io.StringIO()):
            codice = cp.main(["x", *argomenti])
        return codice, fuori.getvalue().strip()

    def test_attivi_pr_e_base(self):
        self.toppa(cp, "attivi", return_value=False)
        self.assertEqual(self.lancia("attivi")[0], 1)
        ramo = self.toppa(cp, "per_ramo", return_value=cp.Esito(cp.VERDE, "ok", 7))
        self.assertEqual(self.lancia("pr", "ai-house/X", "sviluppo"), (0, "True"))
        ramo.return_value = cp.Esito(cp.FERMO, "no")
        self.assertEqual(self.lancia("pr", "ai-house/X", "sviluppo"), (0, "Attesa"))
        base = self.toppa(cp, "per_base", return_value=cp.Esito(cp.ROSSO, "no"))
        self.assertEqual(self.lancia("base", "sviluppo", "--aspetta"), (0, "failure"))
        base.assert_called_with("sviluppo", cp.SECONDI_ATTESA)

    def test_chiudi_pulisci_e_uso(self):
        chiude = self.toppa(cp, "chiudi", return_value=True)
        self.assertEqual(self.lancia("chiudi", "ai-house/X")[0], 0)
        chiude.side_effect = ValueError("no")
        self.assertEqual(self.lancia("chiudi", "main")[0], 1)
        pulisce = self.toppa(cp, "pulisci", return_value=[])
        self.assertEqual(self.lancia("pulisci"), (0, "PR chiuse nella copia: nessuna"))
        pulisce.side_effect = RuntimeError("rete")
        self.assertEqual(self.lancia("pulisci")[0], 1)
        self.assertEqual(self.lancia("boh")[0], 2)


class AvvioTest(Base):
    def test_lanciato_da_riga_di_comando_senza_argomenti_spiega_l_uso(self):
        with mock.patch("sys.argv", ["x"]), redirect_stderr(io.StringIO()) as fuori, \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_path(cp.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
        self.assertIn("pulisci", fuori.getvalue())

    def test_il_conflitto_ha_un_esito_suo(self):
        self.toppa(cp, "albero", side_effect=cp.ConflittoUnione("CONFLICT (content): Merge conflict in tools/a.py"))
        esito = cp.per_ramo("ai-house/X", "sviluppo")
        self.assertEqual(esito.stato, cp.CONFLITTO)
        self.assertIn("sviluppo", esito.motivo)
        self.assertIn("tools/a.py", esito.motivo)


class CasaTest(Base):
    """I due punti della sessione: l'attesa e il report di Sonar."""

    REPORT = {"quality_gate": "OK", "bugs": 0, "vulnerabilities": 0, "issues_total": 0, "issues": [],
              "failed_conditions": []}

    def setUp(self):
        super().setUp()
        self.ctx = qa_tools.ToolContext(project_path=self.cartella, sonar={"project_key": "privato"},
                                        github={"repo": cp.REPO_PRIVATO, "base_branch": "sviluppo"},
                                        branch="ai-house/X", pr_number=724)
        os.environ.update({cp.VARIABILE: "1", "SONAR_TOKEN": "t"})
        self.copia = self.toppa(cp, "per_ramo", return_value=cp.Esito(cp.VERDE, "ok", 7, True))
        self.toppa(qa_tools.ramo_base, "scelto", return_value="sviluppo")
        self.foto = self.toppa(qa_tools, "_sonar_snapshot", return_value=dict(self.REPORT))

    def test_il_report_viene_dalla_copia(self):
        report = qa_tools.test_code_quality_sonar(self.ctx)
        self.assertTrue(report["passed"])
        self.assertEqual(report["project_key"], cp.PROGETTO)
        self.assertIn("pullRequest=7", report["dashboard"])
        self.assertEqual(self.foto.call_args.args[3:], (cp.PROGETTO, {"pullRequest": "7"}))

    def test_senza_analisi_o_con_ci_rossa_non_passa(self):
        self.copia.return_value = cp.Esito(cp.FERMO, "scanner")
        self.assertIn("scanner", qa_tools.test_code_quality_sonar(self.ctx)["infra_error"])
        self.copia.return_value = cp.Esito(cp.ROSSO, "prove rosse", 7, True)
        self.assertIn("prove rosse", qa_tools.test_code_quality_sonar(self.ctx)["infra_error"])

    def test_attesa_della_sessione(self):
        self.toppa(qa_tools, "_github_repo", return_value=object())
        privata = self.toppa(qa_tools, "_wait_sonar_check")
        esito = qa_tools.github_automation_tool(self.ctx, "wait_sonar_check", sha=COMMIT)
        self.assertEqual((esito["ok"], esito["conclusion"]), (True, "success"))
        self.copia.return_value = cp.Esito(cp.ROSSO, "gate", 7, True)
        self.assertEqual(qa_tools.github_automation_tool(self.ctx, "wait_sonar_check", sha=COMMIT)["conclusion"], "failure")
        self.copia.return_value = cp.Esito(cp.ATTESA, "lenta")
        self.assertIn("lenta", qa_tools.github_automation_tool(self.ctx, "wait_sonar_check", sha=COMMIT)["error"])
        privata.assert_not_called()

    def test_il_conflitto_torna_al_developer(self):
        self.copia.return_value = cp.Esito(cp.CONFLITTO, "Il ramo è in conflitto con sviluppo: Merge conflict in a.py.")
        self.toppa(qa_tools, "_github_repo", return_value=object())
        attesa = qa_tools.github_automation_tool(self.ctx, "wait_sonar_check", sha=COMMIT)
        self.assertEqual((attesa["ok"], attesa["conclusion"]), (True, "conflict"))
        report = qa_tools.test_code_quality_sonar(self.ctx)
        self.assertFalse(report["passed"])
        self.assertNotIn("infra_error", report)
        self.assertEqual(report["pull_request"], 724)
        self.assertIn("a.py", report["note"])
        self.assertIn("origin/sviluppo", report["note"])
        self.assertEqual(report["conflitto"], "sviluppo")
        self.foto.assert_not_called()


class ElencoCheMancaEAttesaTest(unittest.TestCase):
    def test_elenco_che_li_non_c_e_vale_none(self):
        self.assertIsNone(cp._elenco_di("albero", risponde(128, errore="fatal: path does not exist")))
        self.assertEqual(cp._elenco_di("albero", risponde(0, testo="abc123\n")), "abc123")

    def test_l_attesa_dorme_i_secondi_chiesti(self):
        with mock.patch.object(cp.time, "sleep") as dorme:
            cp._aspetta(7)
        dorme.assert_called_once_with(7)


if __name__ == "__main__":
    unittest.main()
