"""O04d: le unioni automatiche fanno lo stesso lavoro su Mac e su Linux (casa finta, comandi finti).

Si lancia sempre una copia dello script dentro una casa finta: quello del progetto vero non parte mai.
"""
import os
import subprocess
import unittest

from tests.test_shell_prove import Ambiente

SCRIPT = "tools/unioni_automatiche.sh"
SISTEMI = ("Darwin", "Linux")
ADESSO = 100000  # l'ora finta, in secondi: la prova non guarda l'orologio vero


class Casa(Ambiente):
    def __init__(self, test: unittest.TestCase, sistema: str, attrezzi: bool = True, venv: bool = True, telegram: int = 0):
        super().__init__(test)
        self.script = self.copia(SCRIPT)
        self.casa = self.script.parent.parent
        self.ordini = self.casa / "runs" / "cotti-ordini"
        self.registri = self.home / "registri"
        self.registri.mkdir()
        # il python della casa finta (o quello del PATH se .venv manca): sa dire dove stanno i registri
        corpo = (f'case "$*" in "-m tools.sistema registri") echo "{self.registri}";; '
                 f'"-m tools.telegram_notifica"*) exit {telegram};; esac')
        self.finto("python3", corpo)
        if venv:
            python = self.casa / ".venv" / "bin" / "python"
            python.parent.mkdir(parents=True)
            python.write_text(f'#!/bin/bash\necho "venv $*" >> "{self.chiamate}"\n{corpo}\n', encoding="utf-8")
            python.chmod(0o755)
        if attrezzi:
            self.ordini.mkdir(parents=True)
            (self.ordini / "stato-land.sh").write_text('echo riga1\necho "LIBERO:ok"\n', encoding="utf-8")
        self.finto("uname", f"echo {sistema}")
        self.finto("date", f'if [ "$1" = +%s ]; then echo {ADESSO}; else echo "2026-12-30 12:00:00"; fi')
        # come i due «stat» veri: ognuno capisce solo la sua forma
        forma = "-f %m" if sistema == "Darwin" else "-c %Y"
        self.finto("stat", f'[ "$1 $2" = "{forma}" ] || exit 1; cat "$3.eta"')
        for comando in ("git", "pgrep"):
            self.finto(comando, "exit 1")
        self.finto("gh")
        self.finto("osascript")

    def stop(self, secondi: int) -> None:
        file = self.ordini / "STOP-UNIONI.txt"
        file.write_text("motivo\n", encoding="utf-8")
        (self.ordini / "STOP-UNIONI.txt.eta").write_text(str(ADESSO - secondi), encoding="utf-8")

    def giro(self):
        extra = {"UNIONI_LOCK": str(self.dir / "lock"), "UNIONI_PREFISSO": ""}
        return self.lancia(self.script, extra=extra, cwd=self.dir)

    def log(self) -> str:
        file = self.ordini / "unioni-automatiche.log"
        return file.read_text(encoding="utf-8") if file.exists() else ""


class UgualeSuiDue(unittest.TestCase):
    def test_trova_la_casa_dal_posto_dello_script(self):
        for sistema in SISTEMI:
            with self.subTest(sistema):
                a = Casa(self, sistema)
                esito = a.giro()
                self.assertEqual(esito.returncode, 0, esito.stderr)
                self.assertIn("giro finito", a.log())
                self.assertFalse((a.home / "Ai-Software-House").exists())

    def test_legge_la_stessa_data(self):
        for sistema in SISTEMI:
            with self.subTest(sistema):
                giovane, vecchio = Casa(self, sistema), Casa(self, sistema)
                giovane.stop(10)
                giovane.giro()
                self.assertIn("fermo: c'è", giovane.log())
                vecchio.stop(4000)
                vecchio.giro()
                self.assertIn("lo tolgo e riprovo", vecchio.log())

    def test_senza_gli_attrezzi_della_casa_lo_scrive_nel_registro(self):
        for sistema in SISTEMI:
            with self.subTest(sistema):
                a = Casa(self, sistema, attrezzi=False)
                esito = a.giro()
                self.assertEqual(esito.returncode, 1)
                testo = (a.registri / "ai-software-house-unioni.log").read_text(encoding="utf-8")
                self.assertIn("Non posso unire: manca", testo)
                self.assertIn("stato-land.sh", testo)
                self.assertNotIn("gh auth", a.registro())

    def test_senza_venv_lo_scrive_e_va_avanti(self):
        a = Casa(self, "Linux", venv=False)
        esito = a.giro()
        self.assertEqual(esito.returncode, 0, esito.stderr)
        self.assertIn("manca .venv", a.log())

    def _fermo(self, sistema: str, telegram: int = 0) -> Casa:
        a = Casa(self, sistema, telegram=telegram)
        (a.ordini / "allinea-tutto.sh").write_text(f'echo FERMO prova >> "{a.ordini}/allinea-tutto-stato.txt"\n', encoding="utf-8")
        a.finto("gh", 'case "$1 $2" in "pr list") echo 1;; esac')
        self.assertEqual(a.giro().returncode, 1)
        return a

    def test_su_linux_l_avviso_passa_da_telegram(self):
        a = self._fermo("Linux")
        self.assertIn("venv -m tools.telegram_notifica invia Casa: unioni", a.registro())
        self.assertNotIn("avviso non mandato", a.log())
        self.assertIn("avviso non mandato", self._fermo("Linux", telegram=1).log())

    def test_sul_mac_non_cambia(self):
        self.assertNotIn("telegram_notifica", self._fermo("Darwin").registro())


class Installa(unittest.TestCase):
    def test_senza_launchctl_dice_che_comando_usare(self):
        a = Ambiente(self)
        script = a.copia("tools/unioni-automatiche-installa.sh")
        a.reale("dirname", "bash")
        for argomenti in ((), ("togli",)):
            esito = self._solo_bin(a, script, argomenti)
            self.assertEqual(esito.returncode, 1)
            self.assertIn("tools/servizi_installa.sh installa", esito.stdout)

    def _solo_bin(self, a, script, argomenti):
        return subprocess.run([str(a.bin / "bash"), str(script), *argomenti], capture_output=True, text=True, check=False,
                              env={**os.environ, "HOME": str(a.home), "PATH": str(a.bin)})


if __name__ == "__main__":
    unittest.main()
