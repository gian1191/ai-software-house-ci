# Come configurare il token SonarCloud per i controlli pubblici

## Prerequisiti
- Un **Personal Access Token** SonarCloud con scope `Quality Gate` (generato da Account → Security).
- La variabile `SONAR_TOKEN` impostata nell'ambiente CI (GitHub Actions secrets → `SONAR_TOKEN`).

## Attivazione controlli pubblici
Impostare `CONTROLLI_PUBBLICI=1` (o creare `runs/controlli-pubblici.txt` con contenuto `1`).  
Quando è attivo, la CI usa il progetto SonarCloud della **copia pubblica** per decidere se il semaforo è verde.

## Checklist per evitare il semaforo rosso
- [ ] `SONAR_TOKEN` presente nei secrets del repository privato.
- [ ] Il token ha accesso al progetto SonarCloud della copia pubblica.
- [ ] Il client Sonar (`tools/sviluppo_rosso.py` o `tools/sonar_gate_main.py`) include `headers={"X-Sonar-Token": SONAR_TOKEN}` in ogni chiamata a `/api/quality_gates/project_status`.
- [ ] Il test `tests/test_sonar_gate_auth.py` passa in locale e in CI.

## Debug rapido
```bash
# Verifica che l'intestazione sia nel codice
grep -n "X-Sonar-Token" tools/*.py

# Simula una chiamata (richiede token valido)
curl -H "X-Sonar-Token: $SONAR_TOKEN" \
  "https://sonarcloud.io/api/quality_gates/project_status?projectKey=my-project"
```

Se la chiamata restituisce `401` o `403`, il token non ha i permessi corretti.

## Documentazione correlata
- `docs/tecnica/sonar-gate-authentication.md` (dettagli tecnici)
- `docs/architettura/sviluppo-rosso-copia-pubblica.md` (flusso controlli pubblici)
