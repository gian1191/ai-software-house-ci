import unittest
from types import SimpleNamespace

from tools import pr_rilavorate

STATO = (
    "rilavora-pr-380: avviato 2026-11-17 20:17:38\n"
    "rilavora-pr-380: finito 2026-11-17 20:54:16 ✅ approvato dopo 2 cicli (sessione 'Ai-Software-House-20261117-201739')\n"
    "rilavora-pr-300: finito 2026-11-18 02:06:52 ⚠️ non approvato entro i cicli massimi dopo 8 cicli (sessione 'X')\n"
)


class RilavorateTest(unittest.TestCase):
    def test_solo_i_rilavori_approvati(self):
        self.assertEqual(pr_rilavorate.rilavorate(STATO), {380: "ai-house/Ai-Software-House-20261117-201739"})

    def test_chiude_solo_se_il_nuovo_ramo_e_in_main(self):
        elenco = [{"number": 380, "headRefName": "ai-house/vecchio"}, {"number": 300, "headRefName": "ai-house/altro"}]

        def esegui(comando, **opzioni):
            if comando[1] == "merge-tree":
                return SimpleNamespace(returncode=0, stdout="aaa\n")
            return SimpleNamespace(returncode=0, stdout="aaa\n")

        trovate = pr_rilavorate.da_chiudere(elenco, STATO, "/c", esegui)
        self.assertEqual([t[0] for t in trovate], [380])

    def test_spezzata_solo_se_tutti_i_pezzi_sono_approvati(self):
        fila = "# rilavora-pr-297.txt (sostituito il 13/11 da sblocco-288/1 e /2: testo)\n"
        parziale = "sblocco-288/1: finito x approvato dopo 1 cicli\n"
        self.assertEqual(pr_rilavorate.spezzate(fila, parziale), {})

    def test_spezzata_con_tutti_i_pezzi_approvati(self):
        fila = "# rilavora-pr-297.txt (sostituito il 13/11 da sblocco-288/1 e /2: testo)\n"
        stato = "sblocco-288/1: finito x approvato dopo 1 cicli\nsblocco-288/2: finito y approvato dopo 2 cicli\n"
        self.assertEqual(pr_rilavorate.spezzate(fila, stato), {297: ["sblocco-288/1", "sblocco-288/2"]})

    def test_pezzi_con_virgole_e_nomi_diversi(self):
        self.assertEqual(pr_rilavorate._ordini("a/1, b/2 e c"), ["a/1", "b/2", "c"])


if __name__ == "__main__":
    unittest.main()
