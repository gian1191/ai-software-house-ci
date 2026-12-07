# Cosa cambia per chi usa la casa (PR 692)

Prima il controllo che cerca parole come «grep» o «fila.txt» guardava tutto il testo insieme, senza capire dove
finisce un comando e inizia il successivo. Da qui nascevano gli errori.

Ora c'è un pezzo nuovo che spezza un comando nelle sue parti, una per una, rispettando le virgolette e ignorando
i file di destinazione. Così ogni controllo lavora su un pezzo preciso invece che sul mucchio.

Per chi usa la casa non cambia niente di visibile: gli stessi comandi di prima, con meno falsi allarmi.
