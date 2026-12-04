#!/usr/bin/env python3
"""
Test che verifica la coerenza tra hook in tools/hooks/ e .claude/settings.json
"""
# prova-di-regola
import json
import re
import unittest
from pathlib import Path

# Legge .claude/settings.json dalla radice del progetto (stesso approccio di test_hook_configurazione.py)
ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = ROOT / ".claude" / "settings.json"
HOOKS_DIR = ROOT / "tools" / "hooks"

# Eccezioni: hook scritti ma non ancora accesi in settings.json
# Da accendere a mano in settings.json: togliere da qui appena acceso
NON_ANCORA_ACCESI = {"revisione_protetta.py", "ordine_valido.py", "sonar_falsi_positivi.py", "comandi_distruttivi_hook.py"}  # ordine_valido.py: non ancora pronto per l'attivazione; sonar_falsi_positivi.py: ordine a parte; comandi_distruttivi_hook.py: da registrare in settings.json da Gianluca


def _load_settings() -> dict:
    """Carica .claude/settings.json"""
    with SETTINGS_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _hook_files() -> list[Path]:
    """Restituisce i file hook (con def da_evento) in tools/hooks/, escludendo moduli."""
    esclusi = {"comune.py", "casa_controlli.py"}
    hook_files = []
    for p in HOOKS_DIR.glob("*.py"):
        if p.name in esclusi:
            continue
        # Verifica che contenga "def da_evento"
        if "def da_evento" in p.read_text(encoding="utf-8"):
            hook_files.append(p)
    return hook_files


def _commands_from_settings(settings: dict) -> list[str]:
    """Estrae tutti i comandi dalla sezione hooks di settings.json (gestisce struttura nidificata con matcher)."""
    commands = []
    hooks_section = settings.get("hooks", {})
    for event_hooks in hooks_section.values():
        if isinstance(event_hooks, list):
            for item in event_hooks:
                if isinstance(item, dict):
                    # Può avere "hooks" annidato (struttura con matcher)
                    nested_hooks = item.get("hooks")
                    if isinstance(nested_hooks, list):
                        for h in nested_hooks:
                            if isinstance(h, dict):
                                cmd = h.get("command") or h.get("cmd") or h.get("hook")
                                if cmd:
                                    commands.append(cmd)
                            elif isinstance(h, str):
                                commands.append(h)
                    # O può avere direttamente "command" (struttura piatta)
                    else:
                        cmd = item.get("command") or item.get("cmd") or item.get("hook")
                        if cmd:
                            commands.append(cmd)
                elif isinstance(item, str):
                    commands.append(item)
    return commands


class TestHookCablati(unittest.TestCase):
    def test_hook_presenti_in_settings(self):
        """Ogni hook in tools/hooks/ deve essere referenziato in settings.json (eccetto NON_ANCORA_ACCESI)."""
        settings = _load_settings()
        commands = _commands_from_settings(settings)
        hook_files = _hook_files()

        for hook_file in hook_files:
            nome = hook_file.name
            if nome in NON_ANCORA_ACCESI:
                self.assertTrue(hook_file.exists(), f"Eccezione {nome} non esiste come file")
                continue

            hook_name = nome[:-3]  # toglie .py
            found = any(hook_name in cmd for cmd in commands)
            self.assertTrue(
                found,
                f"Hook {nome} non trovato in nessun comando di .claude/settings.json. "
                f"Comandi disponibili: {commands}"
            )

    def test_comandi_puntano_a_file_esistenti(self):
        """Ogni comando in settings.json deve puntare a un file esistente in tools/hooks/."""
        settings = _load_settings()
        commands = _commands_from_settings(settings)

        for cmd in commands:
            match = re.search(r"tools/hooks/([\w_-]+\.py)", cmd)
            if match:
                hook_file = HOOKS_DIR / match.group(1)
                self.assertTrue(
                    hook_file.exists(),
                    f"Comando '{cmd}' punta a {hook_file} che non esiste"
                )


if __name__ == "__main__":
    unittest.main()
