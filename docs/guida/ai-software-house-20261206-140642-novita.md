# Novità 2026-12-06 14:06:42 — Correzione automatica per nuovi avvisi Sonar

## In parole semplici
Quando i controlli sulla copia pubblica danno **rosso** perché Sonar ha trovato **segnalazioni nuove** (cose che prima andavano bene e ora no), la casa **si mette in fila da sola** l'ordine per correggerle.

## Cosa cambia per chi usa la casa
- **Prima**: il rosso restava lì, qualcuno doveva accorgersene e lanciare la correzione a mano.
- **Ora**: se il rosso è *solo* per segnalazioni nuove, la casa crea automaticamente un ordine di correzione in cima alla lista. Il programmatore lo trova pronto quando guarda la fila.
- **Sicurezza**: se qualcosa va storto mentre crea l'ordine (disco pieno, rete, token scaduto…), **il rosso non sparisce**. Chi guarda i controlli vede comunque che c'è un problema.

## Quando succede
1. I controlli della copia pubblica finiscono.
2. L'esito è **rosso** e il motivo contiene la marca `NUOVA` (significa: Sonar ha segnalato cose nuove).
3. C'è un numero di PR valido.
4. Allora parte `segnalazioni_ordine.metti_in_fila` e scrive il file ordine.

## Niente da fare per l'utente
È tutto automatico. L'unico segnale visibile è che, aprendo la fila degli ordini, c'è già il lavoro di correzione pronto in cima.
