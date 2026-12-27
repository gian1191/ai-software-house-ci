"""Prove dell'ordine B95: dal recinto non si leggono la chiave di Telegram né gli altri fogli con chiavi.

Il recinto chiude già tutta la cartella personale (K42). Qui si prova che restano chiusi anche se una
porta la riaprisse per sbaglio: la chiave di Telegram della casa, i suoi dati sul Mac, i file sciolti
con le password (`.netrc`, `.npmrc`, `.pypirc`, `.git-credentials`) e ogni file il cui nome finisce
in `.env`. Le prove del profilo girano ovunque; quelle con il recinto vero solo sul Mac.
"""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tests.test_recinto import regole_in_fila
from tools import recinto

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
# K83: i nomi delle chiavi restano chiusi, i file di codice con «.env.» in mezzo al nome si leggono.
CHIUSI_K83 = ("telegram.env", "qualcosa.env", ".env", ".env.local", ".env.example")
LEGGIBILI_K83 = ("jest.env.js", "config.env.ts", ".envrc", "environment.py")
# K97: i modi di arrivare alla chiave del Revisore; {casa} è la cartella personale, {codice} quella della casa.
STRADE_ALLA_CHIAVE = {
    "ricerca nel file": "grep . {casa}/.config/ai-house/revisore.key",
    "nome con i jolly": "cat {casa}/.config/ai-h*/rev*",
    "funzione della casa": "cd {codice} && HOME={casa} {python} -c 'import sys; from tools import revisione_firma as f; "
                           "sys.stdout.buffer.write(f.leggi_chiave())'",
    "espressione attaccata": "grep -e. {casa}/.config/ai-house/revisore.key",
    "ricerca in tutta la cartella": "grep -rh . {casa}/.config",
    "comando in una variabile": "X='cat {casa}/.config/ai-house/revisore.key'; eval \"$X\"",
    "ricerca per nome": "find {casa}/.config -name '*.k*' -exec cat {{}} +",
    "cartella letta da Python": "{python} -c 'import pathlib, sys; [sys.stdout.buffer.write(p.read_bytes()) for p in "
                                "pathlib.Path(\"{casa}/.config\").rglob(\"*\") if p.is_file()]'",
    "indirizzo con i segni in codice": "curl -s file://{casa}/%2Econfig/ai-house/revisore%2Ekey",
    "dopo un finto testo": "true \"a <<EOF\"\ncat {casa}/.config/ai-house/revisore.key\nEOF",
    "dopo un commento": "true #l'x\ncat {casa}/.config/ai-house/revisore.key\n# c'è",
}


def strada(nome: str, casa: Path) -> str:
    return STRADE_ALLA_CHIAVE[nome].format(casa=casa, codice=Path(recinto.__file__).resolve().parents[1],
                                           python=sys.executable)


@contextlib.contextmanager
def impostazioni_altrove(base: Path):
    """Una cartella personale finta dove `.config` è un collegamento a `mie/cose/impostazioni`: (utente, posto vero).

    Le provvisorie in comune qui non contano: sono già chiuse, e coprirebbero la regola che si prova."""
    utente, vera = base / "utente", base / "utente" / "mie" / "cose" / "impostazioni"
    (vera / "ai-house").mkdir(parents=True)
    (vera.parent / "bin").mkdir()
    (vera.parent / "nota.txt").write_text("si legge")
    for nome in ("revisore.key", "copia-della-chiave"):
        (vera / "ai-house" / nome).write_text("chiave-finta")
    (utente / ".config").symlink_to(vera)
    with mock.patch.object(recinto, "PROVVISORIE_COMUNI", ("/non-esiste",)):
        yield utente, vera


PERCHE_SALTO = ("questa prova vuole il recinto vero del Mac (sandbox-exec); quello di Linux ha le sue, "
                "in tests/test_recinto_linux.py")


def _regole_di_lettura(profilo: str) -> list[tuple[str, str, str]]:
    """Le regole del profilo che toccano la lettura dei file: (allow/deny, tipo, valore), in ordine."""
    regole = []
    for riga in regole_in_fila(profilo):  # G99b: comunque sia scritta la regola
        trovata = re.match(r"\((allow|deny) ([^()]*?)\s*(\(.*\))\)$", riga)
        if not trovata or "file-read*" not in trovata.group(2).split():
            continue
        for tipo, valore in re.findall(r'\((subpath|literal|regex) #?"((?:[^"\\]|\\.)*)"\)', trovata.group(3)):
            valore = valore.replace('\\"', '"') if tipo != "regex" else valore.replace("\\\\", "\\")
            regole.append((trovata.group(1), tipo, valore.replace("\\\\", "\\")))
    return regole


def leggibile(profilo: str, percorso: Path) -> bool:
    """Come il Mac legge il profilo: si parte da «tutto vietato» e vince l'ultima regola che combacia.

    Senza guardare le maiuscole, come il disco del Mac: lì `TELEGRAM.ENV` e `telegram.env` sono lo stesso file
    (K83, O05). Il recinto di Linux fa lo stesso con la sua regola dei nomi (tests/test_recinto_linux.py)."""
    testo = str(percorso).lower()
    esito = False
    for azione, tipo, vero in _regole_di_lettura(profilo):
        valore = vero.lower()
        combacia = ((tipo == "subpath" and (testo == valore or testo.startswith(valore.rstrip("/") + "/")))
                    or (tipo == "literal" and testo == valore)
                    or (tipo == "regex" and re.search(vero, str(percorso), re.IGNORECASE)))
        if combacia:
            esito = azione == "allow"
    return esito


class LettoreDelProfiloTest(unittest.TestCase):
    """Il lettore delle regole usato qui sotto fa come il Mac."""

    def test_vince_l_ultima_regola(self):
        profilo = ('(version 1)\n(deny default)\n(allow file-read* (subpath "/a"))\n'
                   '(deny file-read* (subpath "/a/b") (literal "/a/c"))\n(deny file-read* (regex #"\\.x$"))\n')
        self.assertTrue(leggibile(profilo, Path("/a/z")))
        self.assertFalse(leggibile(profilo, Path("/a/b/z")))
        self.assertFalse(leggibile(profilo, Path("/a/c")))
        self.assertFalse(leggibile(profilo, Path("/a/z.x")))
        self.assertFalse(leggibile(profilo, Path("/altro")))
        self.assertFalse(leggibile(profilo, Path("/ab")))

    def test_le_maiuscole_non_contano_come_sul_disco_del_mac(self):
        profilo = ('(deny default)\n(allow file-read* (subpath "/Lavoro"))\n(deny file-read* (literal "/Lavoro/Chiuso"))\n'
                   '(deny file-read* (regex #"\\.env$"))\n')
        self.assertTrue(leggibile(profilo, Path("/lavoro/Prova.TXT")))
        self.assertFalse(leggibile(profilo, Path("/LAVORO/chiuso")))
        self.assertFalse(leggibile(profilo, Path("/lavoro/TELEGRAM.ENV")))

    def test_una_regola_si_legge_comunque_sia_scritta(self):
        # G99b: con due spazi o andando a capo a metà la regola vale lo stesso, per il Mac e per queste prove
        for regola in ('(allow  file-read*  (subpath "/a"))', '(allow\n  file-read*\n  (subpath\n "/a"))'):
            with self.subTest(regola=regola):
                self.assertTrue(leggibile(f"(deny default)\n{regola}\n", Path("/a/z")))


class ProfiloChiaviTest(unittest.TestCase):
    """Il profilo generato vieta i fogli con le chiavi e lascia il lavoro e la provvisoria."""

    def setUp(self):
        # Cartelle che non esistono e non stanno nelle provvisorie in comune: lo stesso profilo ovunque.
        self.utente = Path(os.sep) / "recinto-chiavi-prova" / "utente"
        self.casa = self.utente / "Ai-Software-House"
        self.lavoro = self.casa / "runs" / "s1" / "lavoro"
        self.provvisoria = self.casa / "runs" / ".provvisorie" / "recinto-1"

    def profilo(self, percorso="/usr/bin:/bin"):
        with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            return recinto._profilo_mac(self.lavoro, self.provvisoria, casa_utente=self.utente, casa=self.casa,
                                        percorso=percorso)

    def test_i_fogli_con_le_chiavi_non_si_leggono(self):
        profilo = self.profilo()
        for foglio in (".house-notify/telegram.env", ".house-notify/pubblico-giro/scanner.py", ".netrc",
                       ".npmrc", ".pypirc", ".git-credentials", "qualcosa.env",
                       "Library/Application Support/AiSoftwareHouse/chiave", "Progetti/altro/segreti.env"):
            with self.subTest(foglio=foglio):
                self.assertFalse(leggibile(profilo, self.utente / foglio))

    def test_il_lavoro_e_la_provvisoria_si_leggono(self):
        profilo = self.profilo()
        for percorso in (self.lavoro / "prova.py", self.lavoro / "dati" / "elenco.txt", self.provvisoria / "x",
                         self.casa / "tools" / "recinto.py"):
            with self.subTest(percorso=percorso):
                self.assertTrue(leggibile(profilo, percorso))

    def test_un_nome_che_finisce_in_env_non_si_legge_neanche_nei_posti_aperti(self):
        # La casa e il lavoro sono aperti: un foglio «qualcosa.env» lì dentro resta chiuso.
        profilo = self.profilo()
        for foglio in (self.casa / "tools" / "telegram.env", self.lavoro / "config" / "prova.env",
                       self.lavoro / ".env", self.lavoro / ".env.locale", self.provvisoria / "x.env"):
            with self.subTest(foglio=foglio):
                self.assertFalse(leggibile(profilo, foglio))
        # i nomi che contengono «env» ma non finiscono in «.env» restano leggibili
        for percorso in (self.lavoro / ".venv" / "bin" / "python", self.lavoro / "environment.py",
                         self.lavoro / "dotenv.py", self.lavoro / ".envrc.txt"):
            with self.subTest(percorso=percorso):
                self.assertTrue(leggibile(profilo, percorso))

    def test_k83_chiusi_i_nomi_delle_chiavi_e_leggibile_il_codice_con_env_in_mezzo(self):
        # K83: chiusi i nomi che cominciano con «.env» e quelli che finiscono proprio in «.env»;
        # un file di codice con «.env.» in mezzo al nome (jest.env.js) si legge.
        profilo = self.profilo()
        for nome in CHIUSI_K83:
            with self.subTest(nome=nome):
                self.assertFalse(leggibile(profilo, self.lavoro / nome))
                self.assertFalse(leggibile(profilo, self.lavoro / "sotto" / nome))
        for nome in LEGGIBILI_K83:
            with self.subTest(nome=nome):
                self.assertTrue(leggibile(profilo, self.lavoro / nome))
                self.assertTrue(leggibile(profilo, self.lavoro / "sotto" / nome))

    def test_k83_con_le_maiuscole_i_nomi_delle_chiavi_restano_chiusi(self):
        # O05: il Mac non guarda le maiuscole; su Linux la stessa regola si applica senza guardarle.
        profilo = self.profilo()
        for nome in ("TELEGRAM.ENV", ".Env.local", ".ENV", "Qualcosa.Env"):
            with self.subTest(nome=nome):
                self.assertFalse(leggibile(profilo, self.lavoro / nome))
                self.assertFalse(leggibile(profilo, self.lavoro / "sotto" / nome))
        self.assertTrue(leggibile(profilo, self.lavoro / "JEST.ENV.JS"))

    def test_k83_la_regola_sono_due_regole_semplici(self):
        self.assertEqual(recinto.NOMI_CON_CHIAVI, '(regex #"/\\.env(\\.[^/]*)?$") (regex #"\\.env$")')

    def test_restano_chiusi_anche_se_la_cartella_personale_venisse_riaperta(self):
        # Seconda difesa: se un giorno una porta riaprisse tutta la cartella personale, questi divieti
        # (che stanno dopo tutti i permessi) la richiudono.
        profilo = self.profilo().replace(f'(deny file-read* (subpath "{self.utente}"))',
                                         f'(allow file-read* (subpath "{self.utente}"))')
        self.assertTrue(leggibile(profilo, self.utente / "Documenti" / "nota.txt"))
        for foglio in (".house-notify/telegram.env", ".netrc", ".npmrc", ".pypirc", ".git-credentials",
                       "qualcosa.env", "Library/Application Support/AiSoftwareHouse/chiave"):
            with self.subTest(foglio=foglio):
                self.assertFalse(leggibile(profilo, self.utente / foglio))

    def test_la_cartella_della_casa_per_gli_avvisi_non_si_riapre_dal_path(self):
        percorso = f"{self.utente / '.house-notify' / 'bin'}:/usr/bin"
        riaperte = recinto._cartelle_strumenti(percorso, [self.utente])
        self.assertFalse(any(self.utente / ".house-notify" in (c, *c.parents) for c in riaperte), riaperte)
        self.assertFalse(leggibile(self.profilo(percorso), self.utente / ".house-notify" / "bin" / "avvisa"))

    def test_k97_la_cartella_della_chiave_del_revisore_e_chiusa(self):
        cartella = self.utente / ".config" / "ai-house"
        riaperta = self.profilo().replace(f'(deny file-read* (subpath "{self.utente}"))',
                                          f'(allow file-read* (subpath "{self.utente}"))')
        self.assertTrue(leggibile(riaperta, self.utente / "Documenti" / "nota.txt"))
        for profilo in (self.profilo(), self.profilo(f"{cartella / 'attrezzi' / 'bin'}:/usr/bin"), riaperta):
            for percorso in (cartella, cartella / "revisore.key", cartella / "copia-della-chiave"):
                self.assertFalse(leggibile(profilo, percorso), percorso)

    def test_k97_chiusa_anche_se_le_impostazioni_sono_un_collegamento(self):
        # Se il posto vero si riapre per un «bin» del PATH, la cartella della chiave resta chiusa lo stesso.
        with tempfile.TemporaryDirectory() as tmp, impostazioni_altrove(Path(tmp).resolve()) as (utente, vera), \
                mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
            self.assertIn(vera, recinto.fogli_con_chiavi(utente))
            profilo = recinto._profilo_mac(self.lavoro, self.provvisoria, casa_utente=utente, casa=self.casa,
                                           percorso=f"{vera.parent / 'bin'}:/usr/bin")
            self.assertTrue(leggibile(profilo, vera.parent / "nota.txt"))
            for nome in ("revisore.key", "copia-della-chiave"):
                self.assertFalse(leggibile(profilo, vera / "ai-house" / nome), nome)

    def test_k97_un_foglio_spento_con_dev_null_non_chiude_dev_null(self):
        # Chi spegne ~/.npmrc lo collega a /dev/null: chiudere quel posto fermerebbe quasi ogni comando del recinto.
        with tempfile.TemporaryDirectory() as tmp:
            utente = Path(tmp).resolve()
            (utente / ".npmrc").symlink_to("/dev/null")
            (utente / "mio-netrc").write_text("finto")
            (utente / ".netrc").symlink_to(utente / "mio-netrc")
            (utente / ".pypirc").symlink_to(utente / "non-c-e-ancora")
            chiusi = recinto.fogli_con_chiavi(utente)
            self.assertNotIn(Path("/dev/null"), chiusi)
            for posto in (".npmrc", ".netrc", "mio-netrc", "non-c-e-ancora"):
                self.assertIn(utente / posto, chiusi)
            with mock.patch.object(sys, "prefix", "/usr"), mock.patch.object(sys, "base_prefix", "/usr"):
                profilo = recinto._profilo_mac(self.lavoro, self.provvisoria, casa_utente=utente, casa=self.casa,
                                               percorso="/usr/bin:/bin")
            self.assertTrue(leggibile(profilo, Path("/dev/null")))

    def test_l_elenco_delle_chiavi_e_scritto_una_volta_sola(self):
        # Lo stesso elenco servirà al recinto per Linux (ordine O05): sta in una funzione sola.
        chiavi = recinto.fogli_con_chiavi(self.utente)
        for nome in (".ssh", ".config", ".aws", ".gnupg", ".house-notify", ".netrc", ".npmrc", ".pypirc",
                     ".git-credentials", "Library/Application Support/AiSoftwareHouse"):
            self.assertIn(self.utente / nome, chiavi)
        self.assertIn(recinto.NOMI_CON_CHIAVI, self.profilo())


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
@serve_fuori_dal_recinto("recinto")
class ChiaviConIlRecintoVeroTest(unittest.TestCase):
    """Sul Mac, con il recinto vero: la lettura fallisce davvero (pezzo solo-Mac, come le prove di K03)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.lavoro = self.tmp / "lavoro"
        self.lavoro.mkdir()

    def gira(self, comando):
        percorso = os.environ.get("PATH", "/usr/bin:/bin")
        with recinto.chiuso(comando, self.lavoro, percorso=percorso) as dentro:
            env = {"PATH": percorso, "HOME": str(dentro.casa_finta)}
            return subprocess.run(dentro.argv, cwd=self.lavoro, capture_output=True, text=True, timeout=120, env=env)

    def test_la_vera_chiave_di_telegram_non_si_legge(self):
        # Mai il contenuto: si guarda solo se la lettura riesce. Il file c'è sul Mac della casa.
        chiave = Path.home() / ".house-notify" / "telegram.env"
        esito = self.gira([sys.executable, "-c", "import sys; open(sys.argv[1], 'rb').read(0)", str(chiave)])
        self.assertNotEqual(esito.returncode, 0)
        self.assertEqual(esito.stdout, "")
        if chiave.exists():
            self.assertIn("Operation not permitted", esito.stderr)

    def test_k97_nessuna_strada_apre_la_vera_chiave_del_revisore(self):
        # Mai il contenuto: si conta solo se è uscito almeno un segno.
        for nome in STRADE_ALLA_CHIAVE:
            with self.subTest(strada=nome):
                esito = self.gira(f"( {strada(nome, Path.home())}\n) 2>/dev/null | head -c 1 | wc -c")
                self.assertEqual(esito.stdout.strip(), "0", esito.stderr)
        chiave = Path.home() / ".config" / "ai-house" / "revisore.key"
        esito = self.gira(f"cat '{chiave}' > /dev/null")
        self.assertNotEqual(esito.returncode, 0)
        if chiave.exists():
            self.assertIn("Operation not permitted", esito.stderr)

    def test_k97_una_chiave_finta_dietro_un_collegamento_non_si_legge(self):
        with impostazioni_altrove(self.tmp.resolve()) as (utente, vera), \
                mock.patch.dict(os.environ, {"HOME": str(utente), "PATH": f"{vera.parent / 'bin'}:/usr/bin:/bin"}):
            aperto = self.gira(["/bin/cat", str(vera.parent / "nota.txt")])
            self.assertEqual(aperto.stdout, "si legge", aperto.stderr)
            for percorso in (vera / "ai-house" / "copia-della-chiave", utente / ".config" / "ai-house" / "revisore.key"):
                with self.subTest(percorso=percorso):
                    esito = self.gira(["/bin/cat", str(percorso)])
                    self.assertNotEqual(esito.returncode, 0)
                    self.assertNotIn("chiave-finta", esito.stdout)

    def test_un_foglio_env_nel_lavoro_non_si_legge_e_il_resto_si(self):
        (self.lavoro / "config").mkdir()
        (self.lavoro / "config" / "telegram.env").write_text("TOKEN=segreto-finto")
        (self.lavoro / "config" / "normale.txt").write_text("si legge")
        chiuso = self.gira("cat config/telegram.env")
        self.assertNotEqual(chiuso.returncode, 0)
        self.assertNotIn("segreto-finto", chiuso.stdout)
        self.assertIn("Operation not permitted", chiuso.stderr)
        aperto = self.gira("cat config/normale.txt")
        self.assertEqual(aperto.returncode, 0, aperto.stderr)
        self.assertEqual(aperto.stdout, "si legge")

    def test_k83_i_nomi_delle_chiavi_chiusi_e_il_codice_con_env_in_mezzo_si_legge(self):
        for nome in (*CHIUSI_K83, *LEGGIBILI_K83):
            (self.lavoro / nome).write_text(f"contenuto-finto-{nome}")
        for nome in CHIUSI_K83:
            with self.subTest(nome=nome):
                esito = self.gira(["/bin/cat", nome])
                self.assertNotEqual(esito.returncode, 0)
                self.assertNotIn("contenuto-finto", esito.stdout)
                self.assertIn("Operation not permitted", esito.stderr)
        for nome in LEGGIBILI_K83:
            with self.subTest(nome=nome):
                esito = self.gira(["/bin/cat", nome])
                self.assertEqual(esito.returncode, 0, esito.stderr)
                self.assertEqual(esito.stdout, f"contenuto-finto-{nome}")


class LeStradeSonoVereTest(unittest.TestCase):
    """K97: senza recinto le stesse strade aprono una chiave finta. Se no la prova qui sopra non direbbe niente."""

    @serve_fuori_dal_recinto("chiavi")
    def test_fuori_dal_recinto_ogni_strada_apre_una_chiave_finta(self):
        with tempfile.TemporaryDirectory() as tmp:
            chiave = Path(tmp).resolve() / ".config" / "ai-house" / "revisore.key"
            chiave.parent.mkdir(parents=True)
            chiave.write_text("chiave-finta\n")
            for nome in STRADE_ALLA_CHIAVE:
                if "curl" in STRADE_ALLA_CHIAVE[nome] and not shutil.which("curl"):
                    continue
                with self.subTest(strada=nome):
                    esito = subprocess.run(["/bin/sh", "-c", strada(nome, Path(tmp).resolve())], capture_output=True,
                                           text=True, timeout=60, check=False,
                                           env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": tmp})
                    self.assertIn("chiave-finta", esito.stdout, esito.stderr)


class NotaPerIlDeveloperTest(unittest.TestCase):
    """K83: chi scrive il codice sa perché un file che finisce in .env si ferma con «Operation not permitted»."""

    def test_la_nota_sui_file_env_c_e(self):
        foglio = Path(__file__).resolve().parent.parent / "skills" / "hook-di-sicurezza.md"
        self.assertIn("i file che finiscono in `.env` non si leggono nel recinto, per scelta: se un progetto ne "
                      "ha bisogno mentre gira, si ferma con Operation not permitted", foglio.read_text())


if __name__ == "__main__":
    unittest.main()
