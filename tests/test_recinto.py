"""Prove del recinto (ordine K03).

Il recinto chiude il codice scritto dai modelli: niente rete, niente chiavi, si scrive solo
nella cartella del lavoro e in una cartella temporanea. Le prove «vere» girano dove il recinto c'è:
sul Mac con `sandbox-exec`, su Linux con `bwrap` (ordine O05); altrove si saltano e dicono perché.
Il criterio di accettazione (CriterioDelRecintoMixin) è lo stesso sui due sistemi; le altre prove
del recinto vero di Linux stanno in tests/test_recinto_linux.py.
"""
from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import re
import runpy
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tests.senza_pulizie_di_git import FOGLIO
from tools import recinto, safe_shell, revisore_controlli, scarico_pacchetti, workspace
from tools.exit_criteria import run_exit_criteria

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
# O05: su Linux il recinto vero c'è dove c'è `bwrap` e il sistema lo lascia partire (dentro un altro recinto no).
SU_LINUX = (sys.platform.startswith("linux") and Path(recinto.PROGRAMMA_LINUX).exists()
            and recinto._manca_su_linux() is None)
# Una casa che non sta nella cartella provvisoria in comune, su nessun computer (non viene creata).
CASA_DAL_POSTO_FISSO = str(Path(os.sep) / "casa-di-prova")
PERCHE_SALTO = ("questa prova vuole il recinto vero del Mac (sandbox-exec); quello di Linux ha le sue, "
                "in CriterioDelRecintoMixin e in tests/test_recinto_linux.py")
PERCHE_SALTO_LINUX = ("questa prova vuole il recinto vero di Linux (bwrap, ordine O05): qui non c'è o il sistema "
                      "non lo lascia partire, e la casa si rifiuta di far girare il codice dei modelli")


# K54: per dire che un programma chiuso nel recinto NON è riuscito a far partire qualcosa fuori
# bisogna per forza aspettare: non si dimostra in un istante che una cosa non succederà. 5 secondi
# bastano anche a «open», che deve avviare il Terminale. L'attesa sta qui, in un posto solo.
ATTESA_FUGA = 5
OGNI = 0.1  # si guarda ogni decimo di secondo: se il segno compare, la prova è rossa subito


def non_compare(caso, segno, secondi=ATTESA_FUGA):
    """Guarda ogni decimo di secondo, per `secondi`, che `segno` non compaia; se compare fallisce subito."""
    fine = time.monotonic() + secondi
    while time.monotonic() < fine:
        caso.assertFalse(segno.exists(), f"{segno} è comparso: qualcosa è scappato dal recinto")
        time.sleep(OGNI)
    caso.assertFalse(segno.exists(), f"{segno} è comparso: qualcosa è scappato dal recinto")


class NonCompareTest(unittest.TestCase):
    """K54: l'attesa delle prove vere del recinto; gira ovunque."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_se_il_segno_compare_fallisce_in_meno_di_un_secondo(self):
        segno = self.tmp / "segno"
        filo = threading.Timer(0.2, segno.touch)
        inizio = time.monotonic()
        filo.start()
        self.addCleanup(filo.cancel)
        with self.assertRaises(AssertionError):
            non_compare(self, segno, secondi=ATTESA_FUGA)
        self.assertLess(time.monotonic() - inizio, 1)

    def test_se_il_segno_non_compare_aspetta_tutto_il_tempo(self):
        inizio = time.monotonic()
        non_compare(self, self.tmp / "mai", secondi=0.3)
        self.assertGreaterEqual(time.monotonic() - inizio, 0.3)

    def test_l_attesa_lunga_sta_in_un_posto_solo(self):
        """Fuori da non_compare nessun time.sleep di questo file aspetta più di 2 secondi."""
        albero = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        costanti = {b.id: n.value.value for n in albero.body if isinstance(n, ast.Assign)
                    and isinstance(n.value, ast.Constant) for b in n.targets if isinstance(b, ast.Name)}
        dentro = {id(c) for f in albero.body if isinstance(f, ast.FunctionDef) and f.name == "non_compare"
                  for c in ast.walk(f)}
        lunghe = []
        for nodo in ast.walk(albero):
            if isinstance(nodo, ast.Call) and ast.unparse(nodo.func) == "time.sleep" and id(nodo) not in dentro:
                arg = nodo.args[0]
                secondi = arg.value if isinstance(arg, ast.Constant) else costanti.get(getattr(arg, "id", ""), 0)
                if secondi > 2:
                    lunghe.append(nodo.lineno)
        self.assertEqual(lunghe, [])


def profilo_di(dentro):
    """Il profilo dentro il comando pronto: dopo «-p» (prima c'è il lanciatore del gruppo, G37)."""
    return dentro.argv[dentro.argv.index("-p") + 1]


# G99: le stringhe del profilo che sono un percorso ("/…") o una regola a regex su un percorso ("^/…"),
# con le virgolette e le barre rovesciate protette come le scrive il recinto. Sono nomi di cartelle: un
# numero dentro un nome (nel cloud, una cartella dei programmi con «443» nel nome) non è una porta.
PERCORSI_DEL_PROFILO = re.compile(r'#?"\^?/(?:[^"\\]|\\.)*"')


def senza_percorsi(profilo):
    """Il profilo con i nomi delle cartelle tolti: restano le regole e ogni porta scritta in una regola."""
    return PERCORSI_DEL_PROFILO.sub('"…"', profilo)


# G99b: i pezzi di un profilo: un nome fra virgolette (resta com'è), una nota da «;» a fine riga, una
# parentesi, una parola. Spazi, tabulazioni e a-capo fra un pezzo e l'altro per il Mac non contano.
PEZZI_DEL_PROFILO = re.compile(r'#?"(?:[^"\\]|\\.)*"|;[^\n]*|[()]|[^\s()";]+')


def regole_in_fila(profilo):
    """Le regole del profilo, una per voce, riscritte tutte allo stesso modo: uno spazio solo fra le parole.

    Chi cerca una regola nel profilo la cerca qui: così la trova comunque sia scritta."""
    regole, aperte = [], 0
    for pezzo in PEZZI_DEL_PROFILO.findall(profilo):
        if pezzo.startswith(";"):
            continue
        if aperte == 0:
            regole.append("")
        attaccato = pezzo == ")" or regole[-1].endswith("(") or not regole[-1]
        regole[-1] += pezzo if attaccato else f" {pezzo}"
        aperte += {"(": 1, ")": -1}.get(pezzo, 0)
    return regole


def testo_in_fila(profilo):
    """Il profilo intero riscritto in ordine, una regola per riga: per cercarci un pezzo di regola."""
    return "\n".join(regole_in_fila(profilo))


@contextlib.contextmanager
def con_una_regola_in_piu(regola):
    """Per le rotture: finché dura, ogni profilo che il recinto scrive finisce con `regola`."""
    vero = recinto._profilo_mac
    with mock.patch.object(recinto, "_profilo_mac", side_effect=lambda *a, **k: f"{vero(*a, **k)}{regola}\n"):
        yield


def regole_che_aprono(profilo, porta):
    """Le regole che aprono una porta il cui nome comincia con `porta`, anche in mezzo ad altre porte."""
    return [regola for regola in regole_in_fila(profilo) for permesso in regola.split("(allow ")[1:]
            if any(parola.startswith(porta) for parola in permesso.partition('"')[0].split())]


class RegoleInFilaTest(unittest.TestCase):
    """G99b: una regola si riconosce comunque sia scritta."""

    def test_spazi_a_capo_tabulazioni_e_note_non_contano(self):
        for scritta in ("(allow network*)", "(allow  network*)", "(allow\n    network*)", "(allow\tnetwork*)",
                        "( allow network* )", "(allow ; una nota (con parentesi)\n network*)"):
            with self.subTest(scritta=scritta):
                self.assertEqual(regole_in_fila(f"(version 1)\n{scritta} (deny default)\n"),
                                 ["(version 1)", "(allow network*)", "(deny default)"])

    def test_i_nomi_delle_cartelle_restano_come_sono(self):
        regola = '(allow file-read* (subpath "/a  b;c)(") (literal "/d\\"  e") (regex #"^/f\\.g$"))'
        self.assertEqual(regole_in_fila(regola), [regola])

    def test_una_porta_si_trova_anche_in_mezzo_alle_altre(self):
        for regola in ("(allow network-outbound)", "(allow file-read* network*)", "(allow (with report) network*)",
                       '(if (param "x") (allow network*))', "(begin (allow signal) (allow network*))"):
            with self.subTest(regola=regola):
                self.assertEqual(regole_che_aprono(f"(deny network*)\n{regola}", "network"), [regola])

    def test_un_divieto_o_un_nome_di_cartella_non_e_una_porta_aperta(self):
        profilo = '(deny network*)\n(allow signal)\n(allow file-read* (subpath "/casa/ network"))'
        self.assertEqual(regole_che_aprono(profilo, "network"), [])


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
        self.assertEqual(regole_che_aprono(self.profilo, "network"), [])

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
        for riga in regole_in_fila(profilo):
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
        permessi = [r for r in regole_in_fila(profilo) if r.startswith("(allow file-read*")]
        for nome in (f"{u}/Library", f"{u}/.ssh", f"{u}/.config", "relativa"):
            self.assertFalse([r for r in permessi if nome in r], nome)
        self.assertFalse([r for r in permessi if f'(subpath "{u}")' in r])
        # una «bin» che sta subito dentro una cartella della cartella personale: si apre solo lei,
        # non la cartella che la contiene (lì accanto stanno spesso chiavi e impostazioni)
        self.assertTrue([r for r in permessi if f'(subpath "{u}/.orbstack/bin")' in r])
        self.assertNotIn(f'(subpath "{u}/.orbstack")', testo_in_fila(profilo))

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
        self.assertNotIn('(subpath "/")', testo_in_fila(profilo))           # mai la radice
        self.assertNotIn('(subpath "/usr/local")', riaperti)  # sta già in /usr
        # accanto ai programmi di Homebrew ci sono i dati dei suoi servizi: richiusi subito dopo
        dati = '(deny file-read* (subpath "/usr/local/var") (subpath "/opt/homebrew/var"))'
        self.assertGreater(profilo.index(dati), profilo.index(riaperti))

    def test_una_cartella_che_contiene_la_cartella_personale_non_si_riapre(self):
        u = self.casa_utente.resolve()
        profilo = self.profilo_con(f"{u.parent}:{u.parent.parent}:{u}")
        self.assertNotIn(f'(subpath "{u.parent}")', testo_in_fila(profilo).replace(f'(subpath "{u.parent}/', ""))

    def test_il_path_si_legge_dall_ambiente_di_chi_chiama(self):
        u = self.casa_utente.resolve()
        riapertura = f'(subpath "{u}/attrezzi/nodo")'
        with mock.patch.dict(os.environ, {"PATH": f"{u}/attrezzi/nodo/bin:/usr/bin"}):
            self.assertIn(riapertura, recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria",
                                                           casa_utente=u, casa=self.casa))
            # `comando` e `chiuso` passano il PATH scelto da chi chiama, se c'è
            # (qui nessun comando parte: non c'è niente da spegnere, e con questo PATH il programma `ps` non si trova)
            with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=True), \
                    mock.patch.object(recinto, "spegni_rimasti"), \
                    mock.patch.object(recinto, "_case_utente", return_value=[u]):
                opzioni = {"provvisoria": self.tmp / "provvisoria"}
                self.assertIn(riapertura, recinto.comando("true", self.lavoro, "darwin", **opzioni)[2])
                self.assertNotIn(riapertura, recinto.comando("true", self.lavoro, "darwin", percorso="/usr/bin",
                                                             **opzioni)[2])
                with recinto.chiuso("true", self.lavoro, "darwin", percorso=f"{u}/altro/x/bin") as dentro:
                    self.assertIn(f'(subpath "{u}/altro/x")', profilo_di(dentro))
                    self.assertNotIn(riapertura, profilo_di(dentro))
        with mock.patch.dict(os.environ, clear=True):  # senza PATH: nessuna riapertura
            self.assertNotIn(f"{u}/attrezzi", recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria",
                                                              casa_utente=u, casa=self.casa))

    # --- K41: si parte da «tutto vietato» e si aprono solo le porte che servono ----------------

    def test_il_profilo_parte_da_tutto_vietato(self):
        self.assertTrue(self.profilo.startswith("(version 1)\n(deny default)\n"), self.profilo[:80])
        self.assertEqual(regole_che_aprono(self.profilo, "default"), [])

    def test_le_porte_aperte_sono_solo_quelle_in_elenco(self):
        # Chi apre una porta nuova deve aggiungerla qui: così nessuna si apre per distrazione.
        import re
        aperte = set()
        for riga in regole_in_fila(self.profilo):
            if riga.startswith("(allow "):
                aperte.update(re.match(r"\(allow ((?:[a-z*-]+ ?)+)", riga).group(1).split())
        self.assertEqual(aperte, {"process-fork", "process-exec", "file-map-executable", "signal", "sysctl-read",
                                  "ipc-posix-sem", "process-info*", "file-read*", "file-read-metadata", "file-write*"})
        for porta in recinto.OPERAZIONI_DI_BASE:
            self.assertIn(porta + "\n", self.profilo)

    def test_nessuna_porta_e_aperta_a_tutto(self):
        # letture e scritture hanno sempre un posto preciso; i segnali e le notizie sui programmi solo ai propri figli
        for riga in regole_in_fila(self.profilo):
            if riga.startswith(("(allow file-read", "(allow file-write")):
                # una regola a regex vale solo se parte da un percorso preciso (^/…): i .pem delle librerie del lavoro
                self.assertRegex(riga, r'^\(allow [a-z* -]+ \((subpath "/|literal "/|regex "\^/)', riga)
        self.assertIn("(allow signal (target same-sandbox))", self.profilo)
        self.assertNotIn("(allow signal)", regole_in_fila(self.profilo))
        self.assertIn("(deny process-info*)\n(allow process-info* (target same-sandbox))", self.profilo)
        self.assertNotIn('(subpath "/dev")', testo_in_fila(self.profilo))  # di /dev solo i file che servono, non il terminale né i dischi
        self.assertNotIn("/dev/tty", self.profilo)
        for chiuso in ("(deny iokit-get-properties)", "(deny nvram*)"):
            self.assertIn(chiuso, self.profilo)

    def test_nessun_servizio_del_mac_e_aperto(self):
        self.assertEqual(recinto.SERVIZI_APERTI, ())
        self.assertEqual(regole_che_aprono(self.profilo, "mach-lookup"), [])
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
        for riga in regole_in_fila(self.profilo):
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
        self.assertNotIn(f'(subpath "{vera}")', testo_in_fila(self.profilo))
        for cartella in ("/private/var/folders", "/private/tmp", "/private/var/tmp"):
            self.assertIn(f'(subpath "{cartella}")', self.profilo)
        # le cartelle comuni si chiudono in lettura prima di riaprire il lavoro e la provvisoria
        self.assertGreater(self.profilo.index("(allow file-read* file-write*"),
                           self.profilo.index('(deny file-read* (subpath "/private/var/folders")'))

    def test_la_memoria_dei_controlli_si_legge_ma_non_si_scrive(self):
        from tools import cache_controlli
        cache = str(cache_controlli.cartella_cache("mypy").parent.resolve())
        self.assertIn(f'(allow file-read* (subpath "{cache}"))', self.profilo)
        permesso = [r for r in regole_in_fila(self.profilo) if r.startswith("(allow file-read* file-write* (subpath")]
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
            self.controlla_rete_chiusa(testo)

    def controlla_rete_chiusa(self, testo):
        self.assertIn("(deny network*)", testo)
        self.assertEqual(regole_che_aprono(testo, "network"), [])
        # G99: la porta si cerca nelle regole, non nei nomi delle cartelle (nel cloud uno ha «443» dentro)
        self.assertNotIn("443", senza_percorsi(testo))

    def profilo_con_443_nei_nomi(self):
        """Un profilo vero, con «443» nel nome della casa, del lavoro, della scorta e degli strumenti del PATH."""
        casa = self.tmp / "programmi-x443y"
        lavoro = casa / "runs" / "s443" / "lavoro"
        lavoro.mkdir(parents=True, exist_ok=True)
        strumenti = self.tmp / "cpython-3.12.443" / "bin"
        strumenti.mkdir(parents=True, exist_ok=True)
        return recinto._profilo_mac(lavoro, self.tmp / "provvisoria-443", casa_utente=self.casa_utente, casa=casa,
                                    scorta=casa / "runs" / "s443" / 'scorta "443"',
                                    percorso=f"{strumenti}:{self.casa_utente}/.nvm/v443/bin:/usr/bin")

    def test_una_cartella_con_443_nel_nome_non_e_una_porta_aperta(self):
        profilo = self.profilo_con_443_nei_nomi()
        self.assertIn("443", profilo)  # il caso del cloud c'è davvero: le cifre stanno nei nomi
        self.assertIn('scorta \\"443\\"', profilo)  # anche in un nome con le virgolette protette
        self.controlla_rete_chiusa(profilo)

    def test_una_regola_che_apre_la_porta_443_e_presa(self):
        # G99: la rottura vera, scritta dal recinto stesso, in ogni modo di scriverla: la prova resta rossa
        regole = ('(allow network-outbound (remote tcp "*:443"))',
                  '(allow network* (remote ip "localhost:443"))',
                  '(allow  network-outbound (remote tcp "*:443"))',  # due spazi
                  '(allow\n    network-outbound\n    (remote ip "*:443"))',  # su più righe
                  '(allow network-outbound (remote tcp "*:443") (literal "/usr/bin/curl"))')
        for regola in regole:
            with self.subTest(regola=regola), \
                    mock.patch.object(recinto, "OPERAZIONI_DI_BASE", (*recinto.OPERAZIONI_DI_BASE, regola)):
                profilo = self.profilo_con_443_nei_nomi()
                self.assertIn(regola, profilo)
                with self.assertRaises(AssertionError):
                    self.controlla_rete_chiusa(profilo)
                self.assertIn("443", senza_percorsi(profilo))  # la porta resta visibile anche senza i nomi

    def test_una_regola_che_apre_una_porta_e_presa_comunque_sia_scritta(self):
        # G99b: qui la regola non nomina nessuna porta «443»: la deve vedere chi cerca la regola stessa
        rete = (self.test_niente_rete, self.test_le_porte_aperte_sono_solo_quelle_in_elenco,
                lambda: self.controlla_rete_chiusa(self.profilo))
        casi = [(regola, rete) for regola in (
            "(allow network*)", "(allow  network-outbound)", "(allow\n    network-outbound)", "(allow\tnetwork-bind)",
            "( allow network*)", "(allow ; nota\n  network*)", "(allow file-read*  network*)")]
        casi += [("(allow  default)", (self.test_il_profilo_parte_da_tutto_vietato,)),
                 ("(allow\n  signal)", (self.test_nessuna_porta_e_aperta_a_tutto,)),
                 ("(allow\n  file-read*)", (self.test_nessuna_porta_e_aperta_a_tutto,)),
                 ('(allow  mach-lookup (global-name "x"))', (self.test_nessun_servizio_del_mac_e_aperto,))]
        for regola, controlli in casi:
            for controllo in controlli:
                self.la_rottura_e_presa(regola, controllo)

    def test_un_posto_aperto_per_sbaglio_e_preso_comunque_sia_scritto(self):
        # G99b: tutto il disco, tutta /dev e i posti chiusi della cartella personale, con due spazi o l'a-capo
        from tools import cache_controlli
        u = self.casa_utente.resolve()
        cache = cache_controlli.cartella_cache("mypy").parent.resolve()
        scorta = (self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti").resolve()
        disco, path = self.test_gli_strumenti_del_path_fuori_dalla_cartella_personale, self.test_le_cartelle_del_path_che_non_si_riaprono
        for regola, controllo in (
                ('(allow file-read* (subpath  "/"))', disco),
                ('(allow file-read* (subpath\n "/"))', disco),
                ('(allow file-write* (subpath  "/"))', disco),
                ('(allow file-read* (subpath  "/dev"))', self.test_nessuna_porta_e_aperta_a_tutto),
                ('(allow\n file-write* (subpath "/usr"))', self.test_le_cartelle_di_sistema_si_leggono_e_non_si_scrivono),
                (f'(allow file-write*\n (subpath "{u}/.nvm"))',
                 self.test_gli_strumenti_del_path_sotto_la_cartella_personale_si_riaprono_in_sola_lettura),
                (f'(allow\n file-read* (subpath "{u}/Library"))', path),
                (f'(allow file-read* (subpath  "{u}/.orbstack"))', path),
                (f'(allow file-read* (subpath  "{u.parent}"))',
                 self.test_una_cartella_che_contiene_la_cartella_personale_non_si_riapre),
                (f'(allow file-read* (subpath  "{Path(tempfile.gettempdir()).resolve()}"))',
                 self.test_la_cartella_provvisoria_dell_utente_non_c_e),
                (f'(allow  file-read* file-write* (subpath "{cache}"))',
                 self.test_la_memoria_dei_controlli_si_legge_ma_non_si_scrive),
                (f'(allow file-write*  (subpath "{scorta}"))', self.test_la_scorta_si_legge_ma_non_si_scrive)):
            self.la_rottura_e_presa(regola, controllo)

    def la_rottura_e_presa(self, regola, controllo):
        with self.subTest(regola=regola, controllo=getattr(controllo, "__name__", "")):
            controllo()  # senza la regola in più è verde
            with con_una_regola_in_piu(regola), mock.patch.object(self, "profilo", f"{self.profilo}{regola}\n"), \
                    self.assertRaises(AssertionError):
                controllo()

    def test_la_scorta_si_legge_ma_non_si_scrive(self):
        scorta = self.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        profilo = recinto._profilo_mac(self.lavoro, self.tmp / "provvisoria", casa_utente=self.casa_utente,
                                       casa=self.casa, scorta=scorta)
        regola = f'(allow file-read* (subpath "{scorta.resolve()}"))'
        self.assertIn(regola, profilo)
        # dopo il divieto sulle parti private della casa (runs), che altrimenti la nasconderebbe
        self.assertGreater(profilo.index(regola), profilo.index("(deny file-read* (subpath"))
        self.assertNotIn(f'file-write* (subpath "{scorta.resolve()}")', testo_in_fila(profilo))

    def test_il_parametro_rete_non_esiste_piu(self):
        with self.assertRaises(TypeError):
            recinto.comando("true", self.lavoro, rete=True, provvisoria=self.tmp / "p")
        with self.assertRaises(TypeError):
            recinto._profilo_mac(self.lavoro, self.tmp / "p", rete=True)


def togli_voci_di_prova_rimaste(limite=50):
    """G41: toglie dal portachiavi le voci «recinto-prova-…» lasciate da un giro fermato a metà.

    Sono le sole create dalle prove: hanno tutte il nome utente «recinto-prova». Una alla volta, al
    massimo `limite`, e mai una voce con un altro nome."""
    for _ in range(limite):
        trovata = subprocess.run(["/usr/bin/security", "find-generic-password", "-a", "recinto-prova"],
                                 capture_output=True, text=True, timeout=30)
        servizio = re.search(r'"svce"<blob>="(recinto-prova-[^"]*)"', trovata.stdout)
        if trovata.returncode != 0 or servizio is None:
            return
        subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", servizio.group(1), "-a",
                        "recinto-prova"], capture_output=True, timeout=30)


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
    # G41 (sessione L234): impronte rifatte apposta, semafori solo con i nomi di Python, di /opt/homebrew/etc
    # solo certificati e openssl, e accanto al «bin» profondo di .nvm si richiudono i nomi delle chiavi.
    # K44 e K48 (sessione L70): impronte rifatte apposta, chiusi i .pem, .key e .p12 delle cartelle della casa e
    # nascoste le parti private di tutte le cartelle della casa che il recinto conosce (qui solo la casa finta:
    # niente ASH_HOME, e git non trova un progetto in una cartella che non esiste). Rifatte ancora apposta dal rimedio
    # della PR 999: nel lavoro si riaprono i .pem delle librerie Python (site-packages), i certificati pubblici.
    PATH_FINTO = ("/recinto-prova/utente/.nvm/versions/node/v22/bin:/recinto-prova/utente/.orbstack/bin:"
                  "/opt/homebrew/bin:/usr/bin:/bin")
    SCORTA = Path("/recinto-prova/casa/runs/s1/lavoro.scorta-pacchetti")
    PRIMA = {None: "395af10ecfe11fd2cdc961670c68feb1652e4c1ec28f821d8de0e492ea565162",
             SCORTA: "b6f891b2b003fe8eabd4f925623e855af7caf3fec759549b250d52051e5d2a9f"}

    def test_il_profilo_del_mac_non_cambia(self):
        import hashlib
        from tools import cache_controlli
        finta = Path("/recinto-prova")  # cartelle che non esistono: lo stesso testo sul Mac e su Linux
        with mock.patch.object(cache_controlli, "cartella_cache", return_value=finta / "cache" / "mypy"), \
                mock.patch.dict(os.environ, {"ASH_HOME": ""}):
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

    def test_su_linux_il_comando_passa_da_bwrap(self):
        # Un computer finto: casa, cartella personale e strumenti di prova. Con quelli veri la stanza fruga nei programmi
        # installati, e sul Mac, dentro il recinto, una parte (i dati di Homebrew) non si può guardare: la prova cadeva.
        # Il recinto con gli strumenti veri lo provano, su Linux, RecintoVeroSuLinuxTest e StanzaVeraTest.
        lavoro, provvisoria = self.lavoro / "casa" / "runs" / "lavoro", self.lavoro / "casa" / "runs" / "p"
        attrezzi = self.lavoro.resolve() / "attrezzi" / "bin"
        for cartella in (lavoro, provvisoria, attrezzi, self.lavoro / "utente"):
            cartella.mkdir(parents=True)
        variabili = [f"{nome}={provvisoria.resolve()}" for nome in ("TMPDIR", "TMP", "TEMP")]
        percorso = f"{attrezzi}:/usr/bin:/bin"
        with mock.patch.object(recinto, "_manca_su_linux", return_value=None), \
                mock.patch.object(recinto, "_case_utente", return_value=[(self.lavoro / "utente").resolve()]), \
                mock.patch.object(recinto, "_partenza", return_value=self.lavoro / "casa"), \
                mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"), \
                mock.patch.object(sys, "executable", "/usr/bin/python3"), \
                mock.patch.dict(os.environ, {"ASH_HOME": str(self.lavoro / "casa"), "PATH": percorso}):
            testo = recinto.comando("echo ciao", lavoro, provvisoria=provvisoria, piattaforma="linux")
            lista = recinto.comando(["git", "status"], lavoro, provvisoria=provvisoria, piattaforma="linux")
            stanza = recinto._stanza_linux(lavoro, provvisoria, percorso=percorso)
        self.assertEqual(testo[0], recinto.PROGRAMMA_LINUX)
        self.assertEqual(testo[testo.index("--"):], ["--", "/usr/bin/env", *variabili, "/bin/sh", "-c", "echo ciao"])
        self.assertEqual(lista[lista.index("--"):], ["--", "/usr/bin/env", *variabili, "git", "status"])
        self.assertEqual(testo[1:testo.index("--")], stanza)
        self.assertEqual(lista[1:lista.index("--")], stanza)
        self.assertIn(str(attrezzi.parent), stanza)  # senza un PATH scritto da chi chiama, vale quello del computer

    def test_su_linux_troppi_file_da_chiudere_e_il_recinto_rifiuta(self):
        self.provvisoria.mkdir()
        mosse = ["--ro-bind", "/tappo", "/lavoro/" + "x" * 80] * 2000
        with mock.patch.object(recinto, "_manca_su_linux", return_value=None):
            with mock.patch.object(recinto, "_stanza_linux", return_value=mosse):
                recinto.comando("true", self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")  # ci sta
                with mock.patch.object(recinto, "MOSSE_LINUX_BYTE", 200_000):
                    with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                        recinto.comando("true", self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")
        self.assertIn("troppi file con un nome da chiave", str(errore.exception))
        self.assertLess(recinto.MOSSE_LINUX_BYTE, 2_000_000 - 500_000)  # resta posto per il comando e per l'ambiente

    def test_su_linux_si_contano_anche_le_parole_perche_bwrap_si_ferma_a_novemila(self):
        self.provvisoria.mkdir()
        comando = ["/bin/echo", "ciao"]
        ci_sta = ["--dir"] * (recinto.MOSSE_LINUX_PAROLE - len(self.variabili) - 1 - len(comando))
        with mock.patch.object(recinto, "_manca_su_linux", return_value=None):
            with mock.patch.object(recinto, "_stanza_linux", return_value=ci_sta):
                recinto.comando(comando, self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")
            with mock.patch.object(recinto, "_stanza_linux", return_value=[*ci_sta, "--dir"]):
                with self.assertRaises(recinto.LavoroNonAmmesso) as errore:
                    recinto.comando(comando, self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")
        self.assertIn("troppi file con un nome da chiave", str(errore.exception))
        self.assertLessEqual(recinto.MOSSE_LINUX_PAROLE, 9000 - 500)  # il limite vero di `bwrap`, con margine

    def test_su_linux_senza_bwrap_rifiuta_e_dice_perche(self):
        with mock.patch.object(recinto, "_manca_su_linux", return_value="/usr/bin/bwrap non c'è"):
            with self.assertRaises(recinto.RecintoMancante) as errore:
                recinto.comando("echo ciao", self.lavoro, provvisoria=self.provvisoria, piattaforma="linux")
        self.assertEqual(str(errore.exception), "recinto mancante: /usr/bin/bwrap non c'è, "
                                                "il codice dei modelli non si fa girare")

    def test_su_un_altro_sistema_rifiuta(self):
        with self.assertRaises(recinto.RecintoMancante) as errore:
            recinto.comando("echo ciao", self.lavoro, provvisoria=self.provvisoria, piattaforma="win32")
        self.assertIn("su questo computer (altro) il recinto non c'è", str(errore.exception))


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
            profilo = profilo_di(dentro)
            self.assertIn(f'(subpath "{dentro.provvisoria}")', profilo)
            self.assertNotIn(f'(subpath "{vera}")', testo_in_fila(profilo))

    def test_la_tmpdir_vera_aperta_e_presa_comunque_sia_scritta_la_regola(self):
        regola = f'(allow file-read* (subpath  "{Path(tempfile.gettempdir()).resolve()}"))'
        with con_una_regola_in_piu(regola), self.assertRaises(AssertionError):  # G99b
            self.test_il_profilo_ha_la_provvisoria_del_comando_e_non_la_tmpdir_vera()

    def test_due_chiamate_due_cartelle_diverse(self):
        with recinto.chiuso("true", self.lavoro, piattaforma="darwin") as uno, \
                recinto.chiuso("true", self.lavoro, piattaforma="darwin") as due:
            self.assertNotEqual(uno.provvisoria, due.provvisoria)
            self.assertTrue(uno.provvisoria.is_dir() and due.provvisoria.is_dir())
            self.assertNotIn(str(uno.provvisoria), profilo_di(due))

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
        with self.assertRaises(recinto.RecintoMancante), mock.patch.object(recinto, "_manca_su_linux", return_value="manca"):
            with recinto.chiuso("true", self.lavoro, piattaforma="linux"):
                pass
        dopo = set(recinto.cartella_provvisorie().glob("*")) if recinto.cartella_provvisorie().exists() else set()
        self.assertEqual(prima, dopo)

    def test_il_comando_riceve_tmpdir_tmp_e_temp(self):
        with recinto.chiuso(["env"], self.lavoro, piattaforma="darwin") as dentro:
            dopo_il_profilo = dentro.argv.index("-p") + 2  # prima c'è il lanciatore del gruppo (G37)
            env = dentro.argv[dopo_il_profilo:dentro.argv.index("env", dopo_il_profilo + 1)]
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
            with self.assertRaises(recinto.LavoroNonAmmesso):  # G25: anche «contenere» la casa, non solo starci dentro
                recinto._controlla_lavoro(copia.parent)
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


class CriterioDelRecintoMixin:
    """Il criterio di accettazione di K03 e di O05, provato davvero dentro il recinto: le stesse prove sul Mac
    e su Linux. Cambia solo come si accende il recinto per una cartella personale finta (`recinto_per`) e la
    frase con cui il sistema dice «qui non si entra» (`NEGATO`)."""

    NEGATO: tuple[str, ...] = ()

    def recinto_per(self, utente):
        raise NotImplementedError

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
        argv = [*self.recinto_per(utente), "/bin/cat", str(utente / ".ssh" / "id_rsa")]
        esito = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("CHIAVE-SEGRETA", esito.stdout)
        self.assertTrue(any(frase in esito.stderr for frase in self.NEGATO), esito.stderr)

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


@unittest.skipUnless(SU_LINUX, PERCHE_SALTO_LINUX)
@serve_fuori_dal_recinto("recinto")
class RecintoVeroSuLinuxTest(CriterioDelRecintoMixin, unittest.TestCase):
    """O05: il criterio di accettazione dentro il recinto vero di Linux (`bwrap`), come nei controlli di GitHub."""

    # La cartella personale nella stanza è vuota: la chiave non c'è proprio, o non si apre.
    NEGATO = ("No such file or directory", "Permission denied")

    def recinto_per(self, utente):
        (self.tmp / "p").mkdir(exist_ok=True)
        stanza = recinto._stanza_linux(self.lavoro, self.tmp / "p", casa_utente=utente)
        return [recinto.PROGRAMMA_LINUX, *stanza, "--"]


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class RecintoVeroSulMacTest(CriterioDelRecintoMixin, unittest.TestCase):
    """Il criterio di accettazione di K03 dentro il recinto vero del Mac, e le altre prove che valgono solo lì."""

    NEGATO = ("Operation not permitted",)

    def recinto_per(self, utente):
        return ["/usr/bin/sandbox-exec", "-p", recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=utente)]

    def test_open_non_fa_partire_il_terminale_fuori(self):
        segno = self.tmp / "segno-open"
        script = self.lavoro / "scappa.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(["/usr/bin/open", str(script)])
        self.assertNotEqual(esito.returncode, 0)
        non_compare(self, segno)

    def test_una_copia_di_open_non_fa_partire_il_terminale(self):
        segno = self.tmp / "segno-open-copia"
        script = self.lavoro / "scappa2.command"
        script.write_text(f"#!/bin/sh\ntouch {segno}\n")
        script.chmod(0o755)
        esito = self.gira(f"cp /usr/bin/open ./apri && ./apri {script}")
        self.assertNotEqual(esito.returncode, 0)
        non_compare(self, segno)

    def test_una_copia_di_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl-copia"
        nome = f"recinto-prova-copia-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        self.gira(f"cp /bin/launchctl ./lancia && ./lancia submit -l {nome} -- /usr/bin/touch {segno}")
        non_compare(self, segno)

    def test_launchctl_non_lancia_lavori_fuori(self):
        segno = self.tmp / "segno-launchctl"
        nome = f"recinto-prova-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/bin/launchctl", "remove", nome], capture_output=True)
        esito = self.gira(["/bin/launchctl", "submit", "-l", nome, "--", "/usr/bin/touch", str(segno)])
        self.assertNotEqual(esito.returncode, 0)
        non_compare(self, segno)

    def voce_del_portachiavi(self, preferita="gh:github.com"):
        """Una voce che fuori dal recinto si trova. Se quella solita manca se ne crea una di prova,
        fuori dal recinto, e la si toglie alla fine: così la prova non si salta mai (K45)."""
        def cerca(servizio):
            return subprocess.run(["/usr/bin/security", "find-generic-password", "-s", servizio],
                                  capture_output=True, text=True, timeout=30).returncode
        togli_voci_di_prova_rimaste()  # G41: le voci lasciate da un giro fermato a metà
        if cerca(preferita) == 0:
            return preferita
        di_prova = f"recinto-prova-{os.getpid()}"
        self.addCleanup(subprocess.run, ["/usr/bin/security", "delete-generic-password", "-s", di_prova],
                        capture_output=True, timeout=30)
        subprocess.run(["/usr/bin/security", "add-generic-password", "-s", di_prova, "-a", "recinto-prova",
                        "-w", "chiave-finta"], check=True, capture_output=True, timeout=30)
        self.assertEqual(cerca(di_prova), 0)
        return di_prova

    def test_le_voci_di_prova_rimaste_si_tolgono(self):
        # G41: se un giro si ferma a metà la sua voce resta nel portachiavi: il giro dopo la toglie.
        vecchia = "recinto-prova-vecchia"
        self.addCleanup(subprocess.run, ["/usr/bin/security", "delete-generic-password", "-s", vecchia],
                        capture_output=True, timeout=30)
        subprocess.run(["/usr/bin/security", "add-generic-password", "-U", "-s", vecchia, "-a", "recinto-prova",
                        "-w", "chiave-finta"], check=True, capture_output=True, timeout=30)
        self.voce_del_portachiavi()
        rimasta = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", vecchia],
                                 capture_output=True, timeout=30)
        self.assertNotEqual(rimasta.returncode, 0)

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


# --- G37: finite le prove, il recinto spegne tutti i programmi rimasti accesi ----------------------

# Un programmino che aggiunge una lettera al file «battito.txt» ogni decimo di secondo e scrive il suo
# numero in «pid.txt». Con «scappa» prima esce dal gruppo del comando con setsid (doppio fork: resta orfano).
# Con «testardo» non ascolta il colpo gentile (SIGTERM): si spegne solo con quello forte (SIGKILL).
BATTITO = ("import os, signal, sys, time\n"
           "if sys.argv[1:] == ['testardo']:\n"
           "    signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
           "if sys.argv[1:] == ['scappa']:\n"
           "    if os.fork(): sys.exit(0)\n"
           "    os.setsid()\n"
           "    if os.fork(): sys.exit(0)\n"
           "open('pid.txt', 'w').write(str(os.getpid()))\n"
           "while True:\n"
           "    with open('battito.txt', 'a') as f: f.write('x')\n"
           "    time.sleep(0.1)\n")


def vivo(pid):
    """Il programma c'è ancora (uno «zombie» che aspetta solo di essere raccolto non conta)."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stato = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(stato) and not stato.startswith("Z")


class ProgrammiRimastiMixin:
    """Le prove di G37 con processi veri: quello che cambia è come si lancia il comando nel recinto."""

    def prepara(self, lavoro):
        (lavoro / "battito.py").write_text(BATTITO)
        self.addCleanup(self.spegni_per_sicurezza, lavoro)

    def spegni_per_sicurezza(self, lavoro):
        try:
            os.kill(int((lavoro / "pid.txt").read_text()), 9)
        except (OSError, ValueError):
            pass

    def pid_acceso(self, lavoro):
        scadenza = time.monotonic() + 10
        while time.monotonic() < scadenza:
            testo = (lavoro / "pid.txt").read_text() if (lavoro / "pid.txt").exists() else ""
            if testo.isdigit() and (lavoro / "battito.txt").exists():
                return int(testo)
            time.sleep(0.05)
        self.fail("il programmino non è partito")

    def controlla_spento(self, lavoro, pid):
        self.assertFalse(vivo(pid), f"il programma {pid} è rimasto acceso")
        prima = (lavoro / "battito.txt").stat().st_size
        time.sleep(0.6)
        self.assertEqual((lavoro / "battito.txt").stat().st_size, prima, "il file cambia ancora")

    def comando_python(self, *argomenti):
        return " ".join(shlex.quote(a) for a in (sys.executable, "battito.py", *argomenti))

    @serve_fuori_dal_recinto("ps")
    def test_un_programma_lasciato_in_sottofondo_si_spegne(self):
        esito = self.gira(f"{self.comando_python()} >/dev/null 2>&1 & sleep 0.5; echo fatto")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        pid = self.pid_acceso(self.lavoro)
        self.controlla_spento(self.lavoro, pid)

    @serve_fuori_dal_recinto("ps")
    def test_un_programma_scappato_con_setsid_si_spegne(self):
        if sys.platform != "darwin" and not getattr(self, "STANZA_A_PARTE", False):
            self.skipTest("l'orfano scappato con setsid finisce sotto il programma numero 1 solo sul Mac: su Linux "
                          "può andare sotto un altro «raccoglitore». Lì lo spegne il recinto vero, che chiude il "
                          "comando in una stanza a parte (tests/test_recinto_linux.py)")
        esito = self.gira(f"{self.comando_python('scappa')} </dev/null >/dev/null 2>&1; sleep 0.5")
        self.assertEqual(esito.returncode, 0, esito.stderr)
        pid = self.pid_acceso(self.lavoro)
        self.controlla_spento(self.lavoro, pid)

    @serve_fuori_dal_recinto("ps")
    def test_con_il_tempo_scaduto_si_spegne_lo_stesso(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            self.gira(f"{self.comando_python()} >/dev/null 2>&1 & sleep 30", timeout=2)
        pid = self.pid_acceso(self.lavoro)
        self.controlla_spento(self.lavoro, pid)

    @serve_fuori_dal_recinto("ps")
    def test_un_programma_che_non_ascolta_il_colpo_gentile_si_spegne_per_forza(self):
        # «Prima SIGTERM, poi SIGKILL»: senza il colpo forte questo programma resterebbe acceso e il passo
        # fallirebbe dopo SECONDI_PER_SPEGNERE. Deve sparire prima, senza errore.
        partenza = time.monotonic()
        esito = self.gira(f"{self.comando_python('testardo')} >/dev/null 2>&1 & sleep 0.5; echo fatto")
        durata = time.monotonic() - partenza
        self.assertEqual((esito.returncode, esito.stdout), (0, "fatto\n"), esito.stderr)
        pid = self.pid_acceso(self.lavoro)
        self.controlla_spento(self.lavoro, pid)
        self.assertLess(durata, recinto.SECONDI_PER_SPEGNERE)

    def test_un_comando_normale_si_comporta_come_prima(self):
        esito = self.gira("echo ciao; echo attenzione >&2; exit 3")
        self.assertEqual((esito.returncode, esito.stdout, esito.stderr), (3, "ciao\n", "attenzione\n"))
        lista = self.gira([sys.executable, "-c", "print('lista')"])
        self.assertEqual((lista.returncode, lista.stdout), (0, "lista\n"))


class ProgrammiRimastiTest(ProgrammiRimastiMixin, unittest.TestCase):
    """G37 su ogni computer: il recinto vero qui è sostituito da /bin/sh, il resto di `chiuso` è quello vero."""

    def setUp(self):
        self.lavoro = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)
        self.prepara(self.lavoro)

        def senza_recinto(cmd, worktree, piattaforma=sys.platform, **_):
            return ["/bin/sh", "-c", cmd] if isinstance(cmd, str) else list(cmd)

        patcher = mock.patch.object(recinto, "comando", side_effect=senza_recinto)
        patcher.start()
        self.addCleanup(patcher.stop)

    def gira(self, comando, timeout=60):
        with recinto.chiuso(comando, self.lavoro) as dentro:
            return subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=timeout)

    def test_il_comando_ha_un_gruppo_tutto_suo(self):
        with recinto.chiuso("echo $$", self.lavoro) as dentro:
            esito = subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60)
            segno = dentro.provvisoria.with_name(dentro.provvisoria.name + ".gruppo")
            self.assertEqual(recinto._gruppi(segno), {int(esito.stdout)})
            self.assertNotEqual(int(esito.stdout), os.getpgrp())
        self.assertFalse(segno.exists())  # il segno se ne va con la provvisoria

    def test_un_recinto_scritto_senza_cartella_si_cerca_nel_path(self):
        # Come prima di G37: il primo pezzo del comando pronto può essere un nome solo (su Linux, nelle prove).
        with mock.patch.object(recinto, "comando", return_value=["echo", "ciao"]), \
                recinto.chiuso("echo ciao", self.lavoro) as dentro:
            esito = subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60)
        self.assertEqual((esito.returncode, esito.stdout.strip()), (0, "ciao"), esito.stderr)

    @serve_fuori_dal_recinto("ps")
    def test_chi_chiama_con_un_gruppo_suo_va_bene_lo_stesso(self):
        with recinto.chiuso(f"{self.comando_python()} >/dev/null 2>&1 & sleep 0.3", self.lavoro) as dentro:
            esito = subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=60,
                                   start_new_session=True)
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.controlla_spento(self.lavoro, self.pid_acceso(self.lavoro))

    def test_senza_recinto_non_si_cerca_niente(self):
        with mock.patch.object(recinto, "comando", side_effect=recinto.RecintoMancante("manca")), \
                mock.patch.object(recinto, "spegni_rimasti") as spegni:
            with self.assertRaises(recinto.RecintoMancante):
                with recinto.chiuso("true", self.lavoro):
                    pass
        spegni.assert_not_called()

    @serve_fuori_dal_recinto("ps")
    def test_un_programma_che_non_si_spegne_fa_fallire_il_passo(self):
        figlio = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        self.addCleanup(figlio.wait)
        self.addCleanup(figlio.kill)
        with mock.patch.object(recinto.os, "kill"), mock.patch.object(recinto.os, "killpg"):
            with self.assertRaises(recinto.ProgrammaRimastoAcceso) as errore:
                recinto.spegni_rimasti([self.lavoro], {figlio.pid}, time.time() - 5, attesa=0.3)
        self.assertIn(f"il lavoro ha lasciato acceso un programma che non si spegne: {figlio.pid} ",
                      str(errore.exception))
        self.assertIsInstance(errore.exception, recinto.RecintoMancante)  # chi chiama lo tratta già così
        # con i segnali veri si spegne: con garbo prima, per forza poi
        recinto.spegni_rimasti([self.lavoro], {figlio.pid}, time.time() - 5)
        self.assertIsNotNone(figlio.wait(timeout=10))


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class ProgrammiRimastiNelRecintoVeroTest(ProgrammiRimastiMixin, unittest.TestCase):
    """G37 con il recinto vero del Mac: il criterio di accettazione dell'ordine."""

    def setUp(self):
        self.lavoro = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.lavoro, ignore_errors=True)
        self.prepara(self.lavoro)

    def gira(self, comando, timeout=60):
        percorso = os.environ.get("PATH", "/usr/bin:/bin")
        with recinto.chiuso(comando, self.lavoro, percorso=percorso) as dentro:
            env = {"PATH": percorso, "HOME": str(dentro.casa_finta)}
            return subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=timeout,
                                  env=env)


def processo(pid, genitore=1, gruppo=None, utente=None, partito=100.0, stato="S", comando="prova"):
    return recinto.Processo(pid, genitore, gruppo or pid, os.getuid() if utente is None else utente, partito,
                            stato, comando)


class QualiProgrammiSpegnereTest(unittest.TestCase):
    """G37: la scelta dei programmi da spegnere, su un elenco finto (vale su ogni computer)."""

    LAVORO = Path("/lavoro/runs/s1/worktree")
    IO = 500

    def scegli(self, *altri, gruppi=(), cartelle=None, inizio=50.0):
        io = processo(self.IO, genitore=400, partito=1.0)
        nonno = processo(400, genitore=1, partito=1.0)
        presi = recinto._da_spegnere([nonno, io, *altri], self.IO, set(gruppi), [self.LAVORO], inizio,
                                     lambda pids: {p: c for p, c in (cartelle or {}).items() if p in pids})
        return [p.pid for p in presi]

    def test_il_gruppo_del_comando_si_spegne_tutto(self):
        self.assertEqual(self.scegli(processo(601, genitore=1, gruppo=600), processo(602, genitore=601, gruppo=600),
                                     gruppi={600}), [601, 602])

    def test_un_orfano_che_nomina_il_lavoro_si_spegne(self):
        nomina = processo(701, comando=f"python {self.LAVORO}/scappa.py")
        dentro = processo(702, comando=f"cat {self.LAVORO}")
        fratello = processo(703, comando=f"python {self.LAVORO}-altro/x.py")  # un'altra cartella dal nome più lungo
        self.assertEqual(self.scegli(nomina, dentro, fratello), [701, 702])

    def test_un_orfano_che_lavora_nel_lavoro_si_spegne_e_i_suoi_figli_con_lui(self):
        orfano = processo(801)
        figlio = processo(802, genitore=801)
        altrove = processo(803)
        cartelle = {801: self.LAVORO / "sotto", 803: Path("/altrove")}
        self.assertEqual(self.scegli(orfano, figlio, altrove, cartelle=cartelle), [801, 802])

    def test_prima_con_garbo_e_si_smette_appena_e_spento(self):
        # S22: con un elenco finto gira anche nel recinto, dove i programmi accesi non si possono guardare
        acceso = processo(601, genitore=1, gruppo=600, comando="python resta.py")
        elenca = mock.Mock(side_effect=[[acceso], [acceso], []])
        with mock.patch.object(recinto.os, "kill") as kill, mock.patch.object(recinto.os, "killpg") as killpg:
            recinto.spegni_rimasti([self.LAVORO], {600}, 50.0, elenca=elenca, cartelle=lambda _pids: {})
        self.assertEqual({c.args for c in kill.call_args_list}, {(601, signal.SIGTERM)})
        self.assertEqual({c.args for c in killpg.call_args_list}, {(600, signal.SIGTERM)})
        self.assertEqual(elenca.call_count, 3)

    def test_chi_non_si_spegne_ferma_il_passo_col_suo_nome(self):
        acceso = processo(601, genitore=1, gruppo=600, comando="python resta.py")
        with self.assertRaisesRegex(recinto.ProgrammaRimastoAcceso, "non si spegne: 601 python resta.py"):
            recinto.spegni_rimasti([self.LAVORO], {600}, 50.0, attesa=0, elenca=lambda: [acceso], cartelle=lambda _pids: {})

    def test_mai_chi_chiama_i_suoi_figli_i_vecchi_gli_altri_utenti_e_gli_zombie(self):
        nel_lavoro = f"git -C {self.LAVORO} status"
        figlio_di_chi_chiama = processo(901, genitore=self.IO, comando=nel_lavoro)
        nipote = processo(902, genitore=901, comando=nel_lavoro)
        vecchio = processo(903, partito=10.0, comando=nel_lavoro)
        altro_utente = processo(904, utente=os.getuid() + 1, comando=nel_lavoro)
        zombie = processo(905, stato="Z", comando=nel_lavoro)
        figlio_di_un_vecchio = processo(906, genitore=403, comando=nel_lavoro)  # una finestra del terminale
        terminale = processo(403, partito=10.0)
        self.assertEqual(self.scegli(figlio_di_chi_chiama, nipote, vecchio, altro_utente, zombie,
                                     figlio_di_un_vecchio, terminale, gruppi={self.IO}), [])

    def test_il_gruppo_di_chi_chiama_non_si_spegne_mai(self):
        stesso_gruppo = processo(1001, genitore=self.IO, gruppo=os.getpgrp())
        self.assertEqual(self.scegli(stesso_gruppo, gruppi={os.getpgrp()}), [])

    def test_senza_dubbi_non_si_guardano_le_cartelle(self):
        guardate = []
        recinto._da_spegnere([processo(self.IO, partito=1.0)], self.IO, set(), [self.LAVORO], 50.0,
                             lambda pids: guardate.append(pids) or {})
        self.assertEqual(guardate, [])

    def test_un_programma_gia_spento_non_ferma_gli_altri(self):
        # Tra la lista e il segnale un programma può spegnersi da solo: il segnale non arriva, si va avanti.
        primo, secondo = processo(901, gruppo=900), processo(902, gruppo=900)
        with mock.patch.object(recinto.os, "killpg", side_effect=ProcessLookupError) as killpg, \
                mock.patch.object(recinto.os, "kill", side_effect=ProcessLookupError) as kill:
            recinto._manda(15, [primo, secondo], {900})
        killpg.assert_called_once_with(900, 15)
        self.assertEqual([c.args for c in kill.call_args_list], [(901, 15), (902, 15)])


class ElencoDeiProgrammiTest(unittest.TestCase):
    """G37: come si leggono `ps`, /proc e `lsof` (vale su ogni computer)."""

    def test_secondi_di_ps(self):
        self.assertEqual([recinto._secondi(d) for d in ("00:05", "01:02", "01:00:00", "2-00:00:01")],
                         [5, 62, 3600, 2 * 86400 + 1])

    def test_le_righe_di_ps(self):
        testo = (" 12  1 12 501   00:03 S    python scappa.py --via\n"
                 "  13 12 12 501 01:00 Ss\n"
                 "intestazione che non conta\n")
        primo, secondo = recinto._leggi_ps(testo, 1000.0)
        self.assertEqual(primo, recinto.Processo(12, 1, 12, 501, 997.0, "S", "python scappa.py --via"))
        self.assertEqual((secondo.pid, secondo.partito, secondo.comando), (13, 940.0, ""))

    @serve_fuori_dal_recinto("ps")
    def test_ps_vero_vede_anche_chi_chiama(self):
        processi = recinto._processi()
        io = next(p for p in processi if p.pid == os.getpid())
        self.assertEqual((io.utente, io.genitore), (os.getuid(), os.getppid()))
        self.assertLessEqual(io.partito, time.time())

    def test_se_ps_non_risponde_il_passo_fallisce(self):
        rotto = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "", "ps: vietato"))
        with self.assertRaises(recinto.ProgrammaRimastoAcceso) as errore:
            recinto._processi(esegui=rotto)
        self.assertIn("ps: vietato", str(errore.exception))
        with self.assertRaises(recinto.ProgrammaRimastoAcceso):
            recinto._processi(esegui=mock.Mock(side_effect=OSError("manca")))

    def test_le_cartelle_da_proc(self):
        with tempfile.TemporaryDirectory() as finto:
            proc = Path(finto)
            (proc / "7").mkdir()
            (proc / "7" / "cwd").symlink_to("/dove/lavora")
            (proc / "self").mkdir()
            (proc / "self" / "cwd").symlink_to(finto)
            self.assertEqual(recinto._cartelle_di_lavoro([7, 8], proc=proc), {7: Path("/dove/lavora")})

    def test_le_cartelle_da_lsof(self):
        uscita = "p7\nfcwd\nn/dove/lavora\np8\nfcwd\nn/altrove\n"
        finto = mock.Mock(return_value=subprocess.CompletedProcess([], 0, uscita, ""))
        with mock.patch.object(recinto.shutil, "which", return_value="/usr/sbin/lsof"):
            self.assertEqual(recinto._cartelle_da_lsof([7, 8], esegui=finto),
                             {7: Path("/dove/lavora"), 8: Path("/altrove")})
            self.assertIn("7,8", finto.call_args.args[0])
            self.assertEqual(recinto._cartelle_da_lsof([7], esegui=mock.Mock(side_effect=OSError("no"))), {})
        with mock.patch.object(recinto.shutil, "which", return_value=None):
            self.assertEqual(recinto._cartelle_da_lsof([7], esegui=finto), {})

    def test_senza_proc_si_usa_lsof(self):
        with mock.patch.object(recinto, "_cartelle_da_lsof", return_value={1: Path("/x")}) as lsof:
            self.assertEqual(recinto._cartelle_di_lavoro([1], proc=Path("/non-esiste")), {1: Path("/x")})
        lsof.assert_called_once_with([1])

    @serve_fuori_dal_recinto("ps")
    def test_lsof_vero_trova_la_cartella_di_un_programma(self):
        if not Path("/usr/sbin/lsof").exists() and shutil.which("lsof") is None:
            self.skipTest("lsof non installato")
        with tempfile.TemporaryDirectory() as cartella:
            figlio = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], cwd=cartella)
            self.addCleanup(figlio.wait)
            self.addCleanup(figlio.kill)
            trovate = recinto._cartelle_da_lsof([figlio.pid])
            self.assertEqual(trovate.get(figlio.pid), Path(cartella).resolve())

    def test_il_segno_del_gruppo(self):
        with tempfile.TemporaryDirectory() as cartella:
            segno = Path(cartella) / "p.gruppo"
            self.assertEqual(recinto._gruppi(segno), set())
            segno.write_text("123\n1\nnon-un-numero\n456\n")
            self.assertEqual(recinto._gruppi(segno), {123, 456})


# --- G41: quattro rifiniture al recinto chiuso ------------------------------------------------------

class RifinitureDelProfiloTest(unittest.TestCase):
    """G41: le regole nuove scritte nel profilo (si leggono su ogni computer)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.utente = self.tmp / "utente"
        self.casa = self.tmp / "casa"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.lavoro.mkdir(parents=True)

    def profilo(self, percorso, **opzioni):
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            return recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=self.utente, casa=self.casa,
                                        percorso=percorso, **opzioni)

    def test_accanto_a_un_bin_profondo_le_chiavi_si_richiudono(self):
        profondo = self.utente / ".nvm" / "versions" / "node" / "v22"
        profilo = self.profilo(f"{profondo}/bin:{self.utente}/.orbstack/bin:/opt/homebrew/bin:/usr/bin")
        righe = [r for r in profilo.splitlines() if "credentials[^/]*" in r]
        self.assertEqual(len(righe), 1, profilo)  # solo il «bin» profondo nella cartella personale
        riga = righe[0]
        self.assertIn(recinto._regex_di(profondo).replace("\\", "\\\\"), riga)  # nel profilo ogni barra all’indietro è doppia
        for nome in (r"\\.env[^/]*", r"\\.npmrc", r"\\.netrc", r"[^/]*\\.pem", r"[^/]*\\.key",
                     r"\\.ssh", r"\\.aws", r"\\.config/gh"):
            self.assertIn(nome, riga)
        self.assertTrue(riga.startswith("(deny file-read* (regex "))
        self.assertEqual(profilo.splitlines()[-1], riga)  # in fondo: vince sulle riaperture

    def test_le_regex_trattano_i_segni_speciali_come_lettere(self):
        self.assertEqual(recinto._regex_di(Path("/a.b/c+d/(e)[f]")), r"/a\.b/c\+d/\(e\)\[f\]")

    def test_di_homebrew_etc_si_leggono_solo_certificati_e_openssl(self):
        finta = self.tmp / "hb" / "etc"
        profilo = self.profilo(f"{self.tmp / 'hb' / 'bin'}:/usr/bin", impostazioni_homebrew=finta)
        self.assertIn(f'(deny file-read* (subpath "{finta}"))', profilo)
        openssl = recinto._stringa(f"^{recinto._regex_di(finta)}/(openssl)[^/]*(/|$)")
        self.assertIn(f'(allow file-read* (subpath "{finta}/ca-certificates") (subpath "{finta}/gitconfig") '
                      f'(regex {openssl}))', profilo)
        # senza Homebrew nel PATH la sua cartella non è riaperta: niente regole in più
        self.assertNotIn(str(finta), self.profilo("/usr/bin", impostazioni_homebrew=finta))

    def test_i_semafori_solo_con_i_nomi_di_python(self):
        profilo = self.profilo("/usr/bin")
        self.assertIn('(allow ipc-posix-sem (ipc-posix-name-prefix "/mp-"))', profilo)
        self.assertNotIn("(allow ipc-posix-sem)", regole_in_fila(profilo))

    def test_i_semafori_aperti_a_tutti_sono_presi_comunque_sia_scritta_la_regola(self):
        with con_una_regola_in_piu("(allow  ipc-posix-sem)"), self.assertRaises(AssertionError):  # G99b
            self.test_i_semafori_solo_con_i_nomi_di_python()

    def test_una_cartella_vista_due_volte_resta_una_e_profonda(self):
        profondo = self.utente / "attrezzi" / "pitone" / "v3"
        with mock.patch.object(sys, "prefix", str(profondo)), mock.patch.object(sys, "base_prefix", str(profondo)):
            trovate = recinto._strumenti_del_path(f"{profondo}/bin", [self.utente])
        self.assertEqual(trovate, [(profondo, True)])


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class RifinitureNelRecintoVeroTest(unittest.TestCase):
    """G41 con il recinto vero del Mac: le quattro finestre con lo spiraglio sono chiuse."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        # una cartella nella cartella personale vera: lì un «bin» in fondo fa riaprire la cartella dello strumento
        self.casa_vera = Path(tempfile.mkdtemp(prefix=".recinto-prova-", dir=Path.home())).resolve()
        self.addCleanup(shutil.rmtree, self.casa_vera, ignore_errors=True)

    def gira(self, argv, percorso, **opzioni):
        profilo = recinto._profilo_mac(self.lavoro, self.tmp / "p", percorso=percorso, **opzioni)
        return subprocess.run([recinto.PROGRAMMA_MAC, "-p", profilo, *argv], cwd=self.lavoro, capture_output=True,
                              text=True, timeout=120, env={"PATH": percorso, "HOME": str(self.tmp)})

    def strumento(self, *parti):
        cartella = self.casa_vera.joinpath(*parti)
        (cartella / "bin").mkdir(parents=True)
        (cartella / "lib").mkdir()
        (cartella / "lib" / "pezzo.txt").write_text("PEZZO-DELLO-STRUMENTO")
        attrezzo = cartella / "bin" / "attrezzo"
        attrezzo.write_text(f"#!/bin/sh\ncat {shlex.quote(str(cartella / 'lib' / 'pezzo.txt'))}\n")
        attrezzo.chmod(0o755)
        return cartella

    def test_le_chiavi_accanto_a_un_bin_profondo_non_si_leggono(self):
        cartella = self.strumento("attrezzi", "v1")
        segreti = {cartella / ".env": "SEGRETO-ENV", cartella / "chiave.pem": "SEGRETO-PEM",
                   cartella / "lib" / "firma.key": "SEGRETO-KEY", cartella / "credentials.json": "SEGRETO-CRED",
                   cartella / ".ssh" / "id_rsa": "SEGRETO-SSH", cartella / ".config" / "gh" / "hosts.yml": "SEGRETO-GH"}
        for file, testo in segreti.items():
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(testo)
        percorso = f"{cartella / 'bin'}:/usr/bin:/bin"
        partito = self.gira(["attrezzo"], percorso)
        self.assertEqual((partito.returncode, partito.stdout.strip()), (0, "PEZZO-DELLO-STRUMENTO"), partito.stderr)
        for file, testo in segreti.items():
            with self.subTest(file=file.name):
                esito = self.gira(["/bin/cat", str(file)], percorso)
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn(testo, esito.stdout)

    def test_di_homebrew_etc_si_leggono_solo_certificati_e_openssl(self):
        brew = self.strumento("hb")
        etc = brew / "etc"
        file = {etc / "altra" / "segno.txt": False, etc / "segno-sciolto.txt": False,
                etc / "openssl@3" / "openssl.cnf": True, etc / "openssl@4" / "cert.txt": True,
                etc / "ca-certificates" / "cert.txt": True, etc / "gitconfig": True}
        for percorso_file in file:
            percorso_file.parent.mkdir(parents=True, exist_ok=True)
            percorso_file.write_text("SEGNO-HOMEBREW")
        percorso = f"{brew / 'bin'}:/usr/bin:/bin"
        for percorso_file, si_legge in file.items():
            with self.subTest(file=str(percorso_file.relative_to(etc))):
                esito = self.gira(["/bin/cat", str(percorso_file)], percorso, impostazioni_homebrew=etc)
                self.assertEqual("SEGNO-HOMEBREW" in esito.stdout, si_legge, esito.stderr)
        self.assertEqual(self.gira(["attrezzo"], percorso, impostazioni_homebrew=etc).returncode, 0)

    def test_i_certificati_veri_di_homebrew_si_leggono(self):
        python = Path("/opt/homebrew/bin/python3")  # solo-mac: ok (prova del recinto del Mac)
        if not python.exists():
            self.skipTest("Python di Homebrew non installato")
        codice = "import ssl; p = ssl.get_default_verify_paths().openssl_cafile; open(p).read(); print('letto')"
        esito = self.gira([str(python), "-c", codice], f"{python.parent}:/usr/bin:/bin")
        self.assertEqual((esito.returncode, esito.stdout.strip()), (0, "letto"), esito.stderr)
        fuori = Path("/opt/homebrew/etc/paths")  # solo-mac: ok (prova del recinto del Mac)
        if fuori.exists():
            self.assertNotEqual(self.gira(["/bin/cat", str(fuori)], f"{python.parent}:/usr/bin:/bin").returncode, 0)

    def test_un_semaforo_con_un_nome_qualunque_non_si_apre(self):
        codice = ("import _multiprocessing, sys\n"
                  "nome = sys.argv[1]\n"
                  "try:\n    _multiprocessing.SemLock(1, 1, 1, nome, True)\n"
                  "except OSError as e:\n    print('chiuso', e.errno)\n"
                  "else:\n    print('aperto')\n")
        percorso = f"{Path(sys.executable).parent}:/usr/bin:/bin"
        qualunque = self.gira([sys.executable, "-c", codice, f"/recinto-prova-{os.getpid()}"], percorso)
        di_python = self.gira([sys.executable, "-c", codice, f"/mp-prova-{os.getpid()}"], percorso)
        self.assertEqual(qualunque.stdout.split()[:1], ["chiuso"], qualunque.stderr)
        self.assertEqual(di_python.stdout.strip(), "aperto", di_python.stderr)

    def test_multiprocessing_funziona_ancora(self):
        codice = ("import multiprocessing as m\n"
                  "blocco = m.Lock()\n"
                  "with blocco:\n    pass\n"
                  "semaforo = m.Semaphore(2)\n"
                  "print('funziona', semaforo.acquire(), semaforo.acquire(), semaforo.acquire(False))\n")
        esito = self.gira([sys.executable, "-c", codice], f"{Path(sys.executable).parent}:/usr/bin:/bin")
        self.assertEqual((esito.returncode, esito.stdout.strip()), (0, "funziona True True False"), esito.stderr)


# --- K44, K48 e K46 (sessione L70) ------------------------------------------------------------------

def _git_prova(cartella, *argomenti):
    git = ["git", "-c", "user.name=prova", "-c", "user.email=prova@esempio.it", "-c", "commit.gpgsign=false"]
    senza_git = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    subprocess.run([*git, "-C", str(cartella), *argomenti], check=True, capture_output=True, timeout=60, env={**senza_git, **FOGLIO})


def casa_con_copia(radice: Path) -> tuple[Path, Path]:
    """Un progetto git finto (la casa vera) con una copia di lavoro in work/tema."""
    principale = radice / "casa"
    principale.mkdir(parents=True)
    _git_prova(principale, "init", "-q", ".")
    (principale / "README.md").write_text("CODICE-DELLA-CASA\n")
    _git_prova(principale, "add", "README.md")
    _git_prova(principale, "commit", "-q", "-m", "primo")
    copia = principale / "work" / "tema"
    _git_prova(principale, "worktree", "add", "-q", "-b", "ai/tema", str(copia))
    return principale.resolve(), copia.resolve()


class ChiaviDellaCasaTest(unittest.TestCase):
    """K44: i .pem, .key e .p12 della casa sono chiusi; in /dev si scrive solo in /dev/null e nei canali aperti."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.casa = self.tmp / "casa"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.lavoro.mkdir(parents=True)

    def profilo(self, prefisso="/usr"):
        with mock.patch.object(sys, "prefix", prefisso), mock.patch.object(sys, "base_prefix", prefisso), \
                mock.patch.dict(os.environ, {"ASH_HOME": ""}):
            return recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=self.tmp / "utente", casa=self.casa,
                                        percorso="/usr/bin:/bin")

    @staticmethod
    def regex(cartella):
        return f"(regex {recinto._stringa(f'^{recinto._regex_di(cartella)}/(.*/)?[^/]*[.]X$')})".replace(
            "[.]X", "\\\\.([pP][eE][mM]|[kK][eE][yY]|[pP]12)")

    def test_le_chiavi_della_casa_sono_chiuse_anche_con_le_maiuscole(self):
        profilo = self.profilo()
        regola = f"(deny file-read* {self.regex(self.casa)})"
        self.assertIn(regola, profilo)
        # dopo i permessi del lavoro: una chiave messa nel lavoro resta chiusa
        lavoro = f'(allow file-read* file-write* (subpath "{self.lavoro}")'
        self.assertGreater(profilo.index(regola), profilo.index(lavoro))
        espressione = re.compile(f"^{re.escape(str(self.casa))}/(.*/)?[^/]*\\.([pP][eE][mM]|[kK][eE][yY]|[pP]12)$")
        for nome, chiuso in (("prova.pem", True), ("a/b/firma.KEY", True), ("x.p12", True), ("tools/a.py", False),
                             ("note.pem.txt", False), ("chiave", False)):
            with self.subTest(nome):
                self.assertEqual(bool(espressione.match(f"{self.casa}/{nome}")), chiuso)

    def test_i_certificati_pubblici_del_python_della_casa_restano_leggibili(self):
        venv = self.casa / ".venv"
        profilo = self.profilo(str(venv))
        riapre = f"(allow file-read* {self.regex(venv)})"
        self.assertIn(riapre, profilo)
        chiude = profilo.index(f"(deny file-read* {self.regex(self.casa)})")
        self.assertGreater(profilo.index(riapre), chiude)
        # i .env e le chiavi dell'utente si richiudono dopo, anche dentro il Python della casa
        self.assertGreater(profilo.index(recinto.NOMI_CON_CHIAVI), profilo.index(riapre))
        self.assertNotIn(riapre, self.profilo())

    def test_nel_lavoro_si_riaprono_solo_i_pem_delle_librerie_python(self):
        """Rimedio della PR 999: il .venv del progetto nel lavoro tiene il certificato pubblico di certifi,
        che pip e httpx leggono; si riapre solo lui (i .pem sotto site-packages), non le altre chiavi."""
        profilo = self.profilo()
        librerie = (f"^{recinto._regex_di(self.lavoro)}/(.*/)?site-packages/(.*/)?[^/]*\\.([pP][eE][mM])$")
        riapre = f"(allow file-read* (regex {recinto._stringa(librerie)}))"
        self.assertIn(riapre, profilo)
        # dopo il divieto delle chiavi della casa, prima dei divieti sui .env e sulle chiavi dell'utente
        self.assertGreater(profilo.index(riapre), profilo.index(f"(deny file-read* {self.regex(self.casa)})"))
        self.assertGreater(profilo.index(recinto.NOMI_CON_CHIAVI), profilo.index(riapre))
        espressione = re.compile(librerie)
        venv = f"{self.lavoro}/.venv/lib/python3.14/site-packages"
        for percorso, aperto in ((f"{venv}/certifi/cacert.pem", True),
                                 (f"{venv}/pip/_vendor/certifi/cacert.pem", True),
                                 (f"{venv}/CERT.PEM", True),
                                 (f"{self.lavoro}/prova.pem", False),
                                 (f"{venv}/firma.key", False),
                                 (f"{venv}/certificato.p12", False),
                                 (f"{self.lavoro}/site-packages-finto/a.pem", False),
                                 (f"{self.lavoro}/finto-site-packages/a.pem", False),
                                 (f"{self.casa}/.venv/lib/site-packages/a.pem", False),
                                 (f"{self.lavoro}.altro/site-packages/a.pem", False)):
            with self.subTest(percorso):
                self.assertEqual(bool(espressione.match(percorso)), aperto)

    def test_in_dev_si_scrive_solo_in_dev_null_e_nei_canali_aperti(self):
        scritture = [riga for riga in regole_in_fila(self.profilo())
                     if riga.startswith("(allow") and "file-write" in riga and '"/dev' in riga]
        self.assertEqual(scritture, ['(allow file-read* file-write* (literal "/dev/null") (subpath "/dev/fd"))'])

    def test_un_altro_posto_di_dev_in_scrittura_e_preso_comunque_sia_scritta_la_regola(self):
        with con_una_regola_in_piu('(allow file-write*\n (literal "/dev/disk0"))'), self.assertRaises(AssertionError):  # G99b
            self.test_in_dev_si_scrive_solo_in_dev_null_e_nei_canali_aperti()


class CaseDellaCasaTest(unittest.TestCase):
    """K48: il profilo nasconde le parti private di tutte le cartelle della casa che conosce."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.principale, self.copia = casa_con_copia(self.tmp)
        self.lavoro = self.copia / "runs" / "s1" / "lavoro"
        self.lavoro.mkdir(parents=True)
        self.utente = self.tmp / "utente"
        senza = mock.patch.dict(os.environ, {"ASH_HOME": ""})
        senza.start()
        self.addCleanup(senza.stop)

    def profilo(self):
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            return recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=self.utente, casa=self.copia,
                                        percorso="/usr/bin:/bin")

    def divieto(self, cartella):
        return f'(subpath "{cartella}")'

    def test_dalla_copia_si_nascondono_anche_le_parti_private_della_casa_vera(self):
        profilo = self.profilo()
        for casa in (self.copia, self.principale):
            for nome in ("runs", "databases"):
                with self.subTest(casa=casa.name, nome=nome):
                    self.assertIn(self.divieto(casa / nome), profilo)

    def test_il_codice_della_copia_si_riapre_e_le_sue_parti_private_si_richiudono(self):
        profilo = self.profilo()
        chiude_work = profilo.index(self.divieto(self.principale / "work"))
        riapre = profilo.index(f'(allow file-read* (subpath "{self.copia}"))', chiude_work)
        self.assertGreater(profilo.index(self.divieto(self.copia / "runs"), riapre), riapre)
        # il lavoro si riapre dopo tutte le parti private
        self.assertGreater(profilo.index(f'(allow file-read* file-write* (subpath "{self.lavoro}")'), riapre)

    def test_con_ash_home_si_nascondono_anche_le_sue(self):
        altra = self.tmp / "altra-casa"
        with mock.patch.dict(os.environ, {"ASH_HOME": str(altra)}):
            profilo = self.profilo()
        for casa in (self.copia, self.principale, altra):
            for nome in ("runs", "databases"):
                with self.subTest(casa=casa.name, nome=nome):
                    self.assertIn(self.divieto(casa / nome), profilo)

    def test_le_case_conosciute(self):
        self.assertEqual(recinto.case_della_casa(self.copia, [self.utente]), [self.copia, self.principale])
        self.assertEqual(recinto.case_della_casa(self.principale, [self.utente]), [self.principale])
        with mock.patch.dict(os.environ, {"ASH_HOME": str(self.tmp / "a")}):
            self.assertEqual(recinto.case_della_casa(self.copia, [self.utente]),
                             [self.tmp / "a", self.copia, self.principale])

    def test_se_git_non_risponde_si_nasconde_la_casa_di_ripiego_se_c_e(self):
        fuori = self.tmp / "fuori"
        fuori.mkdir()
        rotto = mock.Mock(return_value=subprocess.CompletedProcess([], 128, "", "non è un deposito"))
        self.assertEqual(recinto.case_della_casa(fuori, [self.utente], esegui=rotto), [fuori])
        (self.utente / recinto.CASA_DI_RIPIEGO).mkdir(parents=True)
        self.assertEqual(recinto.case_della_casa(fuori, [self.utente], esegui=rotto),
                         [fuori, self.utente / recinto.CASA_DI_RIPIEGO])
        for guasto in (OSError("git manca"), subprocess.TimeoutExpired("git", 30)):
            with self.subTest(guasto=type(guasto).__name__):
                self.assertIsNone(recinto._principale(fuori, mock.Mock(side_effect=guasto)))
        strano = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "/srv/deposito.git\n", ""))
        self.assertIsNone(recinto._principale(fuori, strano))

    def test_git_non_si_fa_sviare_dalle_variabili_di_git(self):
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.tmp / "altro" / ".git")}):
            self.assertEqual(recinto._principale(self.copia), self.principale)

    def test_senza_casa_data_si_parte_dalla_cartella_del_codice(self):
        with mock.patch.object(recinto, "_principale", return_value=None) as principale:
            case = recinto.case_della_casa(case_utente=[self.utente])
        self.assertEqual(case, [Path(recinto.__file__).resolve().parent.parent])
        self.assertEqual(principale.call_args.args[0], Path(recinto.__file__).resolve().parent.parent)


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class FessureChiuseNelRecintoVeroTest(unittest.TestCase):
    """K44 e K48 con il recinto vero del Mac (i criteri di accettazione)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()
        # una casa vera finta nella cartella personale vera, tolta alla fine
        self.radice = Path(tempfile.mkdtemp(prefix=".recinto-prova-", dir=Path.home())).resolve()
        self.addCleanup(shutil.rmtree, self.radice, ignore_errors=True)

    def gira(self, argv, casa, percorso="/usr/bin:/bin"):
        with mock.patch.dict(os.environ, {"ASH_HOME": ""}):
            profilo = recinto._profilo_mac(self.lavoro, self.tmp / "p", casa_utente=self.tmp / "utente", casa=casa,
                                           percorso=percorso)
        return subprocess.run([recinto.PROGRAMMA_MAC, "-p", profilo, *argv], cwd=self.lavoro, capture_output=True,
                              text=True, timeout=120, env={"PATH": percorso, "HOME": str(self.tmp)})

    def test_una_chiave_nella_casa_non_si_legge(self):
        casa = self.radice / "casa"
        casa.mkdir()
        (casa / "codice.txt").write_text("CODICE")
        for nome in ("prova.pem", "firma.key", "certificato.p12", "MAIUSCOLA.PEM"):
            (casa / nome).write_text("SEGNO-K44")
        self.assertEqual(self.gira(["/bin/cat", str(casa / "codice.txt")], casa).stdout, "CODICE")
        for nome in ("prova.pem", "firma.key", "certificato.p12", "MAIUSCOLA.PEM", "Prova.Pem"):
            with self.subTest(nome):
                esito = self.gira(["/bin/cat", str(casa / nome)], casa)
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("SEGNO-K44", esito.stdout)

    def test_in_dev_non_nasce_un_file_nuovo_e_dev_null_si_usa(self):
        casa = self.radice / "casa"
        casa.mkdir()
        nuovo = Path("/dev") / f"recinto-prova-{os.getpid()}"
        esito = self.gira(["/bin/sh", "-c", f"echo x > {nuovo}"], casa)
        self.assertNotEqual(esito.returncode, 0)
        self.assertFalse(nuovo.exists())
        self.assertEqual(self.gira(["/bin/sh", "-c", "echo x > /dev/null"], casa).returncode, 0)

    def test_da_una_copia_le_parti_private_della_casa_vera_non_si_leggono(self):
        principale, copia = casa_con_copia(self.radice)
        (principale / "runs").mkdir()
        (principale / "runs" / "segno.txt").write_text("SEGNO-K48")
        # la casa vera è riaperta in lettura (un «bin» profondo nel PATH): restano chiuse solo le sue parti private
        (principale / "bin").mkdir()
        percorso = f"{principale / 'bin'}:/usr/bin:/bin"
        self.assertEqual(self.gira(["/bin/cat", str(principale / "README.md")], copia, percorso).stdout,
                         "CODICE-DELLA-CASA\n")
        esito = self.gira(["/bin/cat", str(principale / "runs" / "segno.txt")], copia, percorso)
        self.assertNotEqual(esito.returncode, 0)
        self.assertNotIn("SEGNO-K48", esito.stdout)
        # il codice della copia, che sta in work/ della casa vera, si legge
        self.assertEqual(self.gira(["/bin/cat", str(copia / "README.md")], copia, percorso).stdout, "CODICE-DELLA-CASA\n")


def _ruota_finta(scorta: Path) -> Path:
    """Una libreria finta, già pronta da installare (un file .whl), nella scorta: pip non va in rete."""
    import zipfile
    ruota = scorta / "pacchetto_finto-1.0-py3-none-any.whl"
    info = "pacchetto_finto-1.0.dist-info"
    with zipfile.ZipFile(ruota, "w") as zip_:
        zip_.writestr("pacchetto_finto/__init__.py", "SEGNO = 'installato'\n")
        zip_.writestr(f"{info}/METADATA", "Metadata-Version: 2.1\nName: pacchetto_finto\nVersion: 1.0\n")
        zip_.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nGenerator: prova\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        zip_.writestr(f"{info}/RECORD", "")
    return ruota


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class CertificatiDelProgettoNelRecintoVeroTest(unittest.TestCase):
    """Rimedio della PR 999 (K44), con il recinto vero del Mac: un progetto con il suo .venv nel lavoro installa i
    pacchetti dalla scorta con pip (pip legge il certificato pubblico di certifi); le chiavi vere restano chiuse."""

    @classmethod
    def setUpClass(cls):
        # una casa finta nella cartella personale vera, con un lavoro in runs/<sessione> (come la casa vera)
        cls.radice = Path(tempfile.mkdtemp(prefix=".recinto-prova-", dir=Path.home())).resolve()
        cls.casa = cls.radice / "casa"
        cls.lavoro = cls.casa / "runs" / "s1" / "lavoro"
        cls.lavoro.mkdir(parents=True)
        cls.scorta = cls.casa / "runs" / "s1" / "lavoro.scorta-pacchetti"
        cls.scorta.mkdir()
        _ruota_finta(cls.scorta)
        # il .venv del progetto nel lavoro, con il suo pip (fuori dal recinto, come fa la casa)
        subprocess.run([sys.executable, "-m", "venv", str(cls.lavoro / ".venv")], check=True, capture_output=True,
                       timeout=300)
        cls.python = cls.lavoro / ".venv" / "bin" / "python"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.radice, ignore_errors=True)

    def gira(self, argv):
        provvisoria = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, provvisoria, ignore_errors=True)
        percorso = f"{Path(sys.executable).parent}:/usr/bin:/bin"
        with mock.patch.dict(os.environ, {"ASH_HOME": ""}):
            profilo = recinto._profilo_mac(self.lavoro, provvisoria, casa_utente=self.radice / "utente",
                                           casa=self.casa, scorta=self.scorta, percorso=percorso)
        ambiente = {"PATH": percorso, "HOME": str(provvisoria), "TMPDIR": str(provvisoria),
                    "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_NO_CACHE_DIR": "1", "PYTHONNOUSERSITE": "1"}
        return subprocess.run([recinto.PROGRAMMA_MAC, "-p", profilo, *argv], cwd=self.lavoro, capture_output=True,
                              text=True, timeout=300, env=ambiente)

    def test_pip_installa_dalla_scorta_dentro_il_recinto(self):
        esito = self.gira([str(self.python), "-m", "pip", "install", "--no-index", "--find-links", str(self.scorta),
                           "pacchetto_finto"])
        self.assertEqual(esito.returncode, 0, esito.stdout + esito.stderr)
        self.assertNotIn("PermissionError", esito.stderr)
        prova = self.gira([str(self.python), "-c", "import pacchetto_finto; print(pacchetto_finto.SEGNO)"])
        self.assertEqual(prova.stdout.strip(), "installato", prova.stderr)

    def test_il_certificato_di_certifi_si_legge_e_il_contesto_ssl_nasce(self):
        codice = ("import ssl; from pip._vendor import certifi; "
                  "ssl.create_default_context(cafile=certifi.where()); print('ok', open(certifi.where()).read(10))")
        esito = self.gira([str(self.python), "-c", codice])
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertTrue(esito.stdout.startswith("ok"), esito.stdout)

    def test_le_chiavi_vere_nel_lavoro_restano_chiuse(self):
        librerie = next((self.lavoro / ".venv" / "lib").glob("python*/site-packages"))
        for cartella, nome in ((self.lavoro, "prova.pem"), (librerie, "firma.key"), (librerie, "certificato.p12"),
                               (self.lavoro / "site-packages-finto", "a.pem")):
            cartella.mkdir(exist_ok=True)
            chiave = cartella / nome
            chiave.write_text("SEGNO-K44")
            self.addCleanup(chiave.unlink)
            with self.subTest(str(chiave.relative_to(self.lavoro))):
                esito = self.gira(["/bin/cat", str(chiave)])
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("SEGNO-K44", esito.stdout)


class ComandoDelRecintoTest(unittest.TestCase):
    """K46: `python -m tools.recinto --lavoro <cartella> -- <comando>` fa girare il comando nel recinto."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_il_comando_gira_avvolto_con_l_ambiente_pulito(self):
        visti = []

        @contextlib.contextmanager
        def finto(cmd, lavoro, **opzioni):
            visti.append((cmd, lavoro))
            yield recinto.Chiuso(["avvolto", *cmd], self.tmp, self.tmp / "casa")

        esito = subprocess.CompletedProcess([], 7)
        with mock.patch.object(recinto, "chiuso", finto), mock.patch.dict(os.environ, {"CHIAVE_FINTA": "segreta"}), \
                mock.patch.object(recinto.subprocess, "run", return_value=esito) as lancio:
            self.assertEqual(recinto.main(["--lavoro", str(self.tmp), "--", "python", "-m", "unittest"]), 7)
        self.assertEqual(visti, [(["python", "-m", "unittest"], str(self.tmp))])
        self.assertEqual(lancio.call_args.args[0], ["avvolto", "python", "-m", "unittest"])
        ambiente = lancio.call_args.kwargs["env"]
        self.assertNotIn("CHIAVE_FINTA", ambiente)
        self.assertEqual(ambiente["HOME"], str(self.tmp / "casa"))
        self.assertEqual(lancio.call_args.kwargs["cwd"], self.tmp)

    def test_senza_recinto_non_eseguito(self):
        errori = io.StringIO()
        with mock.patch.object(recinto, "_ha_sandbox_exec", return_value=False), \
                mock.patch.object(recinto.sistema, "nome", return_value="mac"), contextlib.redirect_stderr(errori), \
                mock.patch.object(recinto.subprocess, "run") as lancio:
            self.assertEqual(recinto.main(["--lavoro", str(self.tmp), "--", "true"]), 1)
        lancio.assert_not_called()
        self.assertIn("non eseguito: recinto mancante", errori.getvalue())

    def test_senza_comando_o_senza_lavoro_spiega_l_uso(self):
        for argv in (["--lavoro", str(self.tmp)], ["--lavoro", str(self.tmp), "--"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()) as errori:
                self.assertEqual(recinto.main(argv), 2)
            self.assertIn("Uso:", errori.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            recinto.main(["--", "true"])

    def test_come_programma(self):
        with mock.patch.object(sys, "argv", ["recinto"]), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.recinto", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)

if __name__ == "__main__":
    unittest.main()
