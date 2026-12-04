# Rete anti-regressione: regole come hook

In parole semplici: prima di pubblicare, un controllo automatico blocca ciò che rischia di rompere cose già buone. Vale per Claude (hook in `.claude/settings.json`) e per la casa (`tools/hooks/casa_controlli.py`, a fine sessione).

- `tools/hooks/rete_regressioni.py`: blocca `session_sync.sh land` se una correzione non ha prove, se si tolgono funzioni ancora usate o se cambi JS o script shell senza una prova; avvisa prima di `git commit`.
- `tools/copertura_shell.py`: misura la copertura degli script shell (base `tools/copertura_shell_base.json`, mai sotto il livello attuale).
