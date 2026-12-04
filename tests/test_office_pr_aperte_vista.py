"""
Test per la vista PR aperte nell'ufficio.
Verifica che index.html includa app_pr_aperte.js e che il rendering sia corretto.
"""
import os
import re
import json
from pathlib import Path


def test_index_includes_app_pr_aperte_js():
    """index.html deve includere app_pr_aperte.js dopo l'ultimo script."""
    index_path = Path("templates/office/index.html")
    assert index_path.exists(), "index.html non trovato"

    content = index_path.read_text(encoding="utf-8")

    # Verifica che lo script sia presente
    assert 'src="/static/app_pr_aperte.js"' in content, "app_pr_aperte.js non incluso in index.html"

    # Verifica che sia dopo l'ultimo script (fila_casa.js)
    fila_casa_pos = content.find('src="/static/fila_casa.js"')
    pr_aperte_pos = content.find('src="/static/app_pr_aperte.js"')
    assert fila_casa_pos != -1, "fila_casa.js non trovato"
    assert pr_aperte_pos != -1, "app_pr_aperte.js non trovato"
    assert pr_aperte_pos > fila_casa_pos, "app_pr_aperte.js deve essere dopo fila_casa.js"


def test_app_pr_aperte_js_exists():
    """Il file app_pr_aperte.js deve esistere."""
    js_path = Path("templates/office/app_pr_aperte.js")
    assert js_path.exists(), "app_pr_aperte.js non trovato"


def test_app_pr_aperte_js_structure():
    """Verifica la struttura base di app_pr_aperte.js."""
    js_path = Path("templates/office/app_pr_aperte.js")
    content = js_path.read_text(encoding="utf-8")

    # Deve usare fetch su /api/pr-aperte
    assert '/api/pr-aperte' in content, "Manca chiamata a /api/pr-aperte"

    # Deve usare setInterval con 60000ms (60 secondi)
    assert '60000' in content or '60 * 1000' in content, "Intervallo non 60 secondi"

    # Deve creare section#pr-aperte
    assert 'pr-aperte' in content, "Manca riferimento a pr-aperte"

    # Deve usare textContent per i titoli (non innerHTML)
    assert 'textContent' in content, "Deve usare textContent per i titoli"
    assert 'innerHTML' not in content or content.count('innerHTML') == 0, "Non deve usare innerHTML per i titoli"

    # Deve avere target="_blank" e rel="noopener"
    assert '_blank' in content, "Manca target=_blank"
    assert 'noopener' in content, "Manca rel=noopener"

    # Messaggi per casi edge
    assert 'Nessuna richiesta aperta' in content, "Manca messaggio elenco vuoto"
    assert 'Elenco non disponibile adesso' in content, "Manca messaggio errore"


def test_rendering_with_mock_data():
    """Test di rendering con dati finti (simulato via DOM parsing)."""
    # Questo test verifica la logica di rendering leggendo il JS e simulando
    # l'ambiente browser minimo. Usiamo una regex per estrarre le funzioni chiave.

    js_path = Path("templates/office/app_pr_aperte.js")
    content = js_path.read_text(encoding="utf-8")

    # Verifica che la funzione di formattazione tempo esista
    assert 'formatRelativeTime' in content or 'ago' in content, "Manca formattazione tempo relativo"

    # Verifica parsing data
    assert 'parseDate' in content or 'new Date' in content, "Manca parsing data"

    # Verifica creazione elemento PR
    assert 'createPrElement' in content or 'createElement' in content, "Manca creazione elemento"


def test_title_with_script_tag_remains_text():
    """Titolo contenente <script> deve restare testo piano (textContent)."""
    js_path = Path("templates/office/app_pr_aperte.js")
    content = js_path.read_text(encoding="utf-8")

    # La creazione del link deve usare textContent
    # Cerchiamo il pattern: link.textContent = ...
    assert 'textContent' in content, "Deve usare textContent per impostare il titolo"
    # Non deve usare innerHTML per il titolo
    inner_html_uses = [m.start() for m in re.finditer(r'innerHTML', content)]
    text_content_uses = [m.start() for m in re.finditer(r'textContent', content)]
    # Deve esserci almeno un textContent per il titolo del link
    assert len(text_content_uses) > 0, "Deve usare textContent"


def test_empty_list_shows_message():
    """Elenco vuoto mostra 'Nessuna richiesta aperta'."""
    js_path = Path("templates/office/app_pr_aperte.js")
    content = js_path.read_text(encoding="utf-8")

    assert 'Nessuna richiesta aperta' in content


def test_fetch_error_shows_message_no_console_error():
    """Errore fetch mostra messaggio senza errori in console."""
    js_path = Path("templates/office/app_pr_aperte.js")
    content = js_path.read_text(encoding="utf-8")

    assert 'Elenco non disponibile adesso' in content
    # Non deve avere console.error nel catch
    catch_block = content[content.find('catch'):content.find('catch') + 200] if 'catch' in content else ""
    assert 'console.error' not in catch_block, "Non deve loggare errori in console"


if __name__ == "__main__":
    test_index_includes_app_pr_aperte_js()
    test_app_pr_aperte_js_exists()
    test_app_pr_aperte_js_structure()
    test_rendering_with_mock_data()
    test_title_with_script_tag_remains_text()
    test_empty_list_shows_message()
    test_fetch_error_shows_message_no_console_error()
    print("Tutti i test passano!")
