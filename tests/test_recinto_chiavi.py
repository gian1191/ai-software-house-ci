"""Prove dell'ordine B95: dal recinto non si leggono la chiave di Telegram né gli altri fogli con chiavi.

Il recinto chiude già tutta la cartella personale (K42). Qui si prova che restano chiusi anche se una
porta la riaprisse per sbaglio: la chiave di Telegram della casa, i suoi dati sul Mac, i file sciolti
con le password (`.netrc`, `.npmrc`, `.pypirc`, `.git-credentials`) e ogni file il cui nome finisce
in `.env`. Le prove del profilo girano ovunque; quelle con il recinto vero solo sul Mac.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_recinto import regole_in_fila
from tools import recinto

SUL_MAC = sys.platform == "darwin" and Path(recinto.PROGRAMMA_MAC).exists()
# K83: i nomi delle chiavi restano chiusi, i file di codice con «.env.» in mezzo al nome si leggono.
CHIUSI_K83 = ("telegram.env", "qualcosa.env", ".env", ".env.local", ".env.example")
LEGGIBILI_K83 = ("jest.env.js", "config.env.ts", ".envrc", "environment.py")
PERCHE_SALTO = ("il recinto vero c'è solo sul Mac (sandbox-exec); su Linux arriva con l'ordine O05, "
                "e fino ad allora la casa lì si rifiuta di far girare il codice dei modelli")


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
    """Come il Mac legge il profilo: si parte da «tutto vietato» e vince l'ultima regola che combacia."""
    testo = str(percorso)
    esito = False
    for azione, tipo, valore in _regole_di_lettura(profilo):
        combacia = ((tipo == "subpath" and (testo == valore or testo.startswith(valore.rstrip("/") + "/")))
                    or (tipo == "literal" and testo == valore)
                    or (tipo == "regex" and re.search(valore, testo)))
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

    def test_l_elenco_delle_chiavi_e_scritto_una_volta_sola(self):
        # Lo stesso elenco servirà al recinto per Linux (ordine O05): sta in una funzione sola.
        chiavi = recinto.fogli_con_chiavi(self.utente)
        for nome in (".ssh", ".config", ".aws", ".gnupg", ".house-notify", ".netrc", ".npmrc", ".pypirc",
                     ".git-credentials", "Library/Application Support/AiSoftwareHouse"):
            self.assertIn(self.utente / nome, chiavi)
        self.assertIn(recinto.NOMI_CON_CHIAVI, self.profilo())


@unittest.skipUnless(SUL_MAC, PERCHE_SALTO)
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


class NotaPerIlDeveloperTest(unittest.TestCase):
    """K83: chi scrive il codice sa perché un file che finisce in .env si ferma con «Operation not permitted»."""

    def test_la_nota_sui_file_env_c_e(self):
        foglio = Path(__file__).resolve().parent.parent / "skills" / "hook-di-sicurezza.md"
        self.assertIn("i file che finiscono in `.env` non si leggono nel recinto, per scelta: se un progetto ne "
                      "ha bisogno mentre gira, si ferma con Operation not permitted", foglio.read_text())


if __name__ == "__main__":
    unittest.main()
