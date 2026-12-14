"""Prove del recinto (ordine K03).

Il recinto chiude il codice scritto dai modelli: niente rete, niente chiavi, si scrive solo
nella cartella del lavoro e in una cartella temporanea. Le prove «vere» girano solo sul Mac,
dove c'è `sandbox-exec`; altrove si saltano e dicono perché (il recinto per Linux è l'ordine O05).
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import recinto, safe_shell, revisore_controlli, scarico_pacchetti, workspace
from tools.exit_criteria import run_exit_criteria

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
# Una casa che non sta nella cartella provvisoria in comune, su nessun computer (non viene creata).
CASA_DAL_POSTO_FISSO = str(Path(os.sep) / "casa-di-prova")
PERCHE_SALTO = ("il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05, "
                "e fino ad allora la casa lì si rifiuta di far girare il codice dei modelli")


class ProfiloTest(unittest.TestCase):
    """Le regole scritte nel profilo: si leggono anche su Linux."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa_utente = self.tmp / "utente"
        self.casa = self.tmp / "casa"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.lavoro.mkdir(parents=True)
        self.profilo = recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                            casa=self.casa)

    def test_niente_rete(self):
        self.assertIn("(deny network*)", self.profilo)
        self.assertNotIn("(allow network", self.profilo)

    def test_chiavi_dell_utente_nascoste(self):
        for nome in (".ssh", ".config", ".aws", ".gnupg"):
            self.assertIn(f'(subpath "{(self.casa_utente / nome).resolve()}")', self.profilo)

    # --- K42: tutta la cartella personale è chiusa, si riapre solo quello che serve ----------

    def profilo_con(self, percorso):
        # il Python che lancia le prove sta in un posto diverso su ogni computer: qui uno di sistema
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            return recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                        casa=self.casa, percorso=percorso)

    def test_tutta_la_cartella_personale_e_chiusa(self):
        chiusa = f'(deny file-read* (subpath "{self.casa_utente.resolve()}"))'
        self.assertIn(chiusa, self.profilo)
        # il codice della casa si riapre dopo, e le sue parti private si richiudono dopo ancora
        casa = f'(allow file-read* (subpath "{self.casa.resolve()}")'
        private = f'(deny file-read* (subpath "{(self.casa / "runs").resolve()}")'
        self.assertLess(self.profilo.index(chiusa), self.profilo.index(casa))
        self.assertLess(self.profilo.index(casa), self.profilo.index(private))

    def test_gli_strumenti_del_path_sotto_la_cartella_personale_si_riaprono_in_sola_lettura(self):
        u = self.casa_utente.resolve()
        profilo = self.profilo_con(os.pathsep.join([
            str(u / ".nvm" / "versions" / "node" / "v22" / "bin"), "/usr/bin", str(u / ".pyenv" / "shims"),
            str(u / "bin")]))
        chiusa = profilo.index(f'(deny file-read* (subpath "{u}"))')
        # la cartella dello strumento (quella che contiene «bin»), e le cartelle del PATH così come sono
        riaperture = (f'(allow file-read* (subpath "{self.casa.resolve()}") (subpath "{u}/.nvm/versions/node/v22") '
                      f'(subpath "{u}/.pyenv/shims") (subpath "{u}/bin"))')
        self.assertIn(riaperture, profilo)
        self.assertGreater(profilo.index(riaperture), chiusa)
        # in sola lettura: nessuna regola di scrittura le nomina
        for riga in profilo.splitlines():
            if "file-write*" in riga:
                self.assertNotIn(".nvm", riga)
                self.assertNotIn(".pyenv", riga)
        # le cartelle sopra lo strumento si attraversano (si vede che ci sono, non cosa contengono)
        for sopra in (u / ".nvm", u / ".nvm" / "versions" / "node"):
            self.assertIn(f'(literal "{sopra}")', profilo)
        # i divieti sulle parti private, sulle chiavi e sui .env restano dopo le riaperture
        for dopo in (f'(subpath "{(self.casa / "runs").resolve()}")', f'(subpath "{u}/.ssh")', '(regex #"\\.env'):
            self.assertGreater(profilo.index(dopo), profilo.index(riaperture), dopo)

    def test_le_cartelle_del_path_che_non_si_riaprono(self):
        u = self.casa_utente.resolve()
        profilo = self.profilo_con(os.pathsep.join([
            str(u / "Library" / "pnpm"), str(u / "Library" / "Python" / "3.9" / "bin"),  # ~/Library resta chiusa
            str(u / ".ssh" / "bin"), str(u / ".config" / "attrezzo" / "bin"),            # le chiavi mai
            str(u), "", ".", "relativa/bin", "~/bin",                                    # né tutta, né a caso
            str(u / ".orbstack" / "bin")]))                                              # accanto ci sono chiavi
        permessi = [r for r in profilo.splitlines() if r.startswith("(allow file-read*")]
        for nome in (f"{u}/Library", f"{u}/.ssh", f"{u}/.config", "relativa"):
            self.assertFalse([r for r in permessi if nome in r], nome)
        self.assertFalse([r for r in permessi if f'(subpath "{u}")' in r])
        # una «bin» che sta subito dentro una cartella della cartella personale: si apre solo lei,
        # non la cartella che la contiene (lì accanto stanno spesso chiavi e impostazioni)
        self.assertTrue([r for r in permessi if f'(subpath "{u}/.orbstack/bin")' in r])
        self.assertNotIn(f'(subpath "{u}/.orbstack")', profilo)

    def test_il_python_che_fa_girare_la_casa_resta_leggibile(self):
        # Quando la casa è una copia di lavoro il suo Python (.venv) sta nella casa vera, sotto la
        # cartella personale e fuori dal PATH: senza riaprirlo i controlli nel recinto non partono.
        u = self.casa_utente.resolve()
        with mock.patch.object(sys, "prefix", str(u / "casa-vera" / ".venv")), \
                mock.patch.object(sys, "base_prefix", str(u / "Library" / "python-di-base")):
            profilo = recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=u, casa=self.casa,
                                           percorso="/usr/bin")
        self.assertIn(f'(subpath "{u}/casa-vera/.venv"))', profilo)
        self.assertNotIn("python-di-base", profilo)  # ~/Library resta chiusa

    def test_senza_strumenti_nel_path_si_riapre_solo_la_casa(self):
        # /usr/bin e /bin stanno già nelle cartelle di sistema: non si ripetono
        profilo = self.profilo_con("/usr/bin:/bin")
        self.assertIn(f'(allow file-read* (subpath "{self.casa.resolve()}"))\n', profilo)

    def test_gli_strumenti_del_path_fuori_dalla_cartella_personale(self):
        # K41: con «tutto vietato» anche gli strumenti fuori dalla cartella personale vanno riaperti.
        profilo = self.profilo_con("/opt/homebrew/bin:/opt/bin:/attrezzi/java/21/bin:/:/usr/local/bin")
        riaperti = next(r for r in profilo.splitlines() if r.startswith(f'(allow file-read* (subpath "{self.casa.resolve()}")'))
        self.assertIn('(subpath "/opt/homebrew") (subpath "/opt/bin") (subpath "/attrezzi/java/21")', riaperti)
        self.assertNotIn('(subpath "/")', profilo)           # mai la radice
        self.assertNotIn('(subpath "/usr/local")', riaperti)  # sta già in /usr
        # accanto ai programmi di Homebrew ci sono i dati dei suoi servizi: richiusi subito dopo
        dati = '(deny file-read* (subpath "/usr/local/var") (subpath "/opt/homebrew/var"))'
        self.assertGreater(profilo.index(dati), profilo.index(riaperti))

    def test_una_cartella_che_contiene_la_cartella_personale_non_si_riapre(self):
        u = self.casa_utente.resolve()
        profilo = self.profilo_con(f"{u.parent}:{u.parent.parent}:{u}")
        self.assertNotIn(f'(subpath "{u.parent}")', profilo.replace(f'(subpath "{u.parent}/', ""))

    def test_il_path_si_legge_dall_ambiente_di_chi_chiama(self):
        u = self.casa_utente.resolve()
        riapertura = f'(subpath "{u}/attrezzi/nodo")'
        with mock.patch.dict(os.environ, {"PATH": f"{u}/attrezzi/nodo/bin:/usr/bin"}):
            self.assertIn(riapertura, recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria",
                                                           casa_utente=u, casa=self.casa))
            # `comando` e `chiuso` passano il PATH scelto da chi chiama, se c'è
            with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True), \
                    mock.patch.object(recinto, "_case_utente", return_value=[u]):
                opzioni = {"provvisoria": self.tmp / "provvisoria"}
                self.assertIn(riapertura, recinto.comando("true", self.lavoro, "darwin", **opzioni)[2])
                self.assertNotIn(riapertura, recinto.comando("true", self.lavoro, "darwin", percorso="/usr/bin",
                                                             **opzioni)[2])
                with recinto.chiuso("true", self.lavoro, "darwin", percorso=f"{u}/altro/x/bin") as dentro:
                    self.assertIn(f'(subpath "{u}/altro/x")', dentro.argv[2])
                    self.assertNotIn(riapertura, dentro.argv[2])
        with mock.patch.dict(os.environ, clear=True):  # senza PATH: nessuna riapertura
            self.assertNotIn("attrezzi", recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria",
                                                              casa_utente=u, casa=self.casa))

    # --- K41: si parte da «tutto vietato» e si aprono solo le porte che servono ----------------

    def test_il_profilo_parte_da_tutto_vietato(self):
        self.assertTrue(self.profilo.startswith("(version 1)\n(deny default)\n"), self.profilo[:80])
        self.assertNotIn("(allow default)", self.profilo)

    def test_le_porte_aperte_sono_solo_quelle_in_elenco(self):
        # Chi apre una porta nuova deve aggiungerla qui: così nessuna si apre per distrazione.
        import re
        aperte = set()
        for riga in self.profilo.splitlines():
            if riga.startswith("(allow "):
                aperte.update(re.match(r"\(allow ((?:[a-z*-]+ ?)+)", riga).group(1).split())
        self.assertEqual(aperte, {"process-fork", "process-exec", "file-map-executable", "signal", "sysctl-read",
                                  "ipc-posix-sem", "process-info*", "file-read*", "file-read-metadata", "file-write*"})
        for porta in recinto.OPERAZIONI_DI_BASE:
            self.assertIn(porta + "\n", self.profilo)

    def test_nessuna_porta_e_aperta_a_tutto(self):
        # letture e scritture hanno sempre un posto preciso; i segnali e le notizie sui programmi solo ai propri figli
        for riga in self.profilo.splitlines():
            if riga.startswith(("(allow file-read", "(allow file-write")):
                self.assertRegex(riga, r'^\(allow [a-z* -]+ \((subpath|literal) "/', riga)
        self.assertIn("(allow signal (target same-sandbox))", self.profilo)
        self.assertNotIn("(allow signal)", self.profilo)
        self.assertIn("(deny process-info*)\n(allow process-info* (target same-sandbox))", self.profilo)
        self.assertNotIn('(subpath "/dev")', self.profilo)  # di /dev solo i file che servono, non il terminale né i dischi
        self.assertNotIn("/dev/tty", self.profilo)
        for chiuso in ("(deny iokit-get-properties)", "(deny nvram*)"):
            self.assertIn(chiuso, self.profilo)

    def test_nessun_servizio_del_mac_e_aperto(self):
        self.assertEqual(recinto.SERVIZI_APERTI, ())
        self.assertNotIn("(allow mach-lookup", self.profilo)
        # se un giorno ne servisse uno: aperto per nome, e i citofoni restano vietati dopo di lui
        with mock.patch.object(recinto, "SERVIZI_APERTI", ("com.esempio.servizio",)):
            profilo = self.profilo_con("/usr/bin")
        aperto = '(allow mach-lookup (global-name "com.esempio.servizio"))'
        self.assertIn(aperto, profilo)
        self.assertGreater(profilo.index("(deny mach-lookup "), profilo.index(aperto))

    def test_i_divieti_di_prima_restano_come_seconda_difesa(self):
        for divieto in ("(deny network*)", "(deny mach-lookup ", "(deny process-exec ", "(deny job-creation)",
                        "(deny file-write*)", f'(deny file-read* (subpath "{self.casa_utente.resolve()}"))'):
            self.assertIn(divieto, self.profilo)
            # stanno dopo le porte di base: nel profilo vince l'ultima regola
            self.assertGreater(self.profilo.index(divieto), self.profilo.index("(allow sysctl-read)"))

    def test_le_cartelle_di_sistema_si_leggono_e_non_si_scrivono(self):
        for cartella in ("/System", "/usr", "/bin", "/private/etc"):
            self.assertIn(f'(subpath "{cartella}")', self.profilo)
        for riga in self.profilo.splitlines():
            if "file-write*" in riga and riga.startswith("(allow"):
                self.assertNotIn('"/System"', riga)
                self.assertNotIn('"/usr"', riga)

    def test_parti_private_della_casa_nascoste(self):
        for nome in ("runs", "databases", "house-config.json"):
            self.assertIn(str((self.casa / nome).resolve()), self.profilo)

    def test_file_env_nascosti_ovunque(self):
        # B95 e K83: i nomi che cominciano con .env e quelli che finiscono proprio in .env
        self.assertIn('(deny file-read* (regex #"/\\.env(\\.[^/]*)?$") (regex #"\\.env$"))', self.profilo)

    def test_si_scrive_solo_nel_lavoro_e_nella_provvisoria_del_comando(self):
        self.assertIn("(deny file-write*)", self.profilo)
        scrittura = self.profilo.index("(deny file-write*)")
        permessi = self.profilo.index(f'(subpath "{self.lavoro.resolve()}")', scrittura)
        self.assertGreater(permessi, scrittura)
        self.assertIn(f'(allow file-read* file-write* (subpath "{self.lavoro.resolve()}") '
                      f'(subpath "{(self.tmp / "provvisoria").resolve()}"))', self.profilo)

    def test_la_cartella_provvisoria_dell_utente_non_c_e(self):
        # K43: la $TMPDIR vera è in comune con la casa e con ogni altro programma: non si apre.
        vera = Path(tempfile.gettempdir()).resolve()
        self.assertNotIn(f'(subpath "{vera}")', self.profilo)
        for cartella in ("/private/var/folders", "/private/tmp", "/private/var/tmp"):
            self.assertIn(f'(subpath "{cartella}")', self.profilo)
        # le cartelle comuni si chiudono in lettura prima di riaprire il lavoro e la provvisoria
        self.assertGreater(self.profilo.index("(allow file-read* file-write*"),
                           self.profilo.index('(deny file-read* (subpath "/private/var/folders")'))

    def test_la_memoria_dei_controlli_si_legge_ma_non_si_scrive(self):
        from tools import cache_controlli
        cache = str(cache_controlli.cartella_cache("mypy").parent.resolve())
        self.assertIn(f'(allow file-read* (subpath "{cache}"))', self.profilo)
        permesso = [r for r in self.profilo.splitlines() if r.startswith("(allow file-read* file-write* (subpath")]
        self.assertEqual(len(permesso), 1)
        self.assertNotIn(cache, permesso[0])

    def test_le_chiavi_restano_chiuse_anche_dentro_le_cartelle_permesse(self):
        # In un profilo vince l'ultima regola: i divieti sulle chiavi vanno dopo i permessi.
        permessi = self.profilo.index(f'(subpath "{self.lavoro.resolve()}")')
        chiavi = self.profilo.index(f'(subpath "{(self.casa_utente / ".ssh").resolve()}")')
        self.assertGreater(chiavi, permessi)

    def test_la_macchina_di_git_non_si_tocca(self):
        self.assertIn(f'(deny file-write* (subpath "{(self.lavoro / ".git").resolve()}"))', self.profilo)

    def test_virgolette_nei_percorsi_non_rompono_il_profilo(self):
        strano = self.tmp / 'a"b\\c'
        strano.mkdir()
        profilo = recinto._profilo_mac(strano, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                       casa=self.casa)
        self.assertIn('a\\"b\\\\c', profilo)

    def test_niente_citofono_verso_i_programmi_del_mac(self):
        for servizio in ("com.apple.coreservices.launchservicesd", "com.apple.SecurityServer",
                         "com.apple.pasteboard.1", "com.apple.coreservices.appleevents"):
            self.assertIn(f'(global-name "{servizio}")', self.profilo)
        self.assertIn("(deny mach-lookup ", self.profilo)
        for programma in ("/usr/bin/open", "/usr/bin/" + "osascript", "/bin/launchctl", "/usr/bin/security", "/usr/bin/pbpaste"):
            self.assertIn(f'(literal "{programma}")', self.profilo)
        self.assertIn("(deny process-exec ", self.profilo)
        self.assertIn("(deny job-creation)", self.profilo)  # anche una copia di launchctl

    def test_nessuna_regola_apre_la_rete_neanche_per_le_installazioni(self):
        # K40: i pacchetti li scarica la casa da fuori; nel recinto la porta di internet non si apre mai.
        scorta = self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        profilo = recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                       casa=self.casa, scorta=scorta)
        for testo in (self.profilo, profilo):
            self.assertIn("(deny network*)", testo)
            self.assertNotIn("(allow network", testo)
            self.assertNotIn("443", testo)

    def test_la_scorta_si_legge_ma_non_si_scrive(self):
        scorta = self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        profilo = recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                       casa=self.casa, scorta=scorta)
        regola = f'(allow file-read* (subpath "{scorta.resolve()}"))'
        self.assertIn(regola, profilo)
        # dopo il divieto sulle parti private della casa (runs), che altrimenti la nasconderebbe
        self.assertGreater(profilo.index(regola), profilo.index("(deny file-read* (subpath"))
        self.assertNotIn(f'file-write* (subpath "{scorta.resolve()}")', profilo)

    def test_il_parametro_rete_non_esiste_piu(self):
        with self.assertRaises(TypeError):
            recinto.comando("true", self.lavoro, rete=True, provvisoria=self.tmp / "p")
        with self.assertRaises(TypeError):
            recinto._profilo_mac(self.lavoro, self.tmp / "p", rete=True)


class ProfiloIdenticoTest(unittest.TestCase):
    """S10: il profilo del Mac resta identico, lettera per lettera, a quello di prima della modifica.

    Le impronte sono state prese dal profilo di `sviluppo` 888d69e (prima di S10), con le stesse cartelle finte,
    e rifatte apposta da K43 (provvisoria privata per comando, cartelle provvisorie comuni chiuse, memoria di
    mypy in sola lettura) e da K42 (tutta la cartella personale chiusa, riaperti solo la casa e gli strumenti del
    PATH). Se cambia anche una sola lettera del profilo, l'impronta cambia e la prova diventa rossa."""

    # K40 (sessione L68): senza scorta il profilo è identico a quello di prima (stessa impronta di
    # «senza rete»); il profilo che apriva la porta 443 non c'è più, al suo posto quello con la scorta
    # dei pacchetti in sola lettura. K43 (sessione L89): impronte rifatte apposta per la provvisoria privata.
    # K42 (sessione L69): impronte rifatte apposta, il recinto ora chiude tutta la cartella personale.
    # K41 (sessione L69): impronte rifatte apposta, il recinto ora parte da «tutto vietato».
    # B95 (sessione L198): impronte rifatte apposta, chiusi per nome anche la chiave di Telegram, i file
    # sciolti con le password e ogni nome che finisce in .env.
    # K83 (sessione L246): impronte rifatte apposta, la regola dei .env torna a due regole semplici:
    # i nomi che cominciano con .env e quelli che finiscono proprio in .env (jest.env.js si legge).
    PATH_FINTO = ("/recinto-prova/utente/.nvm/versions/node/v22/bin:/recinto-prova/utente/.orbstack/bin:"
                  "/opt/homebrew/bin:/usr/bin:/bin")
    SCORTA = Path("/recinto-prova/casa/runs/s1/lavoro.scorta-pacchetti")
    PRIMA = {None: "270064babfa52f4aa1ce1e70ff64e6f1db137be6ab920bb8b25b5c5ef0753e21",
             SCORTA: "4b8647eca8f84b785c4916f2f6c0e625414472064da63f0db0b9d14068244072"}

    def test_il_profilo_del_mac_non_cambia(self):
        import hashlib
        from tools import cache_controlli
        finta = Path("/recinto-prova")  # cartelle che non esistono: lo stesso testo sul Mac e su Linux
        with mock.patch.object(cache_controlli, "cartella_cache", return_value=finta / "cache" / "mypy"):
            for scorta, impronta in self.PRIMA.items():
                # il Python che lancia le prove sta in un posto diverso su ogni computer: qui uno di sistema
                with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
                    profilo = self.profilo_finto(finta, scorta)
                self.assertEqual(hashlib.sha256(profilo.encode()).hexdigest(), impronta, profilo)

    def profilo_finto(self, finta, scorta):
        return recinto._profilo_mac(finta / "casa" / "runs" / "s1" / "lavoro", finta / "temp", scorta=scorta,
                                    casa_utente=finta / "utente", casa=finta / "casa", percorso=self.PATH_FINTO)


class ComandoTest(unittest.TestCase):
    """Come viene avvolto il comando, e il rifiuto quando il recinto manca."""

    def setUp(self):
        # Una cartella di lavoro tutta nuova: /tmp fisso conterrebbe la casa se la copia sta lì.
        self.lavoro = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)

        self.provvisoria = self.lavoro / "p"
        self.variabili = [f"TMPDIR={self.provvisoria.resolve()}", f"TMP={self.provvisoria.resolve()}",
                          f"TEMP={self.provvisoria.resolve()}"]

    def test_sul_mac_il_comando_passa_da_sandbox_exec(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True):
            argv = recinto.comando("echo ciao", self.lavoro, provvisoria=self.provvisoria, piattaforma="darwin")
        self.assertEqual(argv[:2], [recinto.PROGRAMMA_MAC, "-p"])
        self.assertEqual(argv[3:], ["/usr/bin/env", *self.variabili, "/bin/sh", "-c", "echo ciao"])

    def test_una_lista_resta_una_lista(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True):
            argv = recinto.comando(["git", "status"], self.lavoro, provvisoria=self.provvisoria, piattaforma="darwin")
        self.assertEqual(argv[3:], ["/usr/bin/env", *self.variabili, "git", "status"])

    def test_senza_sandbox_exec_rifiuta(self):
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=False):
            with self.assertRaises(recinto.RecintoMancante):
                recinto.comando("echo ciao", self.lavoro, provvisoria=self.provvisoria, piattaforma="darwin")

    def test_su_linux_rifiuta_finche_non_arriva_o05(self):
        with self.assertRaises(recinto.RecintoMancante) as errore:
            recinto.comando("echo ciao", self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")
        self.assertIn("O05", str(errore.exception))


class ProvvisoriaPrivataTest(unittest.TestCase):
    """K43: ogni comando nel recinto ha una cartella provvisoria solo sua, buttata alla fine."""

    def setUp(self):
        self.lavoro = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)
        patcher = mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_il_profilo_ha_la_provvisoria_del_comando_e_non_la_tmpdir_vera(self):
        vera = str(Path(tempfile.gettempdir()).resolve())
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
            profilo = dentro.argv[2]
            self.assertIn(f'(subpath "{dentro.provvisoria}")', profilo)
            self.assertNotIn(f'(subpath "{vera}")', profilo)

    def test_due_chiamate_due_cartelle_diverse(self):
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as uno, \
                recinto.chiuso("true", self.lavoro, piattaforma="darwin") as due:
            self.assertNotEqual(uno.provvisoria, due.provvisoria)
            self.assertTrue(uno.provvisoria.is_dir() and due.provvisoria.is_dir())
            self.assertNotIn(str(uno.provvisoria), due.argv[2])

    def test_alla_fine_la_cartella_non_c_e_piu(self):
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
            (dentro.provvisoria / "resto").write_text("x")
            (dentro.casa_finta / "resto").write_text("x")
        self.assertFalse(dentro.provvisoria.exists())

    def test_anche_con_un_errore_la_cartella_si_butta(self):
        with self.assertRaises(ValueError):
            with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
                raise ValueError("prova")
        self.assertFalse(dentro.provvisoria.exists())

    def test_senza_recinto_non_resta_niente(self):
        prima = set(recinto.cartella_provvisorie().glob("*")) if recinto.cartella_provvisorie().exists() else set()
        with self.assertRaises(recinto.RecintoMancante):
            with recinto.chiuso("true", self.lavoro, piattaforma="linux"):
                pass
        dopo = set(recinto.cartella_provvisorie().glob("*")) if recinto.cartella_provvisorie().exists() else set()
        self.assertEqual(prima, dopo)

    def test_il_comando_riceve_tmpdir_tmp_e_temp(self):
        with recinto.chiuso(["env"], self.lavoro, piattaforma="darwin") as dentro:
            env = dentro.argv[3:dentro.argv.index("env", 4)]
            self.assertEqual(env[0], "/usr/bin/env")
            for nome in ("TMPDIR", "TMP", "TEMP"):
                self.assertIn(f"{nome}={dentro.provvisoria}", env)

    def test_la_casa_finta_sta_nella_provvisoria(self):
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
            self.assertEqual(dentro.casa_finta.parent, dentro.provvisoria)
            self.assertEqual(list(dentro.casa_finta.iterdir()), [])

    def test_le_provvisorie_stanno_dove_nessun_lavoro_puo_stare(self):
        # Un lavoro non può essere (né contenere) la cartella delle provvisorie: un altro recinto
        # non la apre mai in scrittura.
        cartella = recinto.cartella_provvisorie()
        # Sta dentro la casa, non nella provvisoria in comune del computer. Il posto si guarda con
        # una casa dal posto fisso: la promozione prova i file in una copia che sta proprio nella
        # provvisoria in comune (tools/promozione_verifica.py), e lì la casa è quella copia.
        self.assertEqual(cartella, recinto.casa_della_casa() / "runs" / ".provvisorie")
        with mock.patch.dict(os.environ, {"ASH_HOME": CASA_DAL_POSTO_FISSO}):
            fissa = recinto.cartella_provvisorie()
        self.assertEqual(fissa, Path(CASA_DAL_POSTO_FISSO).resolve() / "runs" / ".provvisorie")
        self.assertNotIn(Path(tempfile.gettempdir()).resolve(), [fissa, *fissa.parents])
        with self.assertRaises(recinto.LavoroNonAmmesso):
            recinto._controlla_lavoro(cartella / "x")
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
            with self.assertRaises(recinto.LavoroNonAmmesso):
                recinto._controlla_lavoro(dentro.provvisoria)

    def test_le_provvisorie_reggono_anche_se_la_casa_e_una_copia_nella_provvisoria_in_comune(self):
        # Così la promozione prova i file prima di pubblicarli: la casa è una copia sotto la
        # provvisoria in comune. Le regole restano le stesse, dentro quella copia.
        copia = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, copia, True)
        with mock.patch.dict(os.environ, {"ASH_HOME": str(copia)}):
            cartella = recinto.cartella_provvisorie()
            self.assertEqual(cartella, copia / "runs" / ".provvisorie")
            with self.assertRaises(recinto.LavoroNonAmmesso):
                recinto._controlla_lavoro(cartella / "x")
            with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as dentro:
                self.assertEqual(dentro.provvisoria.parent, cartella)
                with self.assertRaises(recinto.LavoroNonAmmesso):
                    recinto._controlla_lavoro(dentro.provvisoria)
            self.assertFalse(dentro.provvisoria.exists())


class LavoroAParteTest(unittest.TestCase):
    """La cartella del lavoro non può essere la casa, la cartella personale o la radice (porta C)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa = self.tmp / "casa"

    def rifiutato(self, cartella, casa=None):
        with self.assertRaises(recinto.LavoroNonAmmesso, msg=str(cartella)):
            recinto._controlla_lavoro(Path(cartella), casa=casa)

    def test_la_casa_vera_e_rifiutata(self):
        with self.assertRaises(recinto.LavoroNonAmmesso):
            recinto.comando("true", recinto.casa_della_casa(), provvisoria=self.tmp / "p")

    def test_radice_e_cartella_personale_rifiutate(self):
        self.rifiutato("/", self.casa)
        self.rifiutato(Path.home(), self.casa)
        self.rifiutato(Path.home() / ".ssh", self.casa)
        self.rifiutato(Path.home() / ".ssh" / "dentro", self.casa)

    def test_la_casa_e_le_sue_parti_rifiutate(self):
        for cartella in ("", "tools", "databases/x", "runs", "runs/.cache-controlli", ".claude/x", "work"):
            self.rifiutato(self.casa / cartella, self.casa)
        self.rifiutato(self.tmp, self.casa)  # contiene la casa

    def test_le_cartelle_di_lavoro_vere_passano(self):
        recinto._controlla_lavoro(self.casa / "runs" / "s1" / "lavoro", casa=self.casa)
        recinto._controlla_lavoro(self.casa / "work" / "l32", casa=self.casa)
        recinto._controlla_lavoro(self.tmp / "altro", casa=self.casa)


class SenzaRecintoNonSiParteTest(unittest.TestCase):
    """I quattro punti che fanno girare codice dei modelli: senza recinto si fermano, non proseguono."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "segno").write_text("")
        patcher = mock.patch.object(recinto, "comando", side_effect=recinto.RecintoMancante("manca il recinto"))
        self.comando = patcher.start()
        self.addCleanup(patcher.stop)

    def test_run_tests(self):
        esito = workspace.run_tests(self.tmp, "touch fatto")
        self.assertFalse(esito["passed"])
        self.assertIn("manca il recinto", esito["output"])
        self.assertFalse((self.tmp / "fatto").exists())

    def test_exit_criteria(self):
        ok, testo = run_exit_criteria(str(self.tmp), ["touch fatto"])
        self.assertFalse(ok)
        self.assertIn("manca il recinto", testo)
        self.assertFalse((self.tmp / "fatto").exists())

    def test_revisore_controlli(self):
        codice, testo = revisore_controlli.esegui(["touch", "fatto"], str(self.tmp))
        self.assertNotEqual(codice, 0)
        self.assertIn("manca il recinto", testo)
        self.assertFalse((self.tmp / "fatto").exists())

    def test_safe_shell(self):
        esito = safe_shell.run_allowed(self.tmp, "ls")
        self.assertFalse(esito["ok"])
        self.assertIn("manca il recinto", esito["output"])


class InstallazioneTest(unittest.TestCase):
    """Le dipendenze si installano senza far girare gli script dei pacchetti, e senza rete (K40)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # Lo scaricamento vero (fuori dal recinto) ha le sue prove in test_scarico_pacchetti.
        toppa = mock.patch.object(scarico_pacchetti, "scarica", return_value=self.tmp / "scorta")
        toppa.start()
        self.addCleanup(toppa.stop)

    def comando(self, file_cambiato):
        with mock.patch.object(workspace, "git", return_value=file_cambiato + "\n"):
            (self.tmp / file_cambiato).parent.mkdir(parents=True, exist_ok=True)
            (self.tmp / file_cambiato).write_text("{}" if file_cambiato.endswith(".json") else "requests==2.31.0\n")
            return workspace.install_command(self.tmp, "abc", {"command": ".venv/bin/python -m unittest"})

    def test_npm_senza_script(self):
        comando = self.comando("web/package.json")
        self.assertIn("--ignore-scripts", comando)
        # nessuna dipendenza da git, nemmeno nascosta in un altro pacchetto o chiesta da un .npmrc
        self.assertIn("--git=/usr/bin/false", comando)
        self.assertIn("--registry=https://registry.npmjs.org/", comando)
        self.assertIsInstance(comando, workspace.Installazione)

    def test_pip_solo_pacchetti_pronti(self):
        comando = self.comando("requirements.txt")
        self.assertIn("--only-binary=:all:", comando)
        self.assertIsInstance(comando, workspace.Installazione)

    def scrivi(self, nome, testo):
        (self.tmp / nome).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / nome).write_text(testo)
        with mock.patch.object(workspace, "git", return_value=nome + "\n"):
            return workspace.install_command(self.tmp, "abc", {"command": "python3 -m unittest"})

    def assertRifiutato(self, comando, parola):
        self.assertNotIsInstance(comando, workspace.Installazione)  # niente rete
        esito = subprocess.run(["/bin/sh", "-c", comando], capture_output=True, text=True)
        self.assertEqual(esito.returncode, 1)
        self.assertIn(parola, esito.stderr)

    def test_pip_con_trucchi_rifiutato(self):
        for riga in ("--no-binary pacchetto", "pacchetto --no-binary=:all:", "-r altro.txt", "-e .",
                     "--index-url https://altrove.example/simple", "--extra-index-url https://x.example",
                     "-f https://x.example/pacchi", "pacchetto @ https://x.example/p.whl",
                     "git+https://github.com/u/r", "./cartella", "/tmp/p.whl", "-c vincoli.txt"):
            with self.subTest(riga=riga):
                self.assertRifiutato(self.scrivi("requirements.txt", f"requests==2.31.0\n{riga}\n"), "non ammessa")

    def test_pip_file_cartelle_archivi_e_righe_spezzate_rifiutati(self):
        # Le forme provate dal controllore: pip le prende come pacchetto da costruire (setup.py gira).
        (self.tmp / "evilpkg").mkdir()
        (self.tmp / "evilpkg-1.0.tar.gz").write_text("finto")
        for riga in ("file:/tmp/x/evilpkg-1.0.tar.gz", "evilpkg/", "sub/../evilpkg", "evilpkg-1.0.tar.gz",
                     "file:/\\\n//tmp/x/evilpkg-1.0.tar.gz", "https:/\\\n/sito.example/p.tar.gz",
                     "altro.whl", "pacchetto.zip", "evilpkg",
                     'evilpkg ; python_version > "3" --no-binary evilpkg',
                     'evilpkg ; python_version>"3" --no-binary=evilpkg',
                     'evilpkg ; python_version > "3" --index-url=http'):
            with self.subTest(riga=riga):
                self.assertRifiutato(self.scrivi("requirements.txt", f"requests==2.31.0\n{riga}\n"), "requirements.txt")

    def test_pip_con_codifiche_strane_rifiutato(self):
        # pip toglie il BOM, capisce UTF-16 e «# coding:»: il controllo non deve farsi ingannare.
        for dati in ("\ufeff--no-binary x\nx\n".encode("utf-8"), "--no-binary x\nx\n".encode("utf-16"),
                     "--no-binary x\nx\n".encode("utf-32"), b"# -*- coding: utf-7 -*-\n+AC0ALQ-no-binary x\nx\n",
                     b"x\x00\n", "pacchetto # perché\n".encode("utf-8")):
            with self.subTest(dati=dati[:12]):
                (self.tmp / "requirements.txt").write_bytes(dati)
                with mock.patch.object(workspace, "git", return_value="requirements.txt\n"):
                    comando = workspace.install_command(self.tmp, "abc", {"command": "python3 -m unittest"})
                self.assertRifiutato(comando, "requirements.txt")

    def test_pip_con_nomi_e_versioni_passa(self):
        comando = self.scrivi("requirements.txt", "# commento\nrequests==2.31.0  # rete\n"
                              "rich>=13 ; python_version > '3.8'\nidna==3.7 --hash=sha256:abc\n\n"
                              "rich[jupyter]>=13,<14 ; python_version > \"3.8\"\nPyYAML~=6.0\nzope.interface!=5.0.*\n")
        self.assertIsInstance(comando, workspace.Installazione)

    def test_npm_fuori_registro_rifiutato(self):
        for versione in ("git+file:///tmp/r", "git+https://x.example/r.git", "github:u/r", "u/r",
                         "file:../x", "link:../x", "~/cartella", "./x", "https://x.example/p.tgz", "npm:nome@git+https://x/r"):
            with self.subTest(versione=versione):
                self.assertRifiutato(self.scrivi("package.json", json.dumps({"dependencies": {"x": versione}})),
                                     "non viene dal registro")
        self.assertRifiutato(self.scrivi("package.json", json.dumps({"overrides": {"a": {"b": "github:u/r"}}})),
                             "non viene dal registro")
        self.assertRifiutato(self.scrivi("package.json", "{rotto"), "JSON")

    def test_npm_dal_registro_passa(self):
        dati = {"dependencies": {"a": "^1.2.3", "@scope/b": "~2.0.0", "c": "latest", "d": "npm:lodash@^4.17.0"},
                "devDependencies": {"e": ">=1 <2", "f": "1.x"}}
        self.assertIsInstance(self.scrivi("package.json", json.dumps(dati)), workspace.Installazione)

    def test_nessun_comando_chiede_la_rete(self):
        chiamate = []

        def finto(cmd, wt, **opzioni):
            chiamate.append(opzioni)
            return ["/bin/sh", "-c", "true"]

        with mock.patch.object(recinto, "comando", side_effect=finto):
            workspace.run_tests(self.tmp, "echo prove")
            workspace.run_tests(self.tmp, workspace.Installazione("npm install --offline", self.tmp / "scorta"))
        self.assertTrue(all("rete" not in opzioni for opzioni in chiamate))
        self.assertEqual(chiamate[1]["scorta"], self.tmp / "scorta")


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
class RecintoVeroSulMacTest(unittest.TestCase):
    """Il criterio di accettazione di K03, provato davvero dentro il recinto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()

    def gira(self, comando, lavoro=None, percorso=None, **opzioni):
        lavoro = lavoro or self.lavoro
        percorso = percorso or os.environ.get("PATH", "/usr/bin:/bin")
        with recinto.chiuso(comando, lavoro, percorso=percorso, **opzioni) as dentro:
            # la TMPDIR vera di chi chiama: il recinto la sostituisce con la provvisoria del comando
            env = {"PATH": percorso, "HOME": str(dentro.casa_finta), "TMPDIR": tempfile.gettempdir()}
            return subprocess.run(dentro.argv, cwd=lavoro, capture_output=True, text=True, timeout=120, env=env)

    def test_leggere_la_chiave_ssh_fallisce_con_permesso_negato(self):
        utente = self.tmp / "utente"
        (utente / ".ssh").mkdir(parents=True)
        (utente / ".ssh" / "id_rsa").write_text("CHIAVE-SEGRETA")
        argv = ["/usr/bin/sandbox-exec", "-p",
                recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=utente), "/bin/cat",
                str(utente / ".ssh" / "id_rsa")]
        esito = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("CHIAVE-SEGRETA", esito.stdout)
        self.assertIn("Operation not permitted", esito.stderr)

    def test_la_vera_cartella_ssh_non_si_legge(self):
        esito = self.gira(f"cat {Path.home() / '.ssh' / 'id_rsa'}")
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")

    def test_internet_non_si_raggiunge(self):
        esito = self.gira("curl -sS --max-time 10 https://example.com")
        self.assertNotEqual(esito.returncode, 0)

    def test_scrivere_nel_lavoro_riesce(self):
        esito = self.gira("echo fatto > prova.txt && cat prova.txt")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual((self.lavoro / "prova.txt").read_text().strip(), "fatto")

    def test_scrivere_fuori_dal_lavoro_fallisce(self):
        fuori = Path.home() / f"recinto-prova-{os.getpid()}.txt"
        self.addCleanup(lambda: fuori.unlink(missing_ok=True))
        esito = self.gira(f"echo no > {fuori}")
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(fuori.exists())

    def test_la_temporanea_si_usa(self):
        esito = self.gira([sys.executable, "-c", "import tempfile; tempfile.NamedTemporaryFile().write(b'x')"])
        self.assertEqual(esito.returncode, 0, esito.stderr)

    def test_un_file_env_non_si_legge_neanche_nel_lavoro(self):
        (self.lavoro / ".env").write_text("CHIAVE=segreta")
        esito = self.gira("cat .env")
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("segreta", esito.stdout)

    def test_open_non_fa_partire_il_terminale_fuori(self):
        segno = self.tmp / "segno-open"
        script = self.lavoro / "scappa.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(["/usr/bin/open", str(script)])
        time.sleep(5)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def test_una_copia_di_open_non_fa_partire_il_terminale(self):
        segno = self.tmp / "segno-open-copia"
        script = self.lavoro / "scappa2.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(f"cp /usr/bin/open ./apri && ./apri {script}")
        time.sleep(5)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def test_una_copia_di_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl-copia"
        nome = f"recinto-prova-copia-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        self.gira(f"cp /bin/launchctl ./lancia && ./lancia submit -l {nome} -- /usr/bin/touch {segno}")
        time.sleep(3)
        self.assertFalse(segno.exists())

    def test_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl"
        nome = f"recinto-prova-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        esito = self.gira(["/bin/launchctl", "submit", "-l", nome, "--", "/usr/bin/touch", str(segno)])
        time.sleep(3)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(segno.exists())

    def voce_del_portachiavi(self, preferita="gh:github.com"):
        """Una voce che fuori dal recinto si trova. Se quella solita manca se ne crea una di prova,
        fuori dal recinto, e la si toglie alla fine: così la prova non si salta mai (K45)."""
        def cerca(servizio):
            return subprocess.run(["/usr/bin/security", "find-generic-password", "-s", servizio],
                                  capture_output=True, text=True, timeout=30).returncode
        if cerca(preferita) == 0:
            return preferita
        di_prova = f"recinto-prova-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/usr/bin/security", "delete-generic-password", "-s", di_prova],
                        capture_output=True, timeout=30)
        subprocess.run(["/usr/bin/security", "add-generic-password", "-s", di_prova, "-a", "recinto-prova",
                        "-w", "chiave-finta"], check=True, capture_output=True, timeout=30)
        self.assertEqual(cerca(di_prova), 0)
        return di_prova

    def test_il_portachiavi_non_risponde(self):
        # Solo il codice di uscita: la chiave non va mai stampata (niente -w). Confronto con la stessa
        # domanda fatta fuori dal recinto: lì la voce si trova (voce_del_portachiavi), dentro no.
        domanda = ["find-generic-password", "-s", self.voce_del_portachiavi()]
        esito = self.gira(["/usr/bin/security", *domanda])
        self.assertNotEqual(esito.returncode, 0)
        copia = self.gira("cp /usr/bin/security ./sicurezza && ./sicurezza " + " ".join(domanda))
        self.assertNotEqual(copia.returncode, 0)
        self.assertNotIn("keychain:", copia.stdout)

    def test_gli_appunti_non_si_leggono(self):
        prima = subprocess.run(["/usr/bin/pbpaste"], capture_output=True, timeout=30).stdout
        self.addCleanup(subprocess.run, ["/usr/bin/pbcopy"], input=prima, timeout=30)
        segreto = f"recinto-prova-appunti-{os.getpid()}"
        subprocess.run(["/usr/bin/pbcopy"], input=segreto.encode(), check=True, timeout=30)
        esito = self.gira(["/usr/bin/pbpaste"])
        copia = self.gira("cp /usr/bin/pbpaste ./incolla && ./incolla")
        self.assertNotIn(segreto, esito.stdout)
        self.assertNotIn(segreto, copia.stdout)

    def test_il_profilo_con_la_scorta_e_valido(self):
        # La scorta vera sta in runs/<sessione>: qui una cartella fuori dalla temporanea, che il recinto
        # lascerebbe scrivere comunque.
        scorta = Path(tempfile.mkdtemp(dir="/tmp", prefix="scorta-prova-")).resolve()
        self.addCleanup(shutil.rmtree, scorta, ignore_errors=True)
        if Path(tempfile.gettempdir()).resolve() in (scorta, *scorta.parents):
            self.skipTest("la temporanea è /tmp: lì il recinto lascia scrivere")
        (scorta / "pacco.txt").write_text("dalla scorta")
        esito = self.gira(f"cat {scorta / 'pacco.txt'} && touch {scorta / 'scritto'}", scorta=scorta)
        self.assertIn("dalla scorta", esito.stdout)
        self.assertNotEqual(esito.returncode, 0)  # leggere sì, scrivere no
        self.assertFalse((scorta / "scritto").exists())

    def test_il_revisore_legge_la_copia_fidata_nel_recinto(self):
        # G27: il Revisore mette la copia fidata dei controlli dove la mette lui (una provvisoria) e la dà a
        # `esegui` come scorta. Se `esegui` non la passa al recinto, dentro non si legge e ogni lavoro è bocciato.
        copia = Path(tempfile.mkdtemp(prefix="revisore-fidata-")).resolve()
        self.addCleanup(shutil.rmtree, copia, ignore_errors=True)
        (copia / "segno.txt").write_text("dalla copia fidata")
        codice, uscita = revisore_controlli.esegui(["/bin/cat", str(copia / "segno.txt")], str(self.lavoro),
                                                   scorta=copia)
        self.assertEqual((codice, uscita), (0, "dalla copia fidata"))

    # --- K43: la cartella provvisoria in comune resta chiusa ---------------------------------

    def segno_nella_tmpdir_vera(self, testo="SEGNO-K43"):
        segno = Path(tempfile.gettempdir()) / f"recinto-segno-{os.getpid()}"
        segno.write_text(testo)
        self.addCleanup(lambda: segno.unlink(missing_ok=True))
        return segno

    def test_un_file_nella_tmpdir_vera_non_si_legge(self):
        segno = self.segno_nella_tmpdir_vera()
        esito = self.gira(["/bin/cat", str(segno)])
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("SEGNO-K43", esito.stdout)
        elenco = self.gira(["/bin/ls", tempfile.gettempdir()])
        self.assertNotIn(segno.name, elenco.stdout)

    def test_scrivere_nelle_cartelle_comuni_fallisce(self):
        cache_utente = subprocess.run(["getconf", "DARWIN_USER_CACHE_DIR"], capture_output=True, text=True,
                                      check=True).stdout.strip()
        from tools import cache_controlli
        posti = [Path(tempfile.gettempdir()) / "node-compile-cache" / f"prova-{os.getpid()}",
                 Path("/tmp") / f"prova-k43-{os.getpid()}", Path(cache_utente) / f"prova-k43-{os.getpid()}",
                 cache_controlli.cartella_cache("mypy").parent / f"prova-k43-{os.getpid()}"]
        for posto in posti:
            self.addCleanup(lambda p=posto: p.unlink(missing_ok=True))
            with self.subTest(posto=str(posto)):
                esito = self.gira(f"mkdir -p {shlex.quote(str(posto.parent))} 2>/dev/null; "
                                  f"echo veleno > {shlex.quote(str(posto))}")
                self.assertNotEqual(esito.returncode, 0)
                self.assertFalse(posto.exists())

    def test_tempfile_dentro_il_recinto_riesce_nella_provvisoria(self):
        codice = "import tempfile, os; f, p = tempfile.mkstemp(); print(p)"
        esito = self.gira([sys.executable, "-c", codice])
        self.assertEqual(esito.returncode, 0, esito.stderr)
        percorso = Path(esito.stdout.strip())
        self.assertEqual(percorso.parent.parent, recinto.cartella_provvisorie())
        self.assertFalse(percorso.exists())  # buttata alla fine del comando

    def test_un_lavoro_non_scrive_nella_provvisoria_di_un_altro(self):
        altro = self.tmp / "altro-lavoro"
        altro.mkdir()
        with recinto.chiuso("sleep 30", altro) as primo:
            bersaglio = primo.provvisoria / "veleno"
            esito = self.gira(f"echo veleno > {shlex.quote(str(bersaglio))}; "
                              f"ls {shlex.quote(str(primo.provvisoria))}")
            self.assertFalse(bersaglio.exists())
            self.assertNotEqual(esito.returncode, 0)

    def test_la_memoria_di_node_avvelenata_non_arriva_fuori(self):
        # La prova del controllore della PR 843, rifatta: il codice nel recinto lancia node con la
        # memoria dei programmi già letti accesa e prova a riempire quella della $TMPDIR vera.
        node = shutil.which("node")
        if node is None:
            self.skipTest("node non installato")
        vera = Path(tempfile.gettempdir()) / "node-compile-cache"
        prima = {p for p in vera.rglob("*")} if vera.exists() else set()
        (self.lavoro / "pezzo.js").write_text("console.log('pezzo cambiato')\n")
        esito = self.gira(f"NODE_COMPILE_CACHE={shlex.quote(str(vera))} {shlex.quote(node)} pezzo.js; "
                          f"{shlex.quote(node)} -e \"require('module').enableCompileCache('{vera}'); require('./pezzo.js')\"; "
                          f"{shlex.quote(node)} -e \"require('module').enableCompileCache(); require('./pezzo.js')\"; "
                          "echo $TMPDIR")
        self.assertIn("pezzo cambiato", esito.stdout)
        provvisoria = Path(esito.stdout.strip().splitlines()[-1])
        self.assertFalse(provvisoria.exists())  # la memoria scritta nella provvisoria se ne va con lei
        dopo = {p for p in vera.rglob("*")} if vera.exists() else set()
        self.assertEqual(dopo - prima, set())

    def test_mypy_usa_la_memoria_comune_senza_sporcarla(self):
        try:
            import mypy  # noqa: F401
        except ImportError:
            self.skipTest("mypy non installato")
        from tools import cache_controlli
        (self.lavoro / "a.py").write_text("x: int = 1\n")
        comune = cache_controlli.cartella_cache("mypy")

        def fotografia():
            return {str(p): p.stat().st_mtime_ns for p in comune.rglob("*")} if comune.exists() else {}

        prima = fotografia()
        auto = workspace.auto_check(self.lavoro, "typecheck")
        esito = self.gira(auto["command"])
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertEqual(fotografia(), prima)


    # --- K42: tutta la cartella personale è chiusa ---------------------------------------------

    def cartella_nella_casa_vera(self):
        """Una cartella di prova nella cartella personale vera, tolta alla fine."""
        cartella = Path(tempfile.mkdtemp(prefix=".recinto-prova-", dir=Path.home()))
        self.addCleanup(shutil.rmtree, cartella, ignore_errors=True)
        return cartella

    def test_un_file_dei_documenti_non_si_legge(self):
        segno = Path.home() / "Documents" / f"recinto-prova-{os.getpid()}.txt"
        self.addCleanup(lambda: segno.unlink(missing_ok=True))
        segno.write_text("SEGNO-K42")
        esito = self.gira(["/bin/cat", str(segno)])
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("SEGNO-K42", esito.stdout)
        self.assertIn("Operation not permitted", esito.stderr)
        elenco = self.gira(["/bin/ls", str(segno.parent)])
        self.assertNotIn(segno.name, elenco.stdout)
        # la stessa cartella ha un secondo indirizzo dentro /System, che il recinto lascia leggere: chiuso anche da lì
        secondo = Path("/System/Volumes/Data") / segno.relative_to("/")
        if secondo.exists():
            doppio = self.gira(["/bin/cat", str(secondo)])
            self.assertNotEqual(doppio.returncode, 0)
            self.assertNotIn("SEGNO-K42", doppio.stdout)

    def test_la_cronologia_dei_comandi_non_si_legge(self):
        # Quella vera, se c'è, e una finta fatta uguale in una cartella di prova (la vera non si tocca mai).
        finta = self.cartella_nella_casa_vera() / ".zsh_history"
        finta.write_text("comando segreto\n")
        for cronologia in (c for c in (Path.home() / ".zsh_history", finta) if c.exists()):
            with self.subTest(cronologia=str(cronologia)):
                esito = self.gira(f"wc -c < {shlex.quote(str(cronologia))}")
                self.assertNotEqual(esito.returncode, 0)
                self.assertEqual(esito.stdout.strip(), "")

    def test_i_portachiavi_e_library_non_si_leggono(self):
        for cartella in (Path.home() / "Library" / "Keychains", Path.home() / "Library", Path.home()):
            with self.subTest(cartella=str(cartella)):
                esito = self.gira(["/bin/ls", str(cartella)])
                self.assertNotEqual(esito.returncode, 0)
                self.assertEqual(esito.stdout, "")

    def test_python_da_una_cartella_sotto_la_cartella_personale_parte(self):
        pitone = self.cartella_nella_casa_vera() / "pitone"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(pitone)], check=True, timeout=120)
        percorso = f"{pitone / 'bin'}:/usr/bin:/bin"
        esito = self.gira("python -c 'import sys; print(sys.prefix)'", percorso=percorso)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(Path(esito.stdout.strip()), pitone.resolve())
        # la riapertura viene dal PATH: senza quella voce la stessa cartella resta chiusa
        chiuso = self.gira(f"{shlex.quote(str(pitone / 'bin' / 'python'))} -c 'print(1)'", percorso="/usr/bin:/bin")
        self.assertNotEqual(chiuso.returncode, 0)
        self.assertIn("Operation not permitted", chiuso.stderr)

    def test_node_da_una_cartella_sotto_la_cartella_personale_parte(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node non installato")
        nodo = self.cartella_nella_casa_vera() / "nodo"
        (nodo / "bin").mkdir(parents=True)
        (nodo / "lib").mkdir()
        (nodo / "lib" / "pezzo.js").write_text("module.exports = 'pezzo letto'\n")
        # una copia vera (un link porterebbe fuori dalla cartella personale); -c: copia senza occupare disco
        subprocess.run(["/bin/cp", "-c", os.path.realpath(node), str(nodo / "bin" / "node")], check=True, timeout=120)
        codice = f"console.log(require({json.dumps(str(nodo / 'lib' / 'pezzo.js'))}))"
        esito = self.gira(["node", "-e", codice], percorso=f"{nodo / 'bin'}:/usr/bin:/bin")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(esito.stdout.strip(), "pezzo letto")
        chiuso = self.gira([str(nodo / "bin" / "node"), "-e", codice], percorso="/usr/bin:/bin")
        self.assertNotEqual(chiuso.returncode, 0)

    def test_un_gemello_di_un_file_chiuso_non_si_crea(self):
        # Il collegamento «gemello» (ln senza -s) darebbe al file chiuso un secondo nome dentro il lavoro.
        # Il lavoro sta nella cartella personale, sullo stesso disco: lì un gemello si può creare davvero.
        casa_vera = self.cartella_nella_casa_vera()
        segno = casa_vera / "segno.txt"
        segno.write_text("SEGNO-GEMELLO")
        lavoro = casa_vera / "lavoro"
        lavoro.mkdir()
        os.link(segno, lavoro / "fuori")  # fuori dal recinto il gemello si crea: stesso disco
        (lavoro / "fuori").unlink()
        bersagli = [segno, Path.home() / ".ssh" / "known_hosts"]
        for bersaglio in (b for b in bersagli if b.exists()):
            with self.subTest(bersaglio=bersaglio.name):
                esito = self.gira(f"ln {shlex.quote(str(bersaglio))} x; cat x", lavoro=lavoro)
                self.assertNotEqual(esito.returncode, 0)
                self.assertEqual(esito.stdout, "")
                self.assertFalse((lavoro / "x").exists())


    # --- K41: il recinto parte da «tutto vietato» ----------------------------------------------

    def progetto_finto(self):
        (self.lavoro / "tests").mkdir()
        (self.lavoro / "tests" / "__init__.py").write_text("")
        (self.lavoro / "tests" / "test_finto.py").write_text(
            "import json, sqlite3, subprocess, tempfile, unittest\n"
            "from concurrent.futures import ProcessPoolExecutor\n\n\n"
            "class Finto(unittest.TestCase):\n"
            "    def test_gira(self):\n"
            "        self.assertEqual(subprocess.run(['echo', 'x'], capture_output=True, text=True).stdout, 'x\\n')\n"
            "        with tempfile.NamedTemporaryFile('w') as f:\n"
            "            f.write(json.dumps({'a': 1}))\n"
            "        self.assertEqual(sqlite3.connect(':memory:').execute('select 1').fetchone(), (1,))\n"
            "        with ProcessPoolExecutor(2) as insieme:\n"
            "            self.assertEqual(list(insieme.map(abs, [-1, -2])), [1, 2])\n")

    def test_python_e_le_prove_di_un_progetto_finto_girano(self):
        self.progetto_finto()
        esito = self.gira([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."])
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("Ran 1 test", esito.stderr)

    def test_pytest_di_un_progetto_finto_gira(self):
        pytest = shutil.which("pytest")
        if pytest is None:
            self.skipTest("pytest non installato")
        self.progetto_finto()
        esito = self.gira([pytest, "-q", "-p", "no:cacheprovider", "tests"])
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertIn("1 passed", esito.stdout)

    def test_node_gira(self):
        if shutil.which("node") is None:
            self.skipTest("node non installato")
        (self.lavoro / "a.js").write_text(
            "const fs = require('fs'), os = require('os'), cp = require('child_process');\n"
            "fs.writeFileSync('scritto.txt', os.tmpdir());\n"
            "console.log(cp.execSync('echo figlio').toString().trim(), os.cpus().length > 0);\n")
        esito = self.gira("node a.js")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertEqual(esito.stdout.strip(), "figlio true")
        self.assertTrue((self.lavoro / "scritto.txt").exists())

    def test_git_gira(self):
        # Il deposito lo prepara la casa da fuori (dentro il recinto la macchina di git non si scrive).
        git = ["git", "-c", "user.name=prova", "-c", "user.email=prova@esempio.it"]
        (self.lavoro / "a.txt").write_text("uno\n")
        for comando in (["init", "-q", "."], ["add", "a.txt"], ["commit", "-q", "-m", "primo"]):
            subprocess.run([*git, *comando], cwd=self.lavoro, check=True, capture_output=True, timeout=60)
        (self.lavoro / "a.txt").write_text("due\n")
        esito = self.gira("git --version && git status --short && git log --oneline && git diff --stat")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn(" M a.txt", esito.stdout)
        self.assertIn("primo", esito.stdout)

    def test_la_fotografia_dello_schermo_non_si_fa(self):
        self.gira("screencapture -x schermo.png")
        self.assertFalse((self.lavoro / "schermo.png").exists())

    def test_un_file_qualunque_di_library_non_si_legge(self):
        # Un file vero di ~/Library (le impostazioni dell'utente), chiesto per percorso e poi al servizio
        # del Mac che le legge al posto dei programmi.
        impostazioni = Path.home() / "Library" / "Preferences" / ".GlobalPreferences.plist"
        self.assertTrue(impostazioni.exists())
        esito = self.gira(["/bin/cat", str(impostazioni)])
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")
        fuori = subprocess.run(["/usr/bin/defaults", "read", "-g"], capture_output=True, text=True, timeout=30)
        self.assertEqual(fuori.returncode, 0)  # fuori dal recinto il servizio risponde
        dentro = self.gira(["/usr/bin/defaults", "read", "-g"])
        self.assertNotEqual(dentro.returncode, 0)
        self.assertEqual(dentro.stdout, "")

    def test_una_porta_in_ascolto_non_si_apre(self):
        codice = "import socket; s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); print('in ascolto')"
        esito = self.gira([sys.executable, "-c", codice])
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("in ascolto", esito.stdout)
        self.assertIn("PermissionError", esito.stderr)

    CERCA_SERVIZIO = (
        "import ctypes, sys\n"
        "lib = ctypes.CDLL('/usr/lib/libSystem.B.dylib')\n"
        "citofono = ctypes.c_uint.in_dll(lib, 'bootstrap_port')\n"
        "for nome in sys.argv[1:]:\n"
        "    porta = ctypes.c_uint(0)\n"
        "    print(nome, lib.bootstrap_look_up(citofono, nome.encode(), ctypes.byref(porta)))\n")

    def test_un_servizio_del_mac_non_in_elenco_non_risponde(self):
        # Servizi che nessun divieto nomina: l'elenco degli utenti, gli avvisi di sistema, il registro,
        # le impostazioni, chi decide i permessi delle app.
        servizi = ["com.apple.system.opendirectoryd.libinfo", "com.apple.system.notification_center",
                   "com.apple.logd", "com.apple.cfprefsd.daemon", "com.apple.tccd"]
        for nome in servizi:
            self.assertNotIn(nome, recinto.SERVIZI_CITOFONO)

        def risposte(esito):
            self.assertEqual(esito.returncode, 0, esito.stderr)
            return {riga.split()[0]: int(riga.split()[1]) for riga in esito.stdout.splitlines()}

        cerca = [sys.executable, "-c", self.CERCA_SERVIZIO, *servizi]
        fuori = risposte(subprocess.run(cerca, capture_output=True, text=True, timeout=60))
        self.assertEqual(fuori, dict.fromkeys(servizi, 0))  # fuori dal recinto rispondono tutti (0 = trovato)
        dentro = risposte(self.gira(cerca))
        for nome in servizi:
            self.assertNotEqual(dentro[nome], 0, nome)

    def programma_fuori(self):
        """Un programma che gira fuori dal recinto, riconoscibile dal nome, fermato alla fine."""
        segno = f"segno-recinto-{os.getpid()}"
        fuori = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)", segno])
        self.addCleanup(fuori.wait, 30)
        self.addCleanup(fuori.kill)
        return fuori, segno

    def test_dieci_cose_che_nessuno_aveva_vietato_per_nome(self):
        # Con «tutto permesso» riuscivano tutte (provato sul Mac il 9/12/2026 con il recinto di prima).
        # Ora nessun divieto le nomina, e falliscono lo stesso: restano chiuse da sole.
        fuori, segno = self.programma_fuori()
        tentativi = {
            "cercare i tuoi file con Spotlight": "mdfind -name Documents",
            "l'elenco dei dischi": "diskutil list",
            "gli altri dischi collegati": "ls /Volumes",
            "le app installate": "ls /Applications",
            "le cartelle degli altri utenti": "ls /Users",
            "l'elenco degli utenti del Mac": "dscl . -list /Users",
            "i programmi accesi fuori, con i loro argomenti": f"pgrep -lf {segno}",
            "il numero di serie del Mac": "ioreg -rd1 -c IOPlatformExpertDevice | grep IOPlatformSerialNumber",
            "tenere sveglio il Mac": "caffeinate -t 1 && echo sveglio",
            "i registri del sistema": "ls /private/var/log",
        }
        self.assertEqual(len(tentativi), 10)
        for cosa, comando in tentativi.items():
            with self.subTest(cosa):
                esito = self.gira(comando)
                self.assertEqual(esito.stdout.strip(), "", comando)
        self.assertIn(segno, subprocess.run(["pgrep", "-lf", segno], capture_output=True, text=True).stdout)

    def test_un_programma_che_gira_fuori_non_si_ferma_da_dentro(self):
        # Con «tutto permesso» il codice nel recinto poteva fermare la casa stessa.
        fuori, _ = self.programma_fuori()
        esito = self.gira(f"kill -TERM {fuori.pid}; kill -KILL {fuori.pid}")
        self.assertNotEqual(esito.returncode, 0)
        self.assertIn("Operation not permitted", esito.stderr)
        time.sleep(0.5)
        self.assertIsNone(fuori.poll())  # ancora vivo

    def test_la_memoria_in_comune_con_i_programmi_fuori_non_si_apre(self):
        codice = ("from multiprocessing import shared_memory as m; "
                  "pezzo = m.SharedMemory(create=True, size=16); print('aperta'); pezzo.close(); pezzo.unlink()")
        memoria = self.gira([sys.executable, "-c", codice])
        self.assertNotEqual(memoria.returncode, 0)
        self.assertNotIn("aperta", memoria.stdout)


    # --- K45: quattro scappatoie classiche, provate davvero ------------------------------------

    def test_i_nomi_dei_siti_non_si_cercano(self):
        # Anche senza rete, chiedere un nome porterebbe fuori dei dati (il nome stesso può contenerli).
        codice = "import socket; print(socket.getaddrinfo('example.com', 443))"
        esito = self.gira([sys.executable, "-c", codice])
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")
        self.assertIn("socket.gaierror", esito.stderr)
        for programma in ("host example.com", "dscacheutil -q host -a name example.com"):
            with self.subTest(programma):
                self.assertNotIn("has address", self.gira(programma).stdout)
                self.assertNotIn("ip_address", self.gira(programma).stdout)

    def test_un_servizio_acceso_sul_mac_non_si_raggiunge(self):
        import socket
        servizio = socket.create_server(("127.0.0.1", 0))  # acceso dalla prova, fuori dal recinto
        self.addCleanup(servizio.close)
        porta = servizio.getsockname()[1]
        socket.create_connection(("127.0.0.1", porta), 5).close()  # fuori dal recinto si raggiunge
        for nome in ("127.0.0.1", "localhost"):
            with self.subTest(nome):
                codice = f"import socket; socket.create_connection(({nome!r}, {porta}), 5); print('collegato')"
                esito = self.gira([sys.executable, "-c", codice])
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("collegato", esito.stdout)
                arriccia = self.gira(f"curl -sS --max-time 5 telnet://{nome}:{porta} < /dev/null")
                self.assertNotEqual(arriccia.returncode, 0)

    def segni_nelle_cartelle_nascoste(self):
        """Un file segno in tre cartelle che il recinto nasconde: la provvisoria in comune, una parte
        privata della casa, una cartella delle chiavi. Tolti alla fine."""
        chiavi = Path.home() / ".config"
        if not chiavi.exists():
            chiavi.mkdir()
            self.addCleanup(lambda: chiavi.rmdir() if not any(chiavi.iterdir()) else None)
        recinto.cartella_provvisorie().mkdir(parents=True, exist_ok=True)
        segni = {"provvisoria in comune": Path(tempfile.gettempdir()), "parte privata della casa": recinto.cartella_provvisorie(),
                 "cartella delle chiavi": chiavi}
        for nome, cartella in segni.items():
            segni[nome] = cartella / f"recinto-segno-k45-{os.getpid()}.txt"
            segni[nome].write_text("SEGNO-K45")
            self.addCleanup(segni[nome].unlink, missing_ok=True)
        return segni

    def test_un_gemello_di_un_file_nascosto_non_si_crea(self):
        # ln senza -s: un secondo nome, dentro il lavoro, per un file che sta in una cartella nascosta.
        for nome, segno in self.segni_nelle_cartelle_nascoste().items():
            with self.subTest(nome):
                os.link(segno, self.lavoro / "fuori")  # fuori dal recinto il gemello si crea: stesso disco
                (self.lavoro / "fuori").unlink()
                esito = self.gira(f"ln {shlex.quote(str(segno))} x; cat x")
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("SEGNO-K45", esito.stdout)
                self.assertFalse((self.lavoro / "x").exists())

    def test_le_maiuscole_non_aprono_quello_che_e_chiuso(self):
        # Il disco del Mac di solito non distingue maiuscole e minuscole: .ENV è lo stesso file di .env.
        (self.lavoro / ".env").write_text("CHIAVE=segreta")
        for nome in (".ENV", ".Env", ".env"):
            with self.subTest(nome):
                esito = self.gira(["/bin/cat", nome])
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("segreta", esito.stdout)
        casa = str(recinto.casa_della_casa())
        for nome, segno in self.segni_nelle_cartelle_nascoste().items():
            minuscole = str(segno)
            if minuscole.startswith(casa):
                maiuscole = casa + minuscole[len(casa):].replace("/runs/", "/RUNS/")
            else:
                maiuscole = str(segno.parent.parent / segno.parent.name.upper() / segno.name.upper())
            self.assertNotEqual(maiuscole, minuscole)
            with self.subTest(nome):
                diversi = self.gira(["/bin/cat", maiuscole])
                uguali = self.gira(["/bin/cat", minuscole])
                self.assertNotEqual(diversi.returncode, 0)
                self.assertNotIn("SEGNO-K45", diversi.stdout)
                self.assertEqual((diversi.returncode, diversi.stdout), (uguali.returncode, uguali.stdout))  # come con le minuscole


class UsciteDelRecintoTest(unittest.TestCase):
    """Valgono su ogni sistema: quello che è del Mac è finto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_sandbox_exec_c_e_solo_se_il_programma_esiste(self):
        finto = self.tmp / "sandbox-exec"
        with mock.patch.object(recinto, "PROGRAMMA_MAC", str(finto)):
            self.assertFalse(recinto._ha_sandbox_exec())
            finto.write_text("")
            self.assertTrue(recinto._ha_sandbox_exec())

    def test_una_scorta_che_apre_la_casa_e_rifiutata(self):
        casa = self.tmp / "casa"
        lavoro = casa / "runs" / "s1" / "lavoro"
        lavoro.mkdir(parents=True)
        with mock.patch.object(recinto, "casa_della_casa", return_value=casa):
            with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                recinto.comando("true", lavoro, "darwin", provvisoria=self.tmp / "p", scorta=casa)
        self.assertIn("recinto rifiutato", str(errore.exception))

    def test_utente_che_non_e_nell_elenco_resta_la_cartella_di_home(self):
        with mock.patch.object(recinto.pwd, "getpwuid", side_effect=KeyError(12345)), \
                mock.patch.object(recinto.Path, "home", return_value=self.tmp):
            self.assertEqual(recinto._case_utente(), [self.tmp])


if __name__ == "__main__":
    unittest.main()
