# Prove e sicurezza non possono calare

La casa non porta più in `main` una versione con meno prove o con problemi di sicurezza nuovi, nemmeno se si saltano
le prove. Per forzare serve un comando apposta, che avvisa e lascia traccia.
Se il controllo non è ancora arrivato, la casa lo richiede da sola.

**Niente buchi.** Prima di pubblicare, il Mac prova da sé i pezzi toccati e controlla riga per riga: se anche una sola
riga nuova o cambiata non è provata, non pubblica e dice quale. Anche il passaggio in main si ferma se Sonar trova una
riga nuova senza prova, e la nomina.
