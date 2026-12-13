# Il foglietto `.gitattributes` non inganna i controlli

Scritto il 13 dicembre 2026 (ordine G15, sessione L217).

## In parole semplici

Prima di pubblicare un lavoro, la casa guarda le righe nuove una per una: stile, errori, dati personali, prove.
Per sapere quali sono le righe nuove lo chiede a git. Git però ha un foglietto di istruzioni, `.gitattributes`,
che anche un lavoro può scrivere. Con una riga lì dentro si poteva dire a git «questi file non sono testo,
non mostrarli» oppure «questo file non metterlo nella copia». I controlli allora guardavano una pagina bianca
e dicevano «tutto bene».

Adesso:

- i controlli chiedono a git di mostrare **sempre tutto come testo**, qualunque cosa dica il foglietto;
- la copia del lavoro su cui girano i controlli si fa in un modo che **non salta nessun file**, e subito dopo
  si conta: se manca un file, non si pubblica e si dice quale;
- un lavoro che **cambia il foglietto** viene fermato con una frase semplice: su quelle righe decide una persona.

## Come lo vedi

Non devi fare niente. Se un lavoro tocca il foglietto, nel risultato dei controlli leggi
«il lavoro cambia il foglietto .gitattributes … lo decide una persona, non pubblico».
