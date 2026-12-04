---
name: video-generati
description: Regole per task che producono video con servizi a consumo: prova, budget, chiavi, verifica, pubblicazione e prompt.
roles: [Developer_Agent, QA_Agent]
---

1. Prima una prova su un clip breve e a bassa qualità
2. Tetto di spesa scritto nell'ordine e controllo prima di ogni generazione; ferma tutto al tetto
3. Le chiavi API solo in variabili d'ambiente o .env, mai nel codice né nei log
4. Dopo ogni generazione controlla l'uscita (durata, risoluzione con ffprobe, fotogrammi campione) e rigenera solo i segmenti sbagliati
5. Nessun upload o pubblicazione senza conferma esplicita dell'utente
6. Salva i prompt usati accanto ai file prodotti
