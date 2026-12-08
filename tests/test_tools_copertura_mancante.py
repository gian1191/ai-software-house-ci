import subprocess
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path
from tools import agenti, controlli_pubblici, controlli_qui, land_automatico

class TestToolsCoperturaMancante(unittest.TestCase):

    def setUp(self):
        self.agents_data = {
            "Agente1": {
                "name": "Agente1",
                "description": "Descrizione Agente1",
                "modello": "Modello1",
                "sforzo": "basso",
                "sale_a": "Titolare"
            },
            "Agente2": {
                "name": "Agente2",
                "description": "Descrizione Agente2",
                "modello": "Modello2",
                "sforzo": "medio",
                "sale_a": "Agente1"
            }
        }
        self.skills_data = [
            {"name": "Abilita1", "roles": ["Ruolo1"]},
            {"name": "Abilita2", "agenti": ["Agente1"]}
        ]

    def test_agenti_carica_file_non_esistente(self):
        with patch('pathlib.Path.is_dir', return_value=False):
            result = agenti.carica(Path("non_esistente"))
            self.assertEqual(result, {})

    def test_agenti_controlla_senza_skills(self):
        agenti_incompleti = {
            "Agente1": {
                "name": "Agente1",
                "description": "Descrizione Agente1",
                "modello": "Modello1",
                "sforzo": "invalido",
                "sale_a": "Inesistente"
            }
        }
        result = agenti.controlla(agenti_incompleti)
        expected = [
            "L'agente «Agente1» ha lo sforzo «invalido»: deve essere basso, medio, alto.",
            "L'agente «Agente1» passa il lavoro a «Inesistente», che non esiste."
        ]
        self.assertEqual(result, expected)

    def test_agenti_controlla_con_skills(self):
        agenti_con_skills = {
            "Agente1": {
                "name": "Agente1",
                "description": "Descrizione Agente1",
                "modello": "Modello1",
                "sforzo": "basso",
                "sale_a": "Titolare",
                "abilita": ["Abilita1"]
            }
        }
        skills_incompleti = [
            {"name": "Abilita1", "roles": ["Ruolo1"]},
            {"name": "Abilita2", "agenti": ["Agente2"]}
        ]
        result = agenti.controlla(agenti_con_skills, skills_incompleti)
        expected = [
            "L'agente «Agente1» usa l'abilità «Abilita2», che non esiste."
        ]
        self.assertEqual(result, expected)

    def test_agenti_abilita_di_con_abilita(self):
        agente = {
            "name": "Agente1",
            "abilita": ["Abilita1"]
        }
        result = agenti.abilita_di(agente, self.skills_data)
        expected = ["Abilita1"]
        self.assertEqual(result, expected)

    def test_agenti_abilita_di_senza_abilita(self):
        agente = {
            "name": "Agente1",
            "ruolo": "Ruolo1"
        }
        result = agenti.abilita_di(agente, self.skills_data)
        expected = ["Abilita1"]
        self.assertEqual(result, expected)

    def test_agenti_orfane(self):
        result = agenti.orfane(self.agents_data, self.skills_data)
        expected = ["Abilita2"]
        self.assertEqual(result, expected)

    def test_agenti_foglio_claude_con_abilita(self):
        agente = {
            "name": "Agente1",
            "description": "Descrizione Agente1",
            "modello": "Modello1",
            "sforzo": "basso"
        }
        result = agenti.foglio_claude(agente, ["Abilita1"])
        expected = (
            "---\nname: Agente1\ndescription: \"Descrizione Agente1\"\n"
            "model: Modello1\neffort: low\n---\n"
            "Segui l'ordine alla lettera; il criterio di accettazione decide quando hai finito.\n"
            "Prima di cominciare leggi queste abilità: skills/Abilita1.md\n"
        )
        self.assertEqual(result, expected)

    def test_agenti_scrivi_con_skills(self):
        with patch('pathlib.Path.mkdir'), patch('pathlib.Path.write_text'):
            result = agenti.scrivi(self.agents_data, Path("cartella_test"), self.skills_data)
            expected = [Path("cartella_test/Agente1.md"), Path("cartella_test/Agente2.md")]
            self.assertEqual(result, expected)

    def test_controlli_pubblici_attivi_interruttore_spento(self):
        with patch('os.environ.get', return_value=None), patch('pathlib.Path.read_text', side_effect=OSError):
            result = controlli_pubblici.attivi()
            self.assertFalse(result)

    def test_controlli_pubblici_da_usare_repo_errato(self):
        result = controlli_pubblici.da_usare("repo_errato")
        self.assertFalse(result)

    def test_controlli_pubblici_ramo_copia_ai_house(self):
        result = controlli_pubblici.ramo_copia("ai-house/nome")
        expected = "casa/nome"
        self.assertEqual(result, expected)

    def test_controlli_pubblici_ramo_copia_ai_sessione(self):
        result = controlli_pubblici.ramo_copia("ai/nome")
        expected = "casa/claude-nome"
        self.assertEqual(result, expected)

    def test_controlli_qui_passi(self):
        with patch('pathlib.Path.iterdir', return_value=[]):
            result = controlli_qui.passi(Path("progetto_test"))
            expected = []
            self.assertEqual(result, expected)

    def test_land_automatico_rebase_conflitto(self):
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(returncode=1, cmd="git rebase")):
            result = land_automatico.rebase(Path("wt_test"), "base_test", subprocess.run)
            expected = (False, "")
            self.assertEqual(result, expected)

    def test_land_automatico_base_ferma(self):
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(returncode=1, cmd="git rev-parse")):
            result = land_automatico.base_ferma(Path("wt_test"), "base_test", subprocess.run)
            self.assertTrue(result)

    def test_land_automatico_togli_se_mio_non_mio(self):
        result = land_automatico.togli_se_mio(Path("wt_test"), "ramo_test", "mio_test", subprocess.run)
        self.assertFalse(result)

    def test_land_automatico_invia_rifiutato(self):
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(returncode=1, cmd="git push")):
            with self.assertRaises(land_automatico.InvioRifiutato):
                land_automatico.invia(Path("wt_test"), "tema_test", subprocess.run)

    def test_land_automatico_controlla_verde(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            result = land_automatico.controlla("ramo_test", "base_test", Path("wt_test"), subprocess.run)
            expected = "OK"
            self.assertEqual(result, expected)

    def test_land_automatico_verde_scritto_false(self):
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(returncode=1, cmd="git show")):
            result = land_automatico.verde_scritto("ramo_test", Path("wt_test"), subprocess.run)
            self.assertFalse(result)

    def test_land_automatico_pubblica(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            result = land_automatico.pubblica("tema_test", Path("wt_test"), subprocess.run)
            self.assertIsInstance(result, subprocess.CompletedProcess)

    def test_land_automatico_lavora_invio_rifiutato(self):
        with patch('subprocess.run', side_effect=subprocess.CalledProcessError(returncode=1, cmd="git push")):
            with self.assertRaises(land_automatico.InvioRifiutato):
                land_automatico.lavora("tema_test", "base_test", Path("wt_test"), subprocess.run)

    def test_land_automatico_avviso_mac(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            land_automatico.avviso_mac("tema_test", "base_test")

    def test_land_automatico_worktree_per_git(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            result = land_automatico.worktree_per_git(Path("qui_test"))
            self.assertIsInstance(result, Path)

    def test_land_automatico_da_un_worktree(self):
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0)):
            result = land_automatico.da_un_worktree(Path("qui_test"), Path("cartella_test"))
            self.assertIsInstance(result, Path)

