# Novità: invio del lavoro sulla copia pubblica per l'analisi Sonar

**Cosa cambia per chi usa la casa**

Quando la casa deve pubblicare un lavoro, prima fa un controllo di qualità su SonarCloud. Ora c'è un pezzo nuovo che **manda il lavoro su una copia pubblica del repository** (su GitHub) **solo per far girare l'analisi di Sonar**.

- Il lavoro non viene pubblicato davvero: va su un ramo temporaneo della copia, si apre una pull request e Sonar la analizza.
- Se l'invio funziona, il sistema riceve indietro l'identificativo del commit e il numero della pull request.
- Se l'invio non funziona (script irraggiungibile, timeout, risposta incompleta), la casa si ferma e ti dice esattamente perché (l'ultima riga di errore dello script).

**In pratica**: prima di unire in main, la casa fa un «giro di prova» su Sonar usando la copia pubblica. Se Sonar dà l'ok, si procede; altrimenti il lavoro torna al Developer con il motivo preciso.
