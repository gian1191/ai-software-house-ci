# La fila aspetta se i servizi sono spenti

Se Docker, il database o FreeLLMAPI sono spenti, la casa non prova più l'ordine a ripetizione.
Aspetta, ricontrolla ogni 5-10 minuti e ti avvisa sul Mac una volta sola; quando tutto torna acceso
ti avvisa di nuovo e riparte da sola. Gli ordini non perdono tentativi.

Vale sia con la cartella degli ordini di adesso sia con quella nuova.
