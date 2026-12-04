#!/usr/bin/env python3
"""Diagnostica del simulatore iOS per la Ai-Software-House.

1. Elenca i simulatori disponibili con `xcrun simctl`.
2. Sceglie un iPhone (uno già acceso, altrimenti quello col runtime iOS più recente).
3. Lo avvia ("sblocca"), apre Simulator.app e attende il boot completo.
4. Verifica che risponda eseguendo un comando al suo interno.
5. Stampa l'UDID e lo salva in ~/Ai-Software-House/.env senza toccare le altre chiavi.

Uso:  python3 scripts/check_ios_simulator.py [--device "iPhone 17 Pro"]
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ENV_PATH = Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent.parent)) / ".env"


def simctl(*args, timeout=120):
    return subprocess.run(
        ["xcrun", "simctl", *args], capture_output=True, text=True, timeout=timeout
    )


def runtime_version(runtime_id):
    # es. com.apple.CoreSimulator.SimRuntime.iOS-27-0 -> (27, 0)
    m = re.search(r"iOS-(\d+)-(\d+)", runtime_id)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def list_iphones():
    out = simctl("list", "devices", "available", "--json")
    if out.returncode != 0:
        sys.exit(f"❌ xcrun simctl non funziona: {out.stderr.strip()}")
    devices = []
    for runtime, items in json.loads(out.stdout)["devices"].items():
        if ".iOS-" not in runtime:
            continue
        for d in items:
            if d["name"].startswith("iPhone"):
                devices.append({**d, "runtime": runtime})
    return devices


def pick_device(devices, wanted):
    if wanted:
        matches = [d for d in devices if d["name"] == wanted or d["udid"] == wanted]
        if not matches:
            sys.exit(f"❌ Nessun simulatore chiamato '{wanted}'.")
        return max(matches, key=lambda d: runtime_version(d["runtime"]))
    booted = [d for d in devices if d["state"] == "Booted"]
    if booted:
        return booted[0]
    return max(devices, key=lambda d: runtime_version(d["runtime"]))


def boot(device):
    udid = device["udid"]
    if device["state"] != "Booted":
        print(f"⏳ Avvio {device['name']}...")
        res = simctl("boot", udid)
        if res.returncode != 0 and "current state: Booted" not in res.stderr:
            sys.exit(f"❌ Avvio fallito: {res.stderr.strip()}")
    subprocess.run(["open", "-a", "Simulator", "--args", "-CurrentDeviceUDID", udid])
    res = simctl("bootstatus", udid, "-b", timeout=300)
    if res.returncode != 0:
        sys.exit(f"❌ Il simulatore non ha completato il boot: {res.stderr.strip()}")


def responds(udid):
    res = simctl("spawn", udid, "launchctl", "print", "system", timeout=30)
    return res.returncode == 0


def upsert_env(values):
    # Risolve ENV_PATH e verifica che stia dentro la cartella della house
    resolved_env_path = ENV_PATH.resolve()
    house_folder = Path(__file__).resolve().parent.parent
    if not resolved_env_path.is_relative_to(house_folder):
        raise ValueError("Il file .env deve stare nella cartella della house")

    lines = resolved_env_path.read_text().splitlines() if resolved_env_path.exists() else []
    remaining = dict(values)
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in remaining:
            lines[i] = f"{key}={remaining.pop(key)}"
    lines += [f"{k}={v}" for k, v in remaining.items()]
    resolved_env_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_env_path.write_text("\n".join(lines) + "\n")
    resolved_env_path.chmod(0o600)  # contiene token: leggibile solo dal proprietario


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--device", help="Nome o UDID del simulatore da usare")
    args = parser.parse_args()

    devices = list_iphones()
    if not devices:
        sys.exit("❌ Nessun simulatore iPhone disponibile. Installa un runtime iOS da Xcode.")

    print("📱 Simulatori iPhone disponibili:")
    for d in sorted(devices, key=lambda d: runtime_version(d["runtime"])):
        major, minor = runtime_version(d["runtime"])
        print(f"   • {d['name']:<22} iOS {major}.{minor:<4} {d['state']:<9} {d['udid']}")

    device = pick_device(devices, args.device)
    boot(device)

    if not responds(device["udid"]):
        sys.exit(f"❌ {device['name']} è acceso ma non risponde ai comandi.")

    print(f"✅ {device['name']} è pronto e risponde.")
    print(f"UDID: {device['udid']}")
    upsert_env({"IOS_SIMULATOR_UDID": device["udid"], "IOS_SIMULATOR_NAME": device["name"]})
    print(f"💾 Salvato in {ENV_PATH}")


if __name__ == "__main__":
    main()
