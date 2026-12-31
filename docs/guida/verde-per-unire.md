# La regola per entrare in `sviluppo`

In `sviluppo` si entra con tre sì: il controllore, le prove mirate, il verde della copia pubblica; se `sviluppo` è rosso entra solo il lavoro che lo rimette verde.

## Perché

Il giro completo delle prove, più di cinquemila, si fa sulla copia pubblica: è il controllo che vede tutto. Il 7 dicembre 2026 `sviluppo` è rimasto rosso per sei ore senza che nessuno lo sapesse: i lavori entravano con controlli più piccoli e il giro completo non lo guardava nessuno.

Adesso la regola è una sola e vale per tutti, per la casa e per le sessioni di Claude. E non la ricorda una persona: la controlla un comando. (Il programmino che unisce da solo, O37, non lancia questo comando: fa controlli suoi.)

## Il comando

```
python -m tools.verde_per_unire <numero della richiesta>
```

Risponde con una parola: «sì» oppure «no». Con il «no» scrive anche il motivo, in una riga.

Dice «sì» solo se tutte queste cose sono vere:

1. sulla copia pubblica c'è un giro completo delle prove partito **dopo** l'ultima modifica della richiesta e **dopo** l'ultimo cambio di `sviluppo`;
2. quel giro è finito ed è riuscito, prove e Sonar, senza problemi nuovi su Sonar;
3. quel giro ha provato **proprio i file della richiesta**, con lo stesso contenuto (non basta l'orario);
4. ogni riga nuova del lavoro è eseguita da almeno una prova;
5. nessuna riga vecchia ha perso la prova che la eseguiva.

Questi cinque punti fanno insieme il terzo sì. Gli altri due, il controllore e le prove mirate, il comando non li può dare.

Nel dubbio risponde «no». Per esempio: il giro non c'è, è ancora in corso, è vecchio, è rosso, oppure GitHub non risponde.

Tre «no» nuovi, dal 21 dicembre 2026 (ordine G35):

- «no: sviluppo è cambiato dopo il giro, rilancia il giro». Il giro ha provato il lavoro insieme a un `sviluppo` che non c'è più. Si rilancia il giro. Un commit di `sviluppo` che non cambia nessun file (per esempio «Unisce main in sviluppo» senza novità) non conta.
- «no: il giro ha provato file diversi da quelli della richiesta». Per esempio una modifica scritta prima del giro ma mandata su GitHub dopo: l'orario torna, ma il giro non l'ha mai vista. Si rilancia il giro.
- «no: il giro pubblico non contiene nessun file di questa richiesta». I file del lavoro non vanno nella copia pubblica (non sono nell'elenco `tools/produzione_manifesto.txt`): il giro verde non ha provato niente di questo lavoro. Se invece solo alcuni file restano fuori, il comando dice «sì» e aggiunge la riga «non provati dal giro pubblico: …».

Se il lavoro aggiunge soltanto prove nuove (file nuovi sotto `tests/`), il punto 5 si salta e il comando lo dice: lì nessuna riga vecchia può perdere la prova.

## Cosa vedi

In ogni richiesta di unione va la riga «verde della copia pubblica: sì» con il link al giro. Il comando la stampa già pronta da copiare. La ricetta di unione della casa comincia proprio da questo comando: con un «no» non unisce, e il comando dice il perché.

## Cosa non fa

Non lancia il giro delle prove: quello parte dal Mac o da Oracle con `python -m tools.controlli_pubblici pr <ramo> sviluppo`. Non scrive niente su GitHub: lì legge soltanto. Sul computer invece aggiorna i riferimenti `origin/…` e apre due cartelle provvisorie per misurare le righe, che poi toglie da solo, anche se lo fermi a metà. Se si spegne di colpo e ne resta traccia, `git worktree prune` la pulisce. La misura delle righe dura circa un minuto. Funziona uguale dal Mac e dal cloud.

## Se `sviluppo` è già rosso

Entra solo il lavoro che lo rimette verde. Il comando non ha una regola a parte per questo: il giro che guarda è fatto sul lavoro **già unito** a `sviluppo`. Se quel giro è verde, vuol dire che con quel lavoro `sviluppo` torna verde.

## Aggiornamento del 23/12: verde prima di chiedere di entrare
- Il controllo di qualità Sonar si guarda già prima che un lavoro entri. Esempio: un problema nuovo lo ferma (1000).
- Prima di chiedere di entrare si può provare il lavoro anche come lo proverà la pubblicazione, con `python -m tools.sonar_copertura righe <base>`. Esempio: una prova che fallirebbe solo lì si vede prima (1016).
