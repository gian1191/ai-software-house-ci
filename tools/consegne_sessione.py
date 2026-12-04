"""Strumento per generare il file di passaggio consegne (handoff.md) di una sessione.

Legge runs/<session>/events.jsonl ed estrae:
- task dal session_start
- errori dai say degli agenti di controllo
- outcome e pr_url dal session_end
- ramo dal worktree (se presente)

Scrive runs/<session>/handoff.md in italiano semplice.
Se events.jsonl manca o è illeggibile, scrive un handoff minimo senza sollevare.
"""
import json
import subprocess
from pathlib import Path


def _read_events(session_dir: Path) -> list[dict]:
    """Legge events.jsonl e restituisce lista di dizionari. Restituisce lista vuota se manca o è rotto."""
    events_file = session_dir / "events.jsonl"
    if not events_file.exists():
        return []
    events: list[dict] = []
    try:
        with events_file.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    # Riga rotta: la saltiamo ma continuiamo a leggere le altre
                    continue
    except OSError:
        return []
    return events


def _extract_task(events: list[dict]) -> str | None:
    for ev in events:
        if ev.get("type") == "session_start":
            return ev.get("task")
    return None


def _extract_failed_checks(events: list[dict]) -> list[str]:
    """Raccoglie i messaggi di errore dai say degli agenti di controllo."""
    errors: list[str] = []
    for ev in events:
        if ev.get("type") == "say":
            agent = ev.get("agent", "")
            content = ev.get("content", "")
            # Consideriamo errori i say che contengono segnali di fallimento
            if any(kw in content.lower() for kw in ("❌", "fallit", "error", "failed", "blocc")):
                errors.append(f"[{agent}] {content}")
    return errors


def _extract_outcome_and_pr(events: list[dict]) -> tuple[str | None, str | None]:
    for ev in events:
        if ev.get("type") == "session_end":
            return ev.get("outcome"), ev.get("pr_url")
    return None, None


def _get_branch_from_worktree(worktree: Path) -> str | None:
    """Legge il nome del branch dal worktree usando git."""
    if not worktree.exists():
        return None
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=worktree,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            branch = result.stdout.strip()
            if branch and branch != "HEAD":
                return branch
    except (subprocess.SubprocessError, OSError, TimeoutError):
        pass
    return None


def consegna(runs_dir: Path, session: str) -> Path:
    """Genera il file handoff.md per la sessione data.

    Args:
        runs_dir: Directory radice runs/ (es. Path("runs"))
        session: Nome della sessione (nome della sottocartella in runs/)

    Returns:
        Path al file handoff.md creato.
    """
    session_dir = runs_dir / session
    session_dir.mkdir(parents=True, exist_ok=True)
    handoff_path = session_dir / "handoff.md"

    events = _read_events(session_dir)

    if not events:
        # Handoff minimo
        content = f"# Handoff — {session}\n\n> ⚠️ Eventi assenti/illeggibili: impossibile ricostruire i dettagli.\n"
        handoff_path.write_text(content, encoding="utf-8")
        return handoff_path

    task = _extract_task(events)
    errors = _extract_failed_checks(events)
    outcome, pr_url = _extract_outcome_and_pr(events)

    worktree = session_dir / "worktree"
    branch = _get_branch_from_worktree(worktree)

    lines: list[str] = [f"# Handoff — {session}", ""]

    if task:
        lines.append(f"**Lavoro:** {task}")
        lines.append("")

    if outcome:
        lines.append(f"**Esito:** {outcome}")
        lines.append("")

    if pr_url:
        lines.append(f"**Pull Request:** {pr_url}")
        lines.append("")

    if branch:
        lines.append(f"**Ramo:** `{branch}`")
        lines.append("")

    if errors:
        lines.append("**Errori che hanno fermato i controlli:**")
        lines.append("")
        for err in errors:
            lines.append(f"- {err}")
        lines.append("")

    if not task and not outcome and not pr_url and not branch and not errors:
        lines.append("> ⚠️ Eventi assenti/illeggibili: impossibile ricostruire i dettagli.")

    content = "\n".join(lines)
    handoff_path.write_text(content, encoding="utf-8")
    return handoff_path
