# Novità per chi usa la casa: Voto completo della copia pubblica

**Cosa cambia**: ora c'è un controllo più severo per decidere se la copia pubblica è «pulita».

Prima bastava che SonarCloud dicesse «Quality Gate OK». Ora serve **anche** che non ci siano **segnalazioni nuove** (nuovi problemi rilevati da Sonar rispetto alla base).

**Risultato pratico**:
- Se c'è anche solo una segnalazione nuova → il voto diventa «OK, con …» (non è pulito).
- Solo se il Quality Gate è OK **e** zero segnalazioni nuove → voto «OK» pulito.

**Nota**: questo voto da solo **non cambia ancora il semaforo verde** della copia pubblica. Per attivarlo servirà un passo successivo (collegare questo voto nella funzione `esame` di `controlli_pubblici.py`).
