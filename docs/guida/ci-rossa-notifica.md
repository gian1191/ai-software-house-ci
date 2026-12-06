# «CI rossa»: la sessione legge da sola la notifica

Quando uno script sul Mac si ferma, manda una notifica che però taglia il testo. Se scrivi «CI rossa» a una sessione Claude, un hook (`tools/hooks/ci_rossa_notifica.py`) le passa in automatico gli ultimi esiti completi scritti dagli script in `~/.house-notify` (ultime 24 ore) e le ultime righe del loro log. Così non devi copiare nulla: la sessione vede l'errore intero e corregge. L'hook legge soltanto, non scrive e non usa la rete.
