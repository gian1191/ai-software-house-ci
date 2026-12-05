"""Test per la funzione run di orchestrator, copre la correzione del walrus operator."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

# Assicuriamo che la radice del progetto sia nel path
sys.path.insert(0, str(Path(__file__).parent.parent))

import orchestrator


def test_run_walrus_operator_branch(monkeypatch, tmp_path):
    """Verifica che il branch con walrus operator non sollevi SyntaxError e sia eseguibile."""
    # Config minimo
    config = {
        "project": {"name": "test", "path": str(tmp_path)},
        "models": {},
        "workflow": {"recursion_limit": 10, "auto_resume": 0},
        "memory": {}
    }
    # Mock delle dipendenze esterne
    with patch("orchestrator.PostgresSaver"), \
         patch("orchestrator.build_graph") as mock_build, \
         patch("orchestrator.ordine_dipendenze.file_mancanti", return_value=[]), \
         patch("orchestrator.ordine_import_mancanti.moduli_mancanti", return_value=[]), \
         patch("orchestrator.ordine_dipendenze.gia_fatto", return_value=False), \
         patch("orchestrator.controllo_ordine.avvisi", return_value=[]), \
         patch("orchestrator.research.is_research", return_value=False), \
         patch("orchestrator.load_guard.acquire") as mock_acquire, \
         patch("orchestrator.model_gateway.configure"), \
         patch("orchestrator.visual_office.activate"), \
         patch("orchestrator.visual_office.begin_session"), \
         patch("orchestrator.visual_office.end_session"), \
         patch("orchestrator.model_gateway.refresh_provider_status"), \
         patch("orchestrator.model_gateway.usage_summary", return_value=""):

        mock_acquire.return_value.__enter__ = lambda s: None
        mock_acquire.return_value.__exit__ = lambda s, *a: None

        # Mock del grafo compilato
        mock_app = MagicMock()
        mock_app.get_state.return_value.values = {}
        mock_app.get_state.return_value.next = None
        mock_build.return_value.compile.return_value = mock_app

        # Esegui run con un task che non attiva sys.exit
        try:
            orchestrator.run(config, "task di prova", "test-thread")
        except SystemExit as e:
            # Se sys.exit viene chiamato per altri motivi, consideriamo fallito il test
            if e.code != 0:
                raise AssertionError(f"run ha chiamato sys.exit con codice {e.code}")
        except Exception as e:
            # Qualsiasi altra eccezione è un fallimento
            raise AssertionError(f"run ha sollevato un'eccezione: {e}")

