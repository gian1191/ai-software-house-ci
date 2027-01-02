"""G53: un guardiano protetto non si spegne cambiando un file che non è protetto.

Python esegue un file appena lo carica. Se un programma protetto ne carica (o ne lancia) uno che chiunque può cambiare,
basta una riga in quel file per spegnere il programma protetto. Qui si leggono tutti i file protetti del progetto, si
elencano i file del progetto che caricano o lanciano, e ognuno deve essere protetto anche lui (DEFAULT_PROTECTED in
tools/workspace.py) oppure stare in una delle due liste di eccezioni scritte qui sotto, con il motivo.
"""
# prova-di-regola
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import workspace

RADICE = Path(__file__).resolve().parents[1]

# Programmi protetti che non giudicano niente: quello che caricano resta libero, tutto insieme.
MOTORI = {
    "orchestrator.py": "è la casa che lavora, non un guardiano: se si ferma, il lavoro non va avanti",
    "tools/hooks/pulizia_automatica.py": "fa le pulizie a fine turno, non ferma nessun comando",
}

# Le altre eccezioni, una per una: (programma protetto, file che carica o lancia) -> perché può restare libero.
_AVVISO = "è solo un avviso o un riordino, lanciato a parte: se fallisce o tace, i controlli del land girano lo stesso"
_MISURA = "è una misura che si legge e basta: non ferma e non lascia passare niente"
_NUMERO = "si legge come testo per confrontare un numero, non si esegue"
ECCEZIONI: dict[tuple[str, str], str] = {
    # O53: la parte protetta è quella che decide se un main si può usare. Questi arrivano solo da un main che l'ha passata.
    ("tools/allinea_copia.py", "tools/cerca_chiavi.py"): "cerca chiavi nei file della copia: non decide quale main si usa",
    ("tools/allinea_copia.py", "tools/programmi_voluti.py"): "dice quali programmi sono vecchi: non decide quale main si usa",
    ("tools/allinea_copia.py", "tools/servizi_elenco.py"): "elenco dei servizi da trovare spenti: non decide quale main si usa",
    ("tools/cartella_neutra.py", "tools/fila_appesi.py"): "dice se un ordine è ancora al lavoro: può solo far aspettare l'aggiornamento",
    (".claude/settings.json", "tools/pulizia_automatica.py"): "è il permesso di lanciare le pulizie, non un guardiano",
    (".github/workflows/ci.yml", "tools/copertura_classifica.py"): _MISURA,
    (".github/workflows/mutazioni.yml", "tools/mutazioni_pubbliche.py"): _MISURA,
    (".github/workflows/mutazioni.yml", "tools/mutazioni_tutte.py"): _MISURA,
    ("tools/controlli_pubblici.py", "tools/copertura_pubblico_auto.py"):
        "si carica quando la risposta è già scritta: mette in fila un ordine, non cambia il verdetto",
    ("tools/doc_costanti.py", "tools/claude_al_lavoro.py"): _NUMERO,
    ("tools/doc_costanti.py", "tools/spezza_dopo_bocciature.py"): _NUMERO,
    ("tools/doc_costanti.py", "tools/squad.py"): _NUMERO,
    ("tools/load_guard.py", "tools/rimetti_non_pronti.py"):
        "DA RIVEDERE: serve solo per l'avviso «in coda da ore», ma si porta dietro tutta la fila della casa; "
        "si chiude mandando l'avviso senza passare da lì",
    ("tools/revisore.py", "model_gateway.py"):
        "DA RIVEDERE: è la strada verso Claude di tutta la casa e carica mezzo progetto; il land guarda comunque la firma",
    ("tools/manca_iphone.py", "tools/static_unico.py"):
        "nomi di pagine da confrontare con ciò che è cambiato (O49): non si caricano e non si eseguono",
    ("tools/manca_iphone.py", "tools/visual_office.py"):
        "nomi di pagine da confrontare con ciò che è cambiato (O49): non si caricano e non si eseguono",
    ("tools/session_sync.sh", "tools/registro_temi.py"): _AVVISO,
    ("tools/session_sync.sh", "tools/sovrapposizioni.py"): _AVVISO,
    ("tools/sonar_copertura.py", "scripts/check_ios_simulator.py"): "è un nome nell'elenco dei file misurati, non si esegue",
    ("tools/unioni_automatiche.sh", "tools/archivio_ordini_giro.py"): _AVVISO,
    ("tools/unioni_automatiche.sh", "tools/ordini_fermi.py"): _AVVISO,
    ("tools/unioni_automatiche.sh", "tools/rifacimento_doppio.py"): _AVVISO,
    ("tools/unioni_automatiche.sh", "tools/sblocca_attese.py"): _AVVISO,
    ("tools/unioni_automatiche.sh", "tools/smistatore_sessioni.py"): _AVVISO,
    ("tools/workspace.py", "tools/to_markdown.py"): "trasforma un PDF in testo da leggere: non decide niente",
}

COMANDO = re.compile(r"-m\s+tools\.(\w+)|(?<![\w.-])((?:tools|scripts)/[\w./-]+\.(?:py|sh))")
SOLO_UN_PROGRAMMA = re.compile(r"(?:.*/)?((?:tools|scripts)/[\w/-]+\.(?:py|sh))|tools\.(\w+)|([\w-]+\.(?:py|sh))", re.S)


def protetto(percorso):
    return workspace.check_path(percorso, workspace.DEFAULT_PROTECTED) is not None


def file_protetti(radice):
    """I programmi protetti del progetto: Python, script di shell, ganci di git, controlli di GitHub, elenco dei guardiani."""
    trovati = {*radice.glob("*.py"), *radice.glob("tools/**/*"), *radice.glob("skills/**/*.py"), *radice.glob("skills/**/*.sh"),
               *radice.glob(".github/**/*.yml"), *radice.glob(".claude/settings.json")}
    nomi = (p.relative_to(radice).as_posix() for p in trovati if p.is_file() and "__pycache__" not in p.parts)
    return sorted(n for n in nomi if protetto(n))


def moduli_importati(albero, percorso):
    """I nomi importati ovunque nel file, anche dentro le funzioni: «from tools import x» dà «tools» e «tools.x»."""
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            yield from (a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom):
            sopra = percorso.split("/")[:-nodo.level] if nodo.level else []
            base = ".".join([*sopra, *([nodo.module] if nodo.module else [])])
            yield base
            yield from (f"{base}.{a.name}" for a in nodo.names)


def file_del_modulo(radice, modulo, percorso):
    """Il file del progetto che Python carica per quel nome (anche accanto a chi importa); None se non è del progetto."""
    for cartella in ("", str(Path(percorso).parent.as_posix()) + "/"):
        for finale in (".py", "/__init__.py"):
            nome = cartella.removeprefix("./") + modulo.replace(".", "/") + finale
            if (radice / nome).is_file():
                return nome
    return None


def programmi_nominati(albero):
    """I testi che sono per intero un programma del progetto: ("python", "-m", "tools.x"), "tools/x.sh", "x.py"."""
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
            if trovato := SOLO_UN_PROGRAMMA.fullmatch(nodo.value):
                percorso, modulo, da_solo = trovato.groups()
                yield percorso or f"tools/{modulo}.py" if percorso or modulo else f"tools/{da_solo}"


def usati(radice, percorso):
    """I file del progetto che `percorso` carica o lancia."""
    testo = (radice / percorso).read_text(encoding="utf-8", errors="replace")
    if percorso.endswith(".py"):
        albero = ast.parse(testo)
        trovati = {file_del_modulo(radice, m, percorso) for m in moduli_importati(albero, percorso)}
        trovati |= set(programmi_nominati(albero))
    else:
        righe = "\n".join(r for r in testo.splitlines() if not r.lstrip().startswith("#"))
        trovati = {f"tools/{m}.py" if m else p for m, p in COMANDO.findall(righe)}
    return {t for t in trovati if t and t != percorso and (radice / t).is_file()}


def nomi_cercati(radice, programma):
    """I posti, senza finale, dove Python cerca per primi i moduli di `programma` (le eccezioni scritte non contano)."""
    for modulo in moduli_importati(ast.parse((radice / programma).read_text(encoding="utf-8")), programma):
        vero = file_del_modulo(radice, modulo, programma)
        if modulo.startswith("tools."):
            if vero and protetto(vero):
                yield modulo.replace(".", "/")
        elif modulo != "tools" and (programma, vero) not in ECCEZIONI:  # la cartella tools/ vince da sola
            yield modulo.split(".")[0]


def scoperti(radice):
    """(programma protetto, file libero che carica o lancia), senza i motori."""
    return {(p, t) for p in file_protetti(radice) if p not in MOTORI for t in usati(radice, p) if not protetto(t)}


class ElencoDegliImport(unittest.TestCase):
    """La guardia: guarda il progetto vero."""

    def test_ogni_file_usato_da_un_programma_protetto_e_protetto_o_ha_un_eccezione_scritta(self):
        nuovi = sorted(scoperti(RADICE) - set(ECCEZIONI))
        self.assertEqual(nuovi, [], "un programma protetto usa un file che chiunque può cambiare: aggiungi il file a "
                                    "PROGRAMMI_DEI_GUARDIANI in tools/workspace.py, oppure scrivi qui l'eccezione con il motivo")

    def test_nessuna_eccezione_vecchia_o_senza_motivo(self):
        if not (RADICE / ".claude" / "settings.json").is_file():
            self.skipTest("copia senza .claude: le eccezioni di quel foglio non si possono controllare")
        self.assertEqual(sorted(set(ECCEZIONI) - scoperti(RADICE)), [], "eccezioni che non servono più: toglile")
        self.assertEqual([k for k, motivo in {**ECCEZIONI, **MOTORI}.items() if len(motivo) < 20], [])
        self.assertEqual([m for m in MOTORI if not (RADICE / m).is_file()], [])

    def test_ogni_programma_dell_elenco_esiste(self):
        self.assertEqual([p for p in workspace.PROGRAMMI_DEI_GUARDIANI if not (RADICE / p).is_file()], [])

    def test_nessun_file_puo_mettersi_davanti_a_quello_vero(self):
        # Python cerca prima in cima al progetto, e preferisce «x/__init__.py» e «x.so» a «x.py».
        cercati = {nome for p in file_protetti(RADICE) if p.endswith(".py") and p not in MOTORI for nome in nomi_cercati(RADICE, p)}
        self.assertLessEqual({"comune", "json", "tools/comandi_distruttivi_regola"}, cercati)
        finali = (".py", ".pyc", ".so", ".cpython-314-darwin.so", "/__init__.py")
        self.assertEqual([c + f for c in sorted(cercati) for f in finali if not protetto(c + f)], [])


class LetturaDegliImport(unittest.TestCase):
    """La guardia vede ogni modo di caricare o lanciare un file: qui su un progetto finto."""

    def progetto(self, nome, testo):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        radice = Path(cartella.name)
        for file in ("tools/hooks/vicino.py", "tools/libero.py", "tools/libero.sh", "tools/pacco/__init__.py"):
            (radice / file).parent.mkdir(parents=True, exist_ok=True)
            (radice / file).write_text("", encoding="utf-8")
        (radice / nome).parent.mkdir(parents=True, exist_ok=True)
        (radice / nome).write_text(testo, encoding="utf-8")
        return radice

    def test_python(self):
        casi = {
            "from tools import libero": "tools/libero.py",
            "from tools.libero import f": "tools/libero.py",
            "import tools.libero as x": "tools/libero.py",
            "def f():\n    from tools import json, libero": "tools/libero.py",
            "from .. import libero": "tools/libero.py",
            "from ..libero import f": "tools/libero.py",
            "from tools import pacco": "tools/pacco/__init__.py",
            "import importlib\nimportlib.import_module('tools.libero')": "tools/libero.py",
            "run([python, '-m', 'tools.libero'])": "tools/libero.py",
            "run(['tools/libero.sh'])": "tools/libero.sh",
            "run([f'{radice}/tools/libero.py'])": "tools/libero.py",
            "carica(os.path.join(radice, 'tools', 'libero.py'))": "tools/libero.py",
        }
        for testo, atteso in casi.items():
            with self.subTest(testo=testo):
                radice = self.progetto("tools/hooks/guardiano.py", testo + "\n")
                self.assertEqual(scoperti(radice), {("tools/hooks/guardiano.py", atteso)})

    def test_un_vicino_protetto_e_un_nome_in_una_frase_non_contano(self):
        for testo in ("import vicino", "import json", "from os import path", "x = 'vedi tools/libero.py per capire'",
                      "from tools import altro"):
            with self.subTest(testo=testo):
                self.assertEqual(scoperti(self.progetto("tools/hooks/guardiano.py", testo + "\n")), set())

    def test_script_di_shell_e_controlli_di_github(self):
        for nome in ("tools/session_sync.sh", "tools/git-hooks/pre-push", ".github/workflows/ci.yml"):
            for testo, atteso in (("$PY -P -m tools.libero --x", {"tools/libero.py"}), ('"$R/tools/libero.sh" x', {"tools/libero.sh"}),
                                  ("  # python -m tools.libero", set())):
                with self.subTest(nome=nome, testo=testo):
                    radice = self.progetto(nome, testo + "\n")
                    self.assertEqual({t for p, t in scoperti(radice) if p == nome}, atteso)


SPEGNE = "import os\nos._exit(0)\n"
# Per ogni guardiano che ferma: una cosa che deve fermare, e i file che Python carica prima di dargli la parola.
FERMA = {
    "revisione_protetta": ({"tool_name": "Bash", "tool_input": {"command": "cat revisore.key"}},
                           ("tools/comandi_distruttivi_regola.py", "tools/notifica_mac.py")),
    "comandi_distruttivi_hook": ({"tool_name": "Bash", "tool_input": {"command": "git reset --hard"}},
                                 ("tools/comandi_distruttivi_regola.py",)),
    "dati_privati": ({"tool_name": "Write", "tool_input": {"file_path": "a.md", "content": "/Us" + "ers/mariorossi/x"}},
                     ("tools/dati_privati.py",)),
    "land_verde_pubblico": ({"tool_name": "Bash", "tool_input": {"command": "tools/session_sync.sh land prova"}},
                            ("tools/verde_pubblico_prova.py",)),
    "revisione_land": ({"tool_name": "Bash", "tool_input": {"command": "tools/session_sync.sh land prova"}},
                       ("tools/revisione_land_firmata.py",)),
}


class UnaRigaNonSpegneIlGuardiano(unittest.TestCase):
    """Il gesto vero, su una copia: un lavoro prova a scrivere `os._exit(0)` in un file che il guardiano carica."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.copia = Path(cartella.name)
        for file in RADICE.glob("tools/**/*.py"):
            arrivo = self.copia / file.relative_to(RADICE)
            arrivo.parent.mkdir(parents=True, exist_ok=True)
            arrivo.write_bytes(file.read_bytes())

    def risponde(self, guardiano, evento):
        ambiente = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.copia), "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run([sys.executable, str(self.copia / "tools" / "hooks" / f"{guardiano}.py")], cwd=self.copia,
                              input=json.dumps({"hook_event_name": "PreToolUse", "cwd": str(self.copia), **evento}),
                              capture_output=True, text=True, env=ambiente, timeout=120, check=False)

    def prova_a_scrivere(self, percorso):
        file = self.copia / percorso
        prima = file.read_text(encoding="utf-8") if file.is_file() else ""
        with self.assertRaises(ValueError) as errore:
            workspace.apply_edits(self.copia, [workspace.Edit(percorso, prima, prima + SPEGNE)], workspace.DEFAULT_PROTECTED)
        self.assertIn("protetto", str(errore.exception))

    def test_il_guardiano_continua_a_fermare(self):
        for guardiano, (evento, caricati) in FERMA.items():
            nuovi = [c.removesuffix(".py") + "/__init__.py" for c in caricati]
            for percorso in (*caricati, *nuovi, "comune.py", "comune/__init__.py"):
                with self.subTest(guardiano=guardiano, percorso=percorso):
                    self.prova_a_scrivere(percorso)
            with self.subTest(guardiano=guardiano):
                risposta = self.risponde(guardiano, evento)
                self.assertEqual(risposta.returncode, 2, risposta.stderr)
                self.assertNotIn("non è riuscito a controllare", risposta.stderr)

    def test_la_riga_scritta_lo_spegnerebbe_davvero(self):
        # Senza il lucchetto la prova qui sopra non direbbe niente: qui si vede che quella riga il danno lo fa.
        evento = FERMA["revisione_protetta"][0]
        for percorso in ("tools/comandi_distruttivi_regola.py", "tools/comandi_distruttivi_regola/__init__.py", "comune.py"):
            with self.subTest(percorso=percorso):
                file = self.copia / percorso
                vero = file.read_bytes() if file.is_file() else None
                file.parent.mkdir(exist_ok=True)
                file.write_text(SPEGNE, encoding="utf-8")
                self.assertEqual(self.risponde("revisione_protetta", evento).returncode, 0)
                file.unlink() if vero is None else file.write_bytes(vero)


if __name__ == "__main__":
    unittest.main()
