# Uso del token SonarQube / SonarCloud

## Dove si usa

- `tools/sonar_gate_main.py`: controlla Quality Gate, vulnerabilità e bloccanti su branch `main`
- Workflow CI che richiamano lo stesso modulo

## Formato del token

Il token è una stringa opaca generata da SonarCloud (es. `sqp_...` o `sqp_...`). Non contiene due punti.

## Autenticazione HTTP

Due modalità equivalenti:

| Metodo | Header generato | Note |
|--------|-----------------|------|
| `auth=(token, "")` | `Authorization: Basic <base64(token:)>` | Usato dal codice attuale |
| `headers={"Authorization": f"Bearer {token}"}` | `Authorization: Bearer <token>` | Alternativa esplicita |

Entrambi sono supportati ufficialmente da SonarCloud.

## Errore comune: X-Sonar-Token

L'header `X-Sonar-Token: <token>` **non** è documentato né supportato come metodo di autenticazione. Le richieste che lo usano vengono trattate come anonime (accesso solo a dati pubblici).

## Rotazione del token

Se il token viene rigenerato su SonarCloud, aggiorna il valore in `.env` e riavvia eventuali processi che lo hanno in memoria.
