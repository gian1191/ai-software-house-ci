"""Aiuto comune per le prove che interrogano templates/office/claude_sala.js con node."""
import json
import subprocess
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


def esegui(espressione):
    script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "claude_sala.js")], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)
