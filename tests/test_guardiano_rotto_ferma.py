"""Ordine G52: un guardiano che si rompe mentre parte deve fermare, mai diventare una porta aperta.

I guardiani che «nel dubbio fermano» (quelli con `comune.esegui(da_evento, nel_dubbio="blocca")`: i cinque del K05,
il guardiano della revisione, quello dei comandi distruttivi e quello della cartella condivisa, sia per Edit/Write sia
per Bash) in `.claude/settings.json` si lanciano senza `exec` e con `|| exit 2`: ogni uscita diversa da 0 e 2 (un
import rotto, il file comune rotto, python3 che manca) diventa un blocco. Gli altri guardiani restano come prima.
Il guardiano della cartella condivisa ferma anche se il file della regola dei comandi esce da solo (`sys.exit`).
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
HOOKS = RADICE / "tools" / "hooks"
FORMA_FERMA = '[ -f "$f" ] || exit 2; python3 "$f" || exit 2'
FORMA_PASSA = '[ -f "$f" ] || exit 0; exec python3 "$f"'
PYTHON = shutil.which("python3") or "/usr/bin/python3"


def voci():
    """(evento, matcher, nome del guardiano, comando) per ogni guardiano di settings.json."""
    dati = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    for evento, gruppi in dati["hooks"].items():
        for gruppo in gruppi:
            for h in gruppo["hooks"]:
                nome = h["command"].split("tools/hooks/", 1)[1].split(".py", 1)[0]
                yield evento, gruppo.get("matcher"), nome, h["command"]


def fermano():
    """I guardiani che nel codice, se si rompono, fermano."""
    return sorted(p.stem for p in HOOKS.glob("*.py") if 'nel_dubbio="blocca"' in p.read_text(encoding="utf-8"))


def lancia(comando, progetto, evento, path=None):
    ambiente = {"PATH": path if path is not None else f"{Path(PYTHON).parent}:/usr/bin:/bin",
                "CLAUDE_PROJECT_DIR": str(progetto), "HOME": str(progetto), "HOOK_STATO": str(progetto / "stato")}
    return subprocess.run(["/bin/sh", "-c", comando], input=json.dumps(evento), capture_output=True, text=True,
                          cwd=str(progetto), env=ambiente, timeout=120, check=False)


def evento_per(matcher, cartella):
    if matcher and "Bash" not in matcher.split("|"):
        return {"hook_event_name": "PreToolUse", "tool_name": "Write",
                "tool_input": {"file_path": str(Path(cartella) / "nota.txt"), "content": "ciao"}}
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "echo ciao"}}


class ElencoGuardiani(unittest.TestCase):
    def test_la_lista_comprende_almeno_quelli_dell_ordine(self):
        attesi = {"main_protetto", "revisione_land", "land_verde_pubblico", "dati_privati", "sonar_falsi_positivi",
                  "revisione_protetta", "cartella_condivisa"}
        self.assertLessEqual(attesi, set(fermano()))

    def test_chi_ferma_si_lancia_con_exit_2_e_gli_altri_restano(self):
        nomi = set(fermano())
        visti = set()
        for _evento, _matcher, nome, comando in voci():
            with self.subTest(nome=nome):
                self.assertTrue(comando.endswith(FORMA_FERMA if nome in nomi else FORMA_PASSA), comando)
                if nome in nomi:
                    self.assertNotIn("exec ", comando)
                    visti.add(nome)
        self.assertEqual(visti, nomi)  # ognuno è registrato almeno una volta

    def test_cartella_condivisa_ferma_sia_per_i_file_sia_per_i_comandi(self):
        matcher = {m for _e, m, nome, _c in voci() if nome == "cartella_condivisa"}
        self.assertEqual(matcher, {"Edit|Write|NotebookEdit", "Bash"})


class RottoFerma(unittest.TestCase):
    """Per ognuno: import rotto, file comune rotto e interprete mancante danno blocco (uscita 2)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.progetto = Path(self._tmp.name)
        (self.progetto / "tools" / "hooks").mkdir(parents=True)

    def prova(self, guasto, path=None):
        for evento, matcher, nome, comando in voci():
            if nome not in fermano():
                continue
            with self.subTest(guasto=guasto, nome=nome, evento=evento):
                shutil.copy(HOOKS / f"{nome}.py", self.progetto / "tools" / "hooks" / f"{nome}.py")
                uscita = lancia(comando, self.progetto, evento_per(matcher, self.progetto), path)
                self.assertEqual(uscita.returncode, 2, uscita.stderr)

    def test_import_rotto_ferma(self):
        # manca tools/hooks/comune.py: l'import del guardiano non riesce (python esce con 1)
        self.prova("import rotto")

    def test_file_comune_rotto_ferma(self):
        (self.progetto / "tools" / "hooks" / "comune.py").write_text("def rotto(:\n", encoding="utf-8")
        self.prova("comune rotto")

    def test_interprete_mancante_ferma(self):
        vuota = self.progetto / "senza-python"
        vuota.mkdir()
        self.prova("interprete mancante", path=str(vuota))


class CasoNormale(unittest.TestCase):
    """Un evento qualsiasi dà la stessa risposta con il comando nuovo e con quello di prima."""

    def test_stessa_risposta_di_prima(self):
        nomi = set(fermano())
        with tempfile.TemporaryDirectory() as cartella:
            for _evento, matcher, nome, comando in voci():
                if nome not in nomi:
                    continue
                with self.subTest(nome=nome, matcher=matcher):
                    prima = comando.replace(FORMA_FERMA, '[ -f "$f" ] || exit 2; exec python3 "$f"')
                    evento = evento_per(matcher, cartella)
                    ora, allora = lancia(comando, RADICE, evento), lancia(prima, RADICE, evento)
                    self.assertEqual((ora.returncode, ora.stdout), (allora.returncode, allora.stdout))
                    self.assertIn(ora.returncode, (0, 2))

    def test_un_blocco_vero_resta_un_blocco(self):
        (comando,) = [c for _e, _m, nome, c in voci() if nome == "main_protetto"]
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
                  "tool_input": {"command": "git push --force origin main"}}
        self.assertEqual(lancia(comando, RADICE, evento).returncode, 2)


class RegolaCheEsceDaSola(unittest.TestCase):
    """Se tools/comandi_distruttivi_regola.py fa `sys.exit` (0 o 1), il comando non passa: blocco."""

    def test_sys_exit_della_regola_ferma(self):
        (comando,) = [c for _e, m, nome, c in voci() if nome == "cartella_condivisa" and m == "Bash"]
        for codice in (0, 1):
            with self.subTest(codice=codice), tempfile.TemporaryDirectory() as cartella:
                progetto = Path(cartella)
                (progetto / "tools" / "hooks").mkdir(parents=True)
                for nome in ("cartella_condivisa.py", "comune.py"):
                    shutil.copy(HOOKS / nome, progetto / "tools" / "hooks" / nome)
                (progetto / "tools" / "__init__.py").write_text("", encoding="utf-8")
                # una cartella condivisa vera (git con tools/session_sync.sh): solo lì la regola dei comandi si carica
                (progetto / "tools" / "session_sync.sh").write_text("", encoding="utf-8")
                subprocess.run(["git", "init", "-q", str(progetto)], check=True, timeout=60)
                (progetto / "tools" / "comandi_distruttivi_regola.py").write_text(
                    f"import sys\nsys.exit({codice})\n", encoding="utf-8")
                uscita = lancia(comando, progetto, evento_per("Bash", progetto))
                self.assertEqual(uscita.returncode, 2, uscita.stderr)
                self.assertIn("Il guardiano cartella_condivisa non è riuscito a controllare", uscita.stderr)

    def test_sys_exit_dentro_la_regola_ferma(self):
        import sys
        sys.path.insert(0, str(HOOKS))
        self.addCleanup(sys.path.remove, str(HOOKS))
        import cartella_condivisa

        class Uscente:
            def __getattr__(self, _nome):
                def esce(*_a, **_k):
                    raise SystemExit(0)
                return esce

        vecchia = cartella_condivisa.regola
        cartella_condivisa.regola = Uscente()
        self.addCleanup(setattr, cartella_condivisa, "regola", vecchia)
        with self.assertRaises(RuntimeError):
            cartella_condivisa.decidi_comando("rm -rf x", os.getcwd(), os.getcwd(), {})


if __name__ == "__main__":
    unittest.main()
