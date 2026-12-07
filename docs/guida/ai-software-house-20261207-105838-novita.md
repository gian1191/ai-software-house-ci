# Novità per chi usa la casa (2026-12-07)

È stato aggiunto un registro automatico per il "modo ombra". Quando un agente calcola quali test lanciare senza eseguirli, ora scrive una riga in un file di log (`runs/land-ombra.log`) che dice: "ombra: mirato 3 moduli [test_a,test_b,test_c]" oppure "ombra: suite intera (motivo)". Dopo che i test veri finiscono, viene aggiunta una seconda riga: "suite reale: VERDE in 12 s" o "suite reale: ROSSO in 540 s".

Per chi usa la casa non cambia nulla: i test girano come prima, le pubblicazioni non sono toccate. Il log serve solo a confrontare, a posteriori, cosa l'ombra aveva previsto con cosa è successo davvero.
