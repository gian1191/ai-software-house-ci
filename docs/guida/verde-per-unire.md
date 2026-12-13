# La regola per entrare in `sviluppo`

In `sviluppo` si entra con tre sì: il controllore, le prove mirate, il verde della copia pubblica; se `sviluppo` è rosso entra solo il lavoro che lo rimette verde.

## Perché

Il giro completo delle prove, più di cinquemila, gira solo sulla copia pubblica. È l'unico controllo che vede tutto. Il 7 dicembre 2026 `sviluppo` è rimasto rosso per sei ore senza che nessuno lo sapesse: i lavori entravano con controlli più piccoli e il giro completo non lo guardava nessuno.

Adesso la regola è una sola e vale per tutti, per la casa e per le sessioni di Claude. E non la ricorda una persona: la controlla un comando.

## Il comando

```
python -m tools.verde_per_unire <numero della richiesta>
```

Risponde con una parola: «sì» oppure «no». Con il «no» scrive anche il motivo, in una riga.

Dice «sì» solo se tutte queste cose sono vere:

1. sulla copia pubblica c'è un giro completo delle prove partito **dopo** l'ultima modifica della richiesta;
2. quel giro è finito ed è riuscito, prove e Sonar;
3. ogni riga nuova del lavoro è eseguita da almeno una prova;
4. nessuna riga vecchia ha perso la prova che la eseguiva.

Con i due sì che il comando non può dare (il controllore e le prove mirate) i sì in tutto sono cinque.

Nel dubbio risponde «no». Per esempio: il giro non c'è, è ancora in corso, è vecchio, è rosso, oppure GitHub non risponde.

## Cosa vedi

In ogni richiesta di unione c'è la riga «verde della copia pubblica: sì» con il link al giro. Il comando la stampa già pronta da copiare. Se manca, la richiesta non entra, e chi prova a unirla legge il perché.

## Cosa non fa

Non lancia il giro delle prove: quello parte dal Mac con `python -m tools.controlli_pubblici pr <ramo> sviluppo`. E non scrive niente, da nessuna parte: legge soltanto. Per questo funziona uguale dal Mac e dal cloud.

## Se `sviluppo` è già rosso

Entra solo il lavoro che lo rimette verde. Il comando lo riconosce da solo: guarda il giro fatto sul lavoro **già unito** a `sviluppo`. Se quel giro è verde, vuol dire che con quel lavoro `sviluppo` torna verde.
