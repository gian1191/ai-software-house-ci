# Cosa fa questo repository

Questo repository è una **software house di agenti**.  
È un programma che scrive codice al posto tuo.  
Usa solo modelli di intelligenza artificiale **gratuiti** (Gemini Flash, Qwen su Groq, varianti `:free` di OpenRouter).  
I modelli passano attraverso un router locale chiamato **FreeLLMAPI**.

## Gli agenti (i ruoli dell'azienda)

Ogni agente ha un compito preciso, come in una vera azienda:

- **Product Manager**: capisce cosa vuoi tu e trasforma la richiesta in un piano tecnico breve.
- **Context Builder**: crea una copia isolata del progetto, raccoglie i file giusti e li prepara per chi deve scrivere il codice.
- **Developer**: scrive il codice vero e proprio. Lavora solo sulla copia isolata, con percorsi relativi.
- **Controlli automatici**: cercano password lasciate nel codice, errori di sintassi, problemi di stile e di tipi, e fanno girare i test e il controllo di qualità sul codice nuovo. Se qualcosa non va, rimandano il lavoro al Developer.
- **Pentest** (l'«hacker» della casa, acceso di default): prova ad attaccare il codice appena scritto, solo sul Mac, e segnala le falle. Se ne trova di gravi, il Developer le corregge una volta.
- **QA** (Quality Assurance): legge le modifiche, i test, Sonar e il rapporto del Pentest, e decide se il lavoro è approvato. Se il simulatore iPhone è attivo prova anche l'app.
- **Publisher**: quando il QA approva, toglie la richiesta di unione su GitHub dallo stato di bozza.

Altri due agenti compaiono solo se la casa è configurata con la «pipeline separata»: **Rilascio** (pubblica il lavoro su GitHub e apre la richiesta di unione in bozza) e **Sonar** (aspetta e legge l'analisi di SonarCloud). Con la pipeline normale queste due cose le fanno i Controlli automatici. Per le richieste di ricerca (video e canali YouTube) c'è un solo agente, il **Ricercatore**, che scrive un rapporto invece del codice.

## L'ufficio virtuale

L'**ufficio virtuale** è lo spazio dove gli agenti lavorano insieme.  
È gestito da un **orchestratore** (orchestrator.py) che:
- passa il turno a ogni agente nel ordine giusto
- dà a ogni agente i file e le informazioni che servono
- blocca il lavoro se un agente sbaglia formato o percorsi
- ripete il ciclo finché il codice non passa tutti i controlli (al massimo `max_cycles` giri a vuoto, poi la sessione si chiude come non approvata)

## Esempio passo passo: dai un ordine

1. Tu scrivi: "Aggiungi un bottone salva nella pagina profilo".
2. **Product Manager** legge la richiesta e scrive un task breve: obiettivo, file da toccare, 4 criteri di accettazione.
3. **Context Builder** cerca i file della pagina profilo e li passa al Developer.
4. **Developer** riceve: percorso reale del progetto, elenco file, contenuto dei file. Scrive il codice nel formato `FILE / SEARCH / REPLACE`.
5. **Controlli automatici** verificano: nessuna password nel codice, sintassi, stile, tipi, test del progetto e qualità del codice nuovo.
6. Se c'è un errore, l'orchestratore lo rimanda al Developer con il motivo e riprova.
7. **Pentest** prova ad attaccare il codice nuovo e **QA** legge tutto: modifiche, test, Sonar e rapporto del Pentest.
8. Se il QA approva, il **Publisher** toglie la richiesta di unione dallo stato di bozza e la sessione si chiude.
