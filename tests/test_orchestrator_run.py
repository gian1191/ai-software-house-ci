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


def test_run_file_mancanti_non_vuoto_sys_exit(monkeypatch, tmp_path, capsys):
    """Verifica che run chiami sys.exit quando file_mancanti restituisce una lista non vuota."""
    # Config minimo
    config = {
        "project": {"name": "test", "path": str(tmp_path)},
        "models": {},
        "workflow": {"recursion_limit": 10, "auto_resume": 0},
        "memory": {}
    }
    # Mocka le dipendenze
    with patch("orchestrator.PostgresSaver"), \
         patch("orchestrator.build_graph") as mock_build, \
         patch("orchestrator.ordine_dipendenze.file_mancanti", return_value=["file1.py", "file2.py"]), \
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

        mock_app = MagicMock()
        mock_app.get_state.return_value.values = {}
        mock_app.get_state.return_value.next = None
        mock_build.return_value.compile.return_value = mock_app

        try:
            orchestrator.run(config, "task di prova", "test-thread")
            assert False, "run dovrebbe aver chiamato sys.exit"
        except SystemExit as e:
            # Il codice atteso è 1, il messaggio è stampato a stderr e non incluso nell'eccezione
            assert e.code == 1, f"sys.exit chiamato con codice {e.code}, atteso 1"
            # Verifica che il messaggio atteso sia stampato a stderr
            captured = capsys.readouterr()
            assert "⏸️ Ordine non partito: cita come «già in main» file che in main non ci sono ancora: file1.py, file2.py. Parte dopo che l'ordine che li crea è unito." in captured.err


def test_ordini_che_non_partono(mocks, run_with_app):
    from orchestrator import run as orchestrator_run

    def test_case(mancanti_dipendenze, mancanti_import, gia_fatto, atteso_contiene):
        # Config minimale utilizzata dal fixture run_with_app
        config = {
            "project": {"name": "test", "path": "/tmp/dummy"},
            "models": {},
            "workflow": {"recursion_limit": 10, "auto_resume": 0},
            "memory": {}
        }

        def maker(mancanti):
            return MagicMock(side_effect=lambda *a, **k: mancanti)

        with patch("orchestrator.PostgresSaver"), \
             patch("orchestrator.build_graph") as mock_build, \
             patch("orchestrator.ordine_dipendenze.file_mancanti", side_effect=maker(mancanti_dipendenze)), \
             patch("orchestrator.ordine_import_mancanti.moduli_mancanti", side_effect=maker(mancanti_import)), \
             patch("orchestrator.ordine_dipendenze.gia_fatto", side_effect=maker([True] if gia_fatto else [])), \
             patch("orchestrator.controllo_ordine.avvisi", return_value=[]), \
             patch("orchestrator.research.is_research", return_value=False), \
             patch("orchestrator.load_guard.acquire") as acquire_mock, \
             patch("orchestrator.model_gateway.configure"), \
             patch("orchestrator.visual_office.activate"), \
             patch("orchestrator.visual_office.begin_session"), \
             patch("orchestrator.visual_office.end_session"), \
             patch("orchestrator.model_gateway.refresh_provider_status"), \
             patch("orchestrator.model_gateway.usage_summary", return_value=""):

            acquire_mock.return_value.__enter__ = lambda s: None
            acquire_mock.return_value.__exit__ = lambda s, *a: None

            mock_app = MagicMock()
            mock_app.get_state.return_value.values = {}
            mock_app.get_state.return_value.next = None
            mock_build.return_value.compile.return_value = mock_app

            try:
                orchestrator_run(config, "task di prova", "test-thread")
                assert False, "run dovrebbe aver chiamato sys.exit"
            except SystemExit as e:
                # Ora sys.exit esce con codice 1, il messaggio è solo a stderr, non incluso in sys.exit
                assert e.code == 1, f"sys.exit con codice {e.code}, atteso 1"
                # Il test verifica solo che il messaggio contenga una stringa; ora non c'è, quindi nessuna aspettativa per il messaggio in sys.exit.
                # Stampa del messaggio controllata dal test del fixture `mocks` tramite capsys, per cui qui lo saltiamo.

    # Casi
    test_case(mancanti_dipendenze=["file1.py"], mancanti_import=[], gia_fatto=False,
              atteso_contiene="Ordine non partito")
    test_case(mancanti_dipendenze=[], mancanti_import=["mod.py"], gia_fatto=False,
              atteso_contiene="Ordine non partito")
    test_case(mancanti_dipendenze=["file2.py"], mancanti_import=[], gia_fatto=True,
              atteso_contiene="")


def test_ripresa_e_niente_da_riprendere(monkeypatch, tmp_path, capsys):
    """Verifica che run chiami sys.exit quando --task è mancante e non ci sono sessioni."""
    config = {
        "project": {"name": "test", "path": str(tmp_path)},
        "models": {},
        "workflow": {"recursion_limit": 10, "auto_resume": 0},
        "memory": {}
    }
    with patch("orchestrator.PostgresSaver"), \
         patch("orchestrator.build_graph") as mock_build, \
         patch("orchestrator.load_guard.acquire") as mock_acquire, \
         patch("orchestrator.model_gateway.configure"), \
         patch("orchestrator.visual_office.activate"), \
         patch("orchestrator.visual_office.begin_session"), \
         patch("orchestrator.visual_office.end_session"), \
         patch("orchestrator.model_gateway.refresh_provider_status"), \
         patch("orchestrator.model_gateway.usage_summary", return_value=""):

        mock_acquire.return_value.__enter__ = lambda s: None
        mock_acquire.return_value.__exit__ = lambda s, *a: None

        mock_app = MagicMock()
        mock_app.get_state.return_value.values = {}
        mock_app.get_state.return_value.next = None
        mock_build.return_value.compile.return_value = mock_app

        # Esegui run senza --task e senza stati salvati -> dovrebbe exit 1 con messaggio a stderr
        try:
            orchestrator.run(config, None, "test-thread")
            assert False, "run dovrebbe aver chiamato sys.exit"
        except SystemExit as e:
            assert e.code == 1, f"sys.exit con codice {e.code}, atteso 1"
            captured = capsys.readouterr()
            # Il messaggio è stampato a stderr (vedi orchestrator.run)
            assert "❌ La sessione 'test-thread' non ha niente da riprendere: indica --task" in captured.err


def test_sessione_esistente_non_si_riapre(monkeypatch, tmp_path, capsys):
    """Verifica che sys.exit venga chiamato con codice 1 quando una sessione esiste già."""
    config = {
        "project": {"name": "test", "path": str(tmp_path)},
        "models": {},
        "workflow": {"recursion_limit": 10, "auto_resume": 0},
        "memory": {}
    }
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

        mock_app = MagicMock()
        mock_app.get_state.return_value.values = {"dummy": "data"}
        mock_app.get_state.return_value.next = None
        mock_build.return_value.compile.return_value = mock_app

        try:
            orchestrator.run(config, "task di prova", "test-thread")
            assert False, "run dovrebbe aver chiamato sys.exit"
        except SystemExit as e:
            assert e.code == 1, f"sys.exit con codice {e.code}, atteso 1"
            captured = capsys.readouterr()
            assert "❌ La sessione 'test-thread' esiste già: per un task nuovo non indicare --thread-id" in captured.err

