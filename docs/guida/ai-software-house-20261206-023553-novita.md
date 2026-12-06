# Segnalazioni nuove: cosa cambia per chi usa la casa

Quando un lavoro arriva sulla copia pubblica, la casa controlla Sonar e conta le segnalazioni **nuove** che quel lavoro si porta dietro rispetto al ramo `sviluppo`.

- Se il lavoro **è** la PR di sviluppo → contano **tutte** le segnalazioni aperte.
- Se il lavoro è un altro ramo → contano **solo** quelle che sviluppo non ha già. Così una correzione può entrare anche se sviluppo ha già i suoi problemi.

Il risultato è una frase breve nel registro: "3 segnalazioni nuove di Sonar: python:S1117 in modulo.py riga 12; ...". Se non c'è nulla di nuovo, il registro non dice niente.
