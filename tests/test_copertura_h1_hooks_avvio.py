"""Hook: la riga di avvio `comune.esegui(da_evento)` e i rami rimasti scoperti."""
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.hooks import comune, nomi_ordine, pulizia_automatica, revisione_protetta, server_ufficio
from tools.hooks import sessione_troppo_lunga, test_mirati_hook as mirati_hook

HOOK = ["attese_ravvicinate", "cartella_condivisa", "casa_al_lavoro", "codice_a_mano", "comandi_distruttivi_hook",
        "dati_privati", "doc_nei_messaggi", "documentazione", "lavori_pesanti", "lavoro_non_salvato", "main_protetto",
        "nomi_ordine", "ordine_valido",
        "protezioni_accese", "pulizia_automatica", "pulizia_rami", "registro_novita", "revisione_land", "revisione_protetta",
        "server_ufficio", "sessione_troppo_lunga", "soldi", "sonar_falsi_positivi", "test_mirati_hook",
        "testi_italiano", "unioni_ferme", "usa_la_casa"]


class AvvioDegliHookTest(unittest.TestCase):
    def test_ogni_hook_passa_il_suo_evento_a_comune(self):
        for nome in HOOK:
            with self.subTest(hook=nome):
                modulo = importlib.import_module(f"tools.hooks.{nome}")
                righe = Path(modulo.__file__).read_text().splitlines(keepends=True)
                prima = next(i for i, r in enumerate(righe, 1) if r.startswith('if __name__ == "__main__"'))
                finto = mock.MagicMock()
                spazio = {"__name__": "__main__", "comune": finto, "da_evento": modulo.da_evento}
                exec(compile("\n" * (prima - 1) + "".join(righe[prima - 1:]), modulo.__file__, "exec"), spazio)
                finto.esegui.assert_called_once()
                argomenti, opzioni = finto.esegui.call_args
                self.assertEqual(argomenti, (modulo.da_evento,))
                self.assertIn(opzioni, ({}, {"nel_dubbio": "blocca"}))  # B31: i guardiani che proteggono


class RamiDegliHookTest(unittest.TestCase):
    def test_hook_che_leggono_un_campo_dell_evento(self):
        self.assertIsNone(nomi_ordine.da_evento({"tool_input": {"file_path": "x.txt", "content": "ciao"}}))
        self.assertIsNone(server_ufficio.da_evento({"tool_input": {"command": "ls"}}))
        self.assertIsNone(mirati_hook.da_evento({"tool_input": {"command": "ls"}}))

    def test_revisione_protetta_con_evento_che_non_e_un_dizionario(self):
        self.assertIsNone(revisione_protetta.da_evento(["non", "un", "dizionario"]))

    def test_righe_del_registro_che_non_sono_oggetti(self):
        self.assertEqual(0, sessione_troppo_lunga.contesto_attuale(["[1, 2]", ""]))

    def test_pulizia_automatica_aggiunge_la_radice_al_percorso(self):
        radice = str(Path(pulizia_automatica.__file__).resolve().parents[2])
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"HOOK_STATO": t}), \
                mock.patch.object(pulizia_automatica.comune, "git", return_value="true"), \
                mock.patch.object(sys, "path", [p for p in sys.path if p != radice]), \
                mock.patch("tools.pulizia_automatica.piano", return_value=[]), \
                mock.patch("tools.pulizia_automatica.esegui", return_value=[]):
            pulizia_automatica.da_evento({"hook_event_name": "Stop", "cwd": "/finto"})
            self.assertEqual(sys.path[0], radice)


if __name__ == "__main__":
    unittest.main()
