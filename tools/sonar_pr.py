import os
import sys
import requests
from dotenv import load_dotenv

load_dotenv()
SONAR_URL = "https://sonarcloud.io/api/issues/search"
COMPONENT_KEY = "gian1191_ai-software-house"


def issue_aperte_pr(numero: int, token: str) -> int:
    params: dict[str, str | int] = {
        "componentKeys": COMPONENT_KEY,
        "pullRequest": str(numero),
        "resolved": "false",
        "ps": 1,
    }
    r = requests.get(SONAR_URL, params=params, auth=(token, ""), timeout=30)
    r.raise_for_status()
    return r.json().get("paging", {}).get("total", 0)


def main(argv: list[str]) -> int:
    token = os.getenv("SONAR_TOKEN")
    if not token:
        print("SONAR_TOKEN non impostato")
        return 1
    if len(argv) < 1:
        print("Uso: python -m tools.sonar_pr <numero_pr>")
        return 1
    numero = int(argv[0])
    totale = issue_aperte_pr(numero, token)
    print(f"Sonar sulla PR {numero}: {totale} issue aperte")
    return 1 if totale > 0 else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
