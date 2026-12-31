# «CI rossa»: la sessione legge da sola la notifica

Quando uno script sul Mac si ferma, manda una notifica che però taglia il testo. Se scrivi «CI rossa» a una sessione Claude, un hook (`tools/hooks/ci_rossa_notifica.py`) le passa in automatico la parte finale degli esiti scritti dagli script in `~/.house-notify` (al massimo i 3 più recenti delle ultime 24 ore) e le ultime righe del loro log. Di solito così non devi copiare nulla. L'hook legge soltanto, non scrive e non usa la rete.
