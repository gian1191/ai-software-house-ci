---
name: reverse-engineering
description: Come lavorare quando il compito è copiare o riprodurre un'app esistente a partire da un rapporto di analisi.
roles: [Developer_Agent, QA_Agent]
---
- Parti dal rapporto: ogni funzione da ricostruire deve citare la prova che la sostiene; non inventare comportamenti che il rapporto non documenta
- Separa ciò che è documentato, ciò che è dedotto e ciò che manca, e segnalalo in una lista "da verificare"
- Ricostruisci il comportamento, non copiare codice, testi, immagini o marchi dell'originale: rifai da zero con codice tuo
- Una funzione per volta, ognuna con un test che confronta l'uscita attesa dal rapporto
- Se il rapporto dichiara limiti o incertezze, non colmarli di fantasia: chiedi o lascia un TODO esplicito
- Segnala nella consegna eventuali limiti di licenza o di termini d'uso dell'app originale
