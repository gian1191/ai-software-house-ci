"""K95h: il foglio di esempio dei progetti non si cambia di nascosto.

Da `house-config.example.json` la casa copia il foglio dei progetti che non ne hanno uno. Il sì a quel foglio c'è già solo
se il progetto non aveva un foglio e l'esempio è proprio quello conosciuto; e l'esempio sta fra i file protetti.
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests.test_hook_cartella_condivisa import CasaFinta, evento_bash
from tests.test_progetto_importato_foglio import FoglioFinto
from tools import project_config, workspace
from tools.hooks import cartella_condivisa, usa_la_casa

ESEMPIO = "house-config.example.json"
RITOCCATO = {"sonar": {"enabled": False}, "models": {"claude_code": {"enabled": True}}, "workflow": {"mode": "ricerca"}}


class NatoDallEsempioTest(FoglioFinto):
    """Il foglio creato dalla casa vera, dall'esempio vero, in una casa e in un progetto finti."""

    def setUp(self):
        super().setUp()
        self.esempio, self.foglio = self.casa / ESEMPIO, self.progetto / "house-config.json"
        self.esempio.write_bytes(project_config.EXAMPLE.read_bytes())
        for nome, valore in (("HOUSE_DIR", self.casa), ("EXAMPLE", self.esempio), ("sonar_lookup", lambda *_: ("k", None))):
            finto = mock.patch.object(project_config, nome, valore)
            finto.start()
            self.addCleanup(finto.stop)
        (self.progetto / "app.py").write_text("x = 1\n", encoding="utf-8")  # ha già codice: niente regola dei progetti nuovi

    def ritocca(self) -> None:
        vero = json.loads(self.esempio.read_text(encoding="utf-8"))
        self.esempio.write_text(json.dumps(orch.deep_merge(vero, RITOCCATO)), encoding="utf-8")

    def approvato(self) -> bool:
        return orch.foglio_approvato(self.progetto, self.foglio.read_bytes())

    def test_l_esempio_e_quello_conosciuto(self):
        """Rossa qui: l'esempio è cambiato. Va riletto voce per voce, e solo dopo si aggiorna ESEMPIO_CONOSCIUTO."""
        self.assertEqual(project_config.impronta(self.esempio.read_bytes()), project_config.ESEMPIO_CONOSCIUTO)

    def test_un_progetto_normale_nasce_come_prima(self):
        self.assertIsNotNone(project_config.ensure_config(self.progetto))
        self.assertTrue(self.approvato())
        self.assertNotIn("avviso_foglio", orch.load_config(self.progetto))

    def test_da_un_esempio_ritoccato_il_foglio_aspetta_il_si(self):
        self.ritocca()
        for rifatto in (False, True):
            with self.subTest(rifatto=rifatto):
                self.foglio.unlink(missing_ok=True)
                self.assertTrue(project_config.ensure_config(self.progetto, force=rifatto)["models"]["claude_code"]["enabled"])
                self.assertFalse(self.approvato())
                config = orch.load_config(self.progetto)
                self.assertTrue(config["sonar"]["enabled"])
                self.assertFalse(config["models"]["claude_code"]["enabled"])
                self.assertIn("--approva", config["avviso_foglio"])

    def test_basta_un_segno_diverso(self):
        self.esempio.write_bytes(self.esempio.read_bytes() + b"\n")
        project_config.ensure_config(self.progetto)
        self.assertFalse(self.approvato())

    def test_un_foglio_rifatto_aspetta_il_si(self):
        """`--force` butta via il foglio di prima: anche con l'esempio vero, quello nuovo Titolare non l'ha letto."""
        self.foglio.write_text('{"workflow": {"mode": "ricerca"}}', encoding="utf-8")
        self.approva()
        self.assertTrue(self.approvato())
        project_config.ensure_config(self.progetto, force=True)
        self.assertFalse(self.approvato())
        self.assertNotIn("avviso_foglio", orch.load_config(self.progetto))  # l'esempio vero non chiede niente di delicato
        self.approva()
        self.assertTrue(self.approvato())

    def test_si_giudica_lo_stesso_testo_che_si_copia(self):
        """L'esempio si legge una volta sola: chi lo cambia fra una lettura e l'altra non ci guadagna."""
        vero = project_config._safe_read(self.esempio)
        self.ritocca()
        letture = iter([vero])
        with mock.patch.object(project_config, "_safe_read",
                               lambda p, leggi=project_config._safe_read: next(letture) if p == self.esempio else leggi(p)):
            foglio = project_config.ensure_config(self.progetto)
        self.assertFalse(foglio["models"]["claude_code"]["enabled"])
        self.assertTrue(self.approvato())


class ChiPuoCambiareLEsempioTest(unittest.TestCase):
    def test_gli_aiutanti_della_casa_no(self):
        for percorso in (ESEMPIO, ESEMPIO.upper()):
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))
        with tempfile.TemporaryDirectory() as cartella:
            file = Path(cartella, ESEMPIO)
            file.write_text("{}\n", encoding="utf-8")
            for percorso in (ESEMPIO, f"./{ESEMPIO}"):
                with self.subTest(percorso=percorso), self.assertRaisesRegex(ValueError, "protetto"):
                    workspace.apply_edits(Path(cartella), [workspace.Edit(percorso, "{}", "[]")], workspace.DEFAULT_PROTECTED)
            self.assertEqual(file.read_text(encoding="utf-8"), "{}\n")

    def modifica(self, percorso: str, cartella: str, strumento: str = "Edit"):
        evento = {"tool_name": strumento, "tool_input": {"file_path": percorso}, "cwd": cartella}
        return usa_la_casa.da_evento(evento)

    def test_una_sessione_che_lo_modifica_viene_fermata(self):
        with tempfile.TemporaryDirectory() as cartella:
            subprocess.run(["git", "init", "-q", cartella], check=True)
            for percorso in (ESEMPIO, f"{cartella}/{ESEMPIO}", f"{cartella}/docs/../{ESEMPIO}", "House-Config.Example.JSON"):
                for strumento in ("Edit", "Write"):
                    with self.subTest(percorso=percorso, strumento=strumento):
                        self.assertEqual(self.modifica(percorso, cartella, strumento), ("blocca", usa_la_casa.MOTIVO_ESEMPIO))
            for percorso in ("package.json", "docs/esempio.json", "house-config.example.md"):
                with self.subTest(percorso=percorso):
                    self.assertIsNone(self.modifica(percorso, cartella))

    def test_si_cambia_solo_dichiarandolo(self):
        with tempfile.TemporaryDirectory() as cartella:
            Path(cartella, ".claude").mkdir()
            Path(cartella, ".claude", "collegamento-minimo.txt").write_text(f"# il sì di Titolare\n{ESEMPIO}\n", encoding="utf-8")
            self.assertIsNone(self.modifica(ESEMPIO, cartella))

    def test_il_foglio_dei_permessi_non_lo_lascia_aperto(self):
        """Una riga dichiarata resta per sempre: chi la usa, a lavoro finito la toglie."""
        dichiarati = usa_la_casa._leggi_dichiarati(str(project_config.HOUSE_DIR))
        self.assertIsNotNone(usa_la_casa.decidi("Edit", str(project_config.EXAMPLE), dichiarati))

    def test_un_comando_che_lo_scrive_nella_casa_viene_fermato_e_le_letture_passano(self):
        """I comandi si giudicano soltanto: nessuno parte."""
        scrivono = (f"echo '{{}}' > {ESEMPIO}", f"cp /tmp/x.json {ESEMPIO}", f"mv /tmp/x.json ./{ESEMPIO}",
                    f"sed -i s/a/b/ {ESEMPIO}", f"cat /tmp/x | tee {ESEMPIO}", f"git checkout altro -- {ESEMPIO}",
                    f"python3 -c \"open('{ESEMPIO}', 'w').write('x')\"", f"cat > {ESEMPIO} <<'EOF'\n{{}}\nEOF")
        leggono = (f"cat {ESEMPIO}", f"grep -n enabled {ESEMPIO}", f"python3 -m json.tool {ESEMPIO}", f"git log -3 -- {ESEMPIO}",
                   f"cat {ESEMPIO} | head -5", f"diff {ESEMPIO} /tmp/x.json")
        with CasaFinta() as (casa, condivisa, _), mock.patch.dict("os.environ", {"HOME": str(casa)}):
            for comando in scrivono:
                with self.subTest(comando=comando):
                    self.assertEqual(cartella_condivisa.da_evento(evento_bash(comando, condivisa))[0], "blocca")
            for comando in leggono:
                with self.subTest(comando=comando):
                    self.assertIsNone(cartella_condivisa.da_evento(evento_bash(comando, condivisa)))


if __name__ == "__main__":
    unittest.main()
