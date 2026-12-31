"""Gli hook delle regole: la decisione (funzione pura) e la risposta a Claude Code."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import casa_al_lavoro  # noqa: E402
import cartella_condivisa  # noqa: E402
import codice_a_mano  # noqa: E402
import comune  # noqa: E402
import documentazione  # noqa: E402
import lavori_pesanti  # noqa: E402
import lavoro_non_salvato  # noqa: E402
import main_protetto  # noqa: E402
import pulizia_rami  # noqa: E402
import revisione_land  # noqa: E402
import server_ufficio  # noqa: E402
import soldi  # noqa: E402
import testi_italiano  # noqa: E402


class TestRisposta(unittest.TestCase):
    def test_via_libera(self):
        self.assertEqual(comune.rispondi("PreToolUse", None), (0, "", ""))

    def test_blocca_prima_dello_strumento(self):
        self.assertEqual(comune.rispondi("PreToolUse", ("blocca", "no")), (2, "", "no"))

    def test_chiedi(self):
        codice, out, _ = comune.rispondi("PreToolUse", ("chiedi", "sicuro?"))
        self.assertEqual(codice, 0)
        dati = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(dati["permissionDecision"], "ask")
        self.assertEqual(dati["permissionDecisionReason"], "sicuro?")

    def test_blocca_a_fine_turno(self):
        codice, out, _ = comune.rispondi("Stop", ("blocca", "salva"))
        self.assertEqual(codice, 0)
        self.assertEqual(json.loads(out), {"decision": "block", "reason": "salva"})

    def test_avvisa(self):
        codice, out, _ = comune.rispondi("Stop", ("avvisa", "attenzione"))
        self.assertEqual((codice, json.loads(out)), (0, {"systemMessage": "attenzione"}))


class TestCartellaCondivisa(unittest.TestCase):
    def test_casi(self):
        d = cartella_condivisa.decidi
        self.assertEqual(d("a.py", False, True)[0], "blocca")
        self.assertIn("session_sync", d("a.py", False, True)[1])
        self.assertIsNone(d("a.py", True, True))
        self.assertIsNone(d("a.py", False, False))
        self.assertIsNone(d("runs/cotti-ordini/x.txt", False, True))


class TestMainProtetto(unittest.TestCase):
    def test_bloccati(self):
        d = main_protetto.decidi
        for comando in ("git push --force origin x", "git push -f", "git push origin +x:y",
                        "git push --force-with-lease", "git push origin main",
                        "git push origin HEAD:main", "git -C /r push origin main",
                        "ls && git push -f origin x"):
            self.assertEqual(d(comando, "ai/x")[0], "blocca", comando)
        self.assertEqual(d("git commit -m x", "main")[0], "blocca")
        self.assertEqual(d("git push", "main")[0], "blocca")

    def test_permessi(self):
        d = main_protetto.decidi
        for comando in ("git push origin --delete ai/x", "tools/session_sync.sh land x",
                        "git push -u origin ai/x", "git status", "echo 'git push -f'", ""):
            self.assertIsNone(d(comando, "ai/x"), comando)
        # G96a: senza virgolette git è una parola a sé, e quello che c'è davanti potrebbe lanciarlo
        self.assertEqual(d("echo git push -f", "ai/x")[0], "blocca")
        self.assertIsNone(d("git commit -m x", "ai/x"))

    def test_cartella_diversa(self):
        d = main_protetto.decidi
        rami = {"/shared": "main", "/wt": "ai/x"}
        self.assertIsNone(d("cd /wt && git commit -m x", "main", rami.get))
        self.assertEqual(d("cd /shared && git commit -m x", "ai/x", rami.get)[0], "blocca")
        self.assertIsNone(d("git -C /wt commit -m x", "main", rami.get))

    def test_spostamento_di_bit_non_apre_un_testo_incorporato(self):
        self.assertEqual(main_protetto.decidi("echo $((1 << 2))\ngit push -f", "ai/x")[0], "blocca")

    def test_testo_incorporato_non_e_un_comando(self):
        comando = "cat > a.txt <<EOF\ngit push -f origin x\nEOF\nls"
        self.assertIsNone(main_protetto.decidi(comando, "ai/x"))
        self.assertEqual(main_protetto.decidi("cat <<EOF\nx\nEOF\ngit push -f", "ai/x")[0], "blocca")


class TestSoldi(unittest.TestCase):
    def test_casi(self):
        d = soldi.decidi
        self.assertEqual(d("Bash", "", "python start_house.py --claude opus")[0], "chiedi")
        self.assertIsNone(d("Bash", "", "python start_house.py --free"))
        self.assertEqual(d("Edit", "/r/house-config.json", '"anthropic": {"enabled": true}')[0], "blocca")
        self.assertIsNone(d("Edit", "/r/house-config.json", '"anthropic": {"enabled": false}'))
        self.assertEqual(d("Write", "/r/.env", "ANTHROPIC_API_KEY=sk-ant-12345678")[0], "blocca")
        self.assertIsNone(d("Write", "/r/.env", "ANTHROPIC_API_KEY="))


class TestLavoroNonSalvato(unittest.TestCase):
    def test_casi(self):
        d = lavoro_non_salvato.decidi
        self.assertIsNone(d([], False))
        self.assertIsNone(d([" M a.py"], True))
        esito = d([" M a.py", "?? b.py", " M c.py", " M d.py"], False)
        self.assertEqual(esito[0], "blocca")
        self.assertIn("4 file", esito[1])
        self.assertIn("a.py", esito[1])


class TestCasaAlLavoro(unittest.TestCase):
    def test_lancio(self):
        self.assertTrue(casa_al_lavoro.e_lancio("python start_house.py --task x"))
        self.assertTrue(casa_al_lavoro.e_lancio("nohup ./catena.sh &"))
        self.assertFalse(casa_al_lavoro.e_lancio("ls"))

    def test_decisione(self):
        d = casa_al_lavoro.decidi
        attiva = ["python start_house.py --task x"]
        self.assertEqual(d(True, attiva, False)[0], "avvisa")  # mai più bloccare: i risvegli costano
        self.assertIsNone(d(True, attiva, True))
        self.assertIsNone(d(False, attiva, False))
        self.assertIsNone(d(True, ["grep start_house.py", "ls"], False))

    def test_ricorda_la_sessione(self):
        with tempfile.TemporaryDirectory() as t:
            os.environ["HOOK_STATO"] = t
            try:
                ev = {"session_id": "s1", "hook_event_name": "PreToolUse",
                      "tool_input": {"command": "python start_house.py"}}
                self.assertIsNone(casa_al_lavoro.da_evento(ev))
                self.assertEqual(os.listdir(t), ["casa-s1"])
            finally:
                del os.environ["HOOK_STATO"]


class TestServerUfficio(unittest.TestCase):
    def test_casi(self):
        d = server_ufficio.decidi
        for comando in ("launchctl kickstart -k gui/501/com.ai-software-house.office",
                        "launchctl bootout gui/501/com.ai-software-house.office",
                        "tools/office_service.sh restart", "tools/office_service.sh stop",
                        "tailscale serve reset"):
            self.assertEqual(d(comando)[0], "chiedi", comando)
        for comando in ("tools/office_service.sh status", "launchctl print gui/501/com.ai-software-house.office", ""):
            self.assertIsNone(d(comando), comando)

    def test_comandi_di_linux(self):
        """O04c: su Linux l'ufficio lo tiene acceso systemd, e i servizi li mette e li toglie servizi_installa.sh."""
        d = server_ufficio.decidi
        for comando in ("systemctl --user stop ai-software-house-office",
                        "systemctl --user restart ai-software-house-office.service",
                        "systemctl --user disable --now ai-software-house-office",
                        "systemctl --user --now disable ai-software-house-office",
                        "systemctl --user mask ai-software-house-office",
                        "systemctl --user try-restart ai-software-house-office",
                        "systemctl --user reload-or-restart ai-software-house-office",
                        "systemctl --user stop 2>&1 ai-software-house-office",
                        "systemctl --user stop $(echo ok; echo ai-software-house-office)",
                        "systemctl --user kill ai-software-house-office",
                        "systemctl stop --user ai-software-house-office",
                        "systemctl --user stop ai-software-house-pulizia ai-software-house-office",
                        "systemctl --user stop \\\n  ai-software-house-office",
                        "systemctl --user stop 'ai-software-house-*'",
                        "cd /tmp && systemctl --user stop ai-software-house-office",
                        "tools/servizi_installa.sh togli", "bash tools/servizi_installa.sh  togli",
                        "'tools/servizi_installa.sh' togli", "tools/servizi_installa.sh togli casa",
                        "tools/servizi_installa.sh \\\n togli",
                        "tools/servizi_installa.sh installa"):
            with self.subTest(comando=comando):
                self.assertEqual((d(comando) or ("libero",))[0], "chiedi")
        # Il nome o il verbo scritto altrove: in una variabile, in un giro o passato da xargs; e i jolly qualunque.
        for comando in ("for s in ai-software-house-office ai-software-house-giri; do systemctl --user stop $s; done",
                        "S=ai-software-house-office; systemctl --user stop $S",
                        "S=ai-software-house-office\nsystemctl --user restart \"$S\"",
                        "V=stop; systemctl --user $V ai-software-house-office",
                        "P=ai-software-house; systemctl --user stop $P-office",
                        "systemctl --user stop ai-software-house-$X",
                        "echo ai-software-house-office | xargs systemctl --user stop",
                        "systemctl --user stop '*office*'", "systemctl --user stop 'ai-*'",
                        "for a in togli installa; do tools/servizi_installa.sh $a; done",
                        "tools/servizi_installa.sh \"$A\""):
            with self.subTest(comando=comando):
                self.assertEqual((d(comando) or ("libero",))[0], "chiedi")
        for comando in ("systemctl --user status ai-software-house-office",
                        "systemctl --user is-active ai-software-house-office",
                        "systemctl --user show ai-software-house-office",
                        "systemctl --user stop ai-software-house-giri.timer",
                        "for s in ai-software-house-giri; do systemctl --user stop $s; done",
                        "for s in ai-software-house-office; do systemctl --user status $s; done",
                        "systemctl --user stop '*giri*'", "grep togli tools/servizi_installa.sh",
                        "systemctl --user daemon-reload",
                        "systemctl --user status ai-software-house-office; echo stop",
                        "journalctl --user -u ai-software-house-office",
                        "tools/servizi_installa.sh stato", "tools/servizi_installa.sh stato giri",
                        "cat tools/servizi_installa.sh"):
            with self.subTest(comando=comando):
                self.assertIsNone(d(comando))


class TestLavoriPesanti(unittest.TestCase):
    def test_casi(self):
        d = lavori_pesanti.decidi
        self.assertEqual(d("python -m unittest discover -s tests", True)[0], "chiedi")
        self.assertEqual(d("whisper a.mp3", True)[0], "chiedi")
        self.assertIsNone(d("python -m tools.load_guard run suite -- python -m unittest discover", True))
        self.assertIsNone(d("tools/session_sync.sh land x", True))
        self.assertIsNone(d("python -m unittest discover", False))
        self.assertIsNone(d("ls", True))


class TestPuliziaRami(unittest.TestCase):
    def test_casi(self):
        d = pulizia_rami.decidi
        self.assertIsNone(d([]))
        self.assertIsNone(d(["origin/main", "origin/HEAD -> origin/main", "origin/ai-house/x"]))
        esito = d(["origin/main", "origin/ai/a", "origin/ai/b"])
        self.assertEqual(esito[0], "avvisa")
        self.assertIn("ai/a, ai/b", esito[1])


class TestTestiItaliano(unittest.TestCase):
    ORDINE = "runs/cotti-ordini/x.txt"

    def test_casi(self):
        d = testi_italiano.decidi
        buono = "Cosa cambia e perché: il testo è per tutti. Non serve altro che una frase con la logica di un ordine."
        self.assertIsNone(d(self.ORDINE, buono))
        self.assertEqual("blocca", d(self.ORDINE, "This should be done when the user and the team must run this for the build")[0])
        self.assertIn("inglese", d(self.ORDINE, "This should be done when the user and the team must run this for the build")[1])
        self.assertIn("spiegazione", d(self.ORDINE, "Il file va sostituito con la riga di codice che non basta")[1])
        self.assertIsNone(d("tools/a.py", "This should be done"))
        self.assertIsNone(d(self.ORDINE, ""))
        self.assertIsNone(d(self.ORDINE, "una parte di un file con la riga", intero=False))
        self.assertEqual(d(self.ORDINE, "for x in y: this and that with the from when should must", intero=False)[0], "avvisa")
        self.assertIsNone(d(self.ORDINE, "Questa modifica serve a spiegare il perché di una riga che non ha senso da sola."))


class TestRevisioneLand(unittest.TestCase):
    def test_casi(self):
        d = revisione_land.decidi
        self.assertIsNone(d("ls", set()))
        self.assertIsNone(d("tools/session_sync.sh land hook", {"hook"}))
        esito = d("tools/session_sync.sh land hook", set())
        self.assertEqual(esito[0], "blocca")
        self.assertIn("runs/revisioni/hook.ok", esito[1])
        self.assertIsNone(d("tools/session_sync.sh start hook", set()))


class TestCodiceAMano(unittest.TestCase):
    def test_casi(self):
        d = codice_a_mano.decidi
        self.assertEqual(d("/r/orchestrator.py")[0], "avvisa")
        self.assertIsNone(d("/r/tests/test_a.py"))
        self.assertIsNone(d("/r/tools/hooks/x.py"))
        self.assertIsNone(d("/r/docs/a.md"))
        self.assertIsNone(d("/r/.claude/hooks.py"))


class TestDocumentazione(unittest.TestCase):
    def test_casi(self):
        d = documentazione.decidi
        self.assertIsNone(d("ls", ["a.py"]))
        self.assertIsNone(d("git commit -m x", ["tests/test_a.py", "docs/x.md"]))
        self.assertEqual(d("git commit -m x", ["orchestrator.py"])[0], "avvisa")
        self.assertEqual(d("tools/session_sync.sh land x", ["orchestrator.py"])[0], "blocca")
        solo_arch = d("git commit", ["orchestrator.py", "docs/architettura/01-panoramica.md"])
        self.assertIn("guida in parole semplici", solo_arch[1])
        self.assertNotIn("documentazione tecnica", solo_arch[1])
        solo_guida = d("tools/session_sync.sh land x", ["tools/a.py", "docs/guida/01-cosa-fa.md"])
        self.assertIn("documentazione tecnica", solo_guida[1])
        self.assertIsNone(d("git commit", ["a.py", "docs/ARCHITETTURA.md", "docs/GUIDA_SEMPLICE.md"]))
        self.assertIsNone(d("tools/session_sync.sh land x", ["a.py", "docs/ARCHITETTURA.md", "docs/guida/a.md"]))

    def test_comando_solo_citato_o_configurazione(self):
        d = documentazione.decidi
        self.assertIsNone(d('echo "poi session_sync.sh land x"', ["a.py"]))
        self.assertIsNone(d('git log --grep "git commit"', ["a.py"]))
        self.assertIsNone(d("git commit -m x", [".claude/settings.json", "tools/hooks/settings.esempio.json"]))
        self.assertEqual(d("cd w && tools/session_sync.sh land x", ["a.py"])[0], "blocca")

    def test_comando_con_bash_davanti_o_git_con_c(self):
        """B57 (R2-5.8): `bash …session_sync.sh land` e `git -c a=b commit` sono gli stessi comandi."""
        d = documentazione.decidi
        for comando in ("bash tools/session_sync.sh land x", "sh tools/session_sync.sh land x",
                        "cd w && bash ./tools/session_sync.sh land x"):
            self.assertEqual(d(comando, ["orchestrator.py"])[0], "blocca", comando)
        for comando in ("git -c a=b commit -m x", "git -c a=b -c c=d commit", "git -C w -c a=b commit"):
            self.assertEqual(d(comando, ["orchestrator.py"])[0], "avvisa", comando)
        self.assertIsNone(d("bash tools/session_sync.sh status", ["orchestrator.py"]))
        self.assertIsNone(d("git -c a=b log", ["orchestrator.py"]))


class TestDaRiga(unittest.TestCase):
    """Prova vera: lo script riceve l'evento su stdin come da Claude Code."""

    def lancia(self, nome, evento):
        r = subprocess.run([sys.executable, str(HOOKS / nome)], input=json.dumps(evento),
                           capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout, r.stderr

    def test_blocca_push_forzato(self):
        codice, _, err = self.lancia("main_protetto.py", {
            "hook_event_name": "PreToolUse", "cwd": str(HOOKS), "tool_name": "Bash",
            "tool_input": {"command": "git push --force origin x"}})
        self.assertEqual(codice, 2)
        self.assertIn("forzare", err)

    def test_chiede_per_claude_a_pagamento(self):
        codice, out, _ = self.lancia("soldi.py", {
            "hook_event_name": "PreToolUse", "cwd": str(HOOKS), "tool_name": "Bash",
            "tool_input": {"command": "python start_house.py --claude opus"}})
        self.assertEqual(codice, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_via_libera_e_input_rotto(self):
        codice, out, _ = self.lancia("main_protetto.py", {
            "hook_event_name": "PreToolUse", "cwd": str(HOOKS), "tool_name": "Bash",
            "tool_input": {"command": "ls"}})
        self.assertEqual((codice, out), (0, ""))
        r = subprocess.run([sys.executable, str(HOOKS / "soldi.py")], input="non json",
                           capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
