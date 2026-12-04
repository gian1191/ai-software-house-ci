---
name: multilingua-predisposto
description: Siti, landing page e app nascono predisposti al multilingua (i18n): testi fuori dal codice, lingua della pagina dichiarata, selettore di lingua, italiano predefinito e inglese pronto.
roles: [Developer_Agent, QA_Agent]
---
Regola della casa: ogni landing page, sito o app si consegna già predisposto a più lingue, anche se il cliente ne chiede una sola. Italiano predefinito, inglese incluso e un modo semplice per aggiungere le altre. Salta solo se il task dice espressamente "solo italiano" o "monolingua".

Pagina web (anche un solo index.html): **la predisposizione la aggiunge la casa a pagina finita** (chiavi sui testi, dizionario IT/EN, selettore): tu scrivi la pagina normalmente con i testi italiani nell'HTML e NON scrivere dizionario o selettore. Devi solo: dichiarare `<html lang="it">`, non incollare frasi da pezzi in JavaScript, non fissare larghezze sui pulsanti. Se vuoi farlo tu, ecco lo schema:
- `<html lang="it">` sempre presente; cambia con la lingua scelta.
- Ogni testo visibile ha una chiave: `<h1 data-i18n="hero.titolo">Testo italiano</h1>`. Il testo italiano resta nell'HTML (motori di ricerca e chi ha JavaScript spento).
- Un dizionario `const I18N = { it: {...}, en: {...} }` in uno `<script>` (o file `lang/it.json`, `lang/en.json`) con tutte le chiavi, e una funzione `setLang(codice)` che aggiorna testi, `lang` e `alt` delle immagini.
- Un selettore di lingua nell'intestazione (pulsanti IT / EN o menu), con la scelta salvata in `localStorage` (dentro try/catch) e la lingua del browser come partenza.
- Date, valute e numeri con `Intl.DateTimeFormat` e `Intl.NumberFormat`, mai scritti a mano. Nessuna frase costruita incollando pezzi.
- Layout che regge testi più lunghi del 40 per cento: niente larghezze fisse sui pulsanti, `min-width` invece di `width`, a capo permesso.
- `alt` delle immagini, `title` e `placeholder` entrano nel dizionario come il resto.

App (mobile, desktop, backend con testi per l'utente):
- Nessuna stringa per l'utente scritta nel codice: file di risorse della piattaforma (Android `strings.xml` con `values-it`, `values-en`; iOS `Localizable.strings` o String Catalog; Flutter `.arb` con `gen-l10n`; React/Vue `i18next` o `vue-i18n`; Python `gettext`).
- Lingua predefinita italiano, inglese incluso, scelta dal sistema con selettore nelle impostazioni.
- Formati e plurali dalla libreria della piattaforma, mai a mano.
- Una chiave per frase intera, con segnaposto nominati (`{nome}`), per tradurre senza toccare il codice.
