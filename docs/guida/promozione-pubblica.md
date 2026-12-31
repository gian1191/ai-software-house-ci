# Novità: la pubblicazione può farsi controllare dal repo copia pubblico

I minuti gratuiti dei controlli sul repository privato sono finiti. C'è un interruttore, spento di suo: da acceso, prima di scrivere in `main` la casa manda il codice nuovo (ripulito dai dati personali e ricontrollato) al repository copia pubblico, aspetta che lì prove e Sonar siano verdi, e solo allora pubblica. Se qualcosa non torna, `main` resta com'è.

Per usarlo una volta: `python -m tools.promuovi --pubblica --verifica-pubblica`. Per lasciarlo acceso: scrivere `1` in `runs/promozione-pubblica.txt`.

Quello che finisce nel repository pubblico lo può leggere chiunque: il controllo dei dati personali riconosce solo ciò che conosce.

## Se in `main` resta aperta una segnalazione di sicurezza

Sonar è il controllore esterno che rilegge tutto il codice. Prima la casa guardava solo i problemi nuovi: uno già presente in `main` poteva restare lì senza che nessuno lo dicesse. Ora la casa guarda `main` a ogni giro. Se c'è una segnalazione di sicurezza aperta ti arriva un avviso su Mac e Telegram, con il nome del file e la regola. L'avviso arriva una volta sola per ogni segnalazione. Da te: niente, serve un ordine che la chiuda.

Per vedere l'elenco quando vuoi: `python -m tools.sonar_conteggio sicurezza`.

## Le prove sul Mac partono insieme a quelle di GitHub

Vale con i controlli sulla copia pubblica accesi. Prima il Mac aspettava che GitHub finisse, e solo dopo faceva le sue prove. Ora le fa intanto. In `main` si entra solo se tutti e due dicono verde: nessun controllo è stato tolto.

Se GitHub ha già detto rosso, il Mac non parte. Se il Mac trova un errore, `main` resta com'è. Se cambia anche un solo file, le prove si rifanno.

Il Mac tiene a mente il suo verde solo finché quel giro è acceso. Non lo scrive da nessuna parte, così nessuno può scriverne uno finto. Da te: niente.

Se il Mac finisce prima, aspetta GitHub fino a 30 minuti. Prima aspettava solo 10 minuti, e a volte rifaceva tutto da capo per un minuto di ritardo. Se GitHub dice rosso, smette subito di aspettare.

## Meno attese prima di `main`

- **Si parte subito.** Prima la casa faceva un giro a vuoto di circa 11 minuti a ogni pubblicazione. Ora, con i controlli sulla copia pubblica accesi, parte nello stesso giro.
- **Le prove sul Mac vanno più veloci.** Prima giravano piano apposta, sui processori lenti del Mac. Ora no: nella misura del 31 dicembre lo stesso gruppo di prove è passato da 6,9 a 2,2 minuti. Le prove sono le stesse, e se il Mac è molto occupato aspettano come prima. Mentre girano, il Mac può andare un po' più lento per te.
- **Un errore uguale non si rifà all'infinito.** Se una prova cade, al giro dopo la casa riprova prima solo i file di prove caduti. Se adesso passano, rifà tutte le prove scelte. Se cade ancora, si ferma e te lo dice. Riparte da sola quando il codice cambia.

Se pensi che l'errore fosse un caso, puoi riprovare tu. Incolla nel Terminale del Mac:

`cd ~/Ai-Software-House && .venv/bin/python -m tools.promuovi --pubblica`

Rifà da capo le prove della pubblicazione (quelle scelte per i file cambiati) e tutti i controlli. In `main` si entra solo se è tutto verde.
