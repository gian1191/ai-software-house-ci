---
name: remotion
description: Creare video in codice con Remotion (React): composizioni, frame, animazioni e rendering da riga di comando.
roles: [Developer_Agent]
---
Adattata da remotion-dev/skills.

- Un video Remotion è un componente React: ogni fotogramma è una funzione del numero di frame
- Leggi il frame con useCurrentFrame() e le proprietà del video con useVideoConfig() (fps, larghezza, altezza, durata)
- Anima con interpolate() e spring(); niente CSS transition né animazioni CSS, perché non seguono i frame
- Organizza il tempo con <Sequence> (inizio e durata) e unisci le scene con <Series>
- Registra ogni video come <Composition> con id, durata in frame, fps e dimensioni
- Immagini e video si caricano con <Img> e <OffthreadVideo> da staticFile(); i sottotitoli seguono i tempi delle parole
- Anteprima con npx remotion studio, rendering con npx remotion render <id> out.mp4
- Non sovrascrivere le modifiche fatte a mano dall'utente nel codice
