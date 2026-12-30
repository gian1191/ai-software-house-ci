import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import sessioni_superate as sup


def _s(nome, status, last, task="ordine uno"):
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


def _scrivi_ordine(runs, nome, *testi):
    """events.jsonl come lo scrive la casa: il testo intero dell'ordine sta nel dettaglio di session_start."""
    (runs / nome).mkdir(exist_ok=True)
    righe = [json.dumps({"phase": "session_start", "session": nome, "detail": t}, ensure_ascii=False) for t in testi]
    (runs / nome / "events.jsonl").write_text("\n".join(righe) + "\n", encoding="utf-8")


def _con_ordini(prova, **testi):
    tmp = tempfile.TemporaryDirectory()
    prova.addCleanup(tmp.cleanup)
    for nome, testo in testi.items():
        _scrivi_ordine(Path(tmp.name), nome, testo)
    return Path(tmp.name)


def _git(codice, uscita):
    def esegui(comando, **_):
        esegui.chiamato = comando
        return SimpleNamespace(returncode=codice, stdout=uscita)

    return esegui


class TestInMainGit(unittest.TestCase):
    def test_nessun_commit_proprio_e_in_main(self):
        self.assertTrue(sup.in_main_git("s1", esegui=_git(0, "- aaa\n- bbb\n")))
        self.assertTrue(sup.in_main_git("s1", esegui=_git(0, "")))

    def test_un_commit_non_in_main_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git(0, "- aaa\n+ bbb\n")))

    def test_errore_di_git_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=_git(128, "")))

    def _squash(self, sha_pr, codice_gh=0, json_gh=None):
        import json as _json

        def esegui(comando, **_):
            if comando[:2] == ["git", "cherry"]:
                return SimpleNamespace(returncode=0, stdout="+ aaa\n+ bbb\n")
            if comando[:2] == ["git", "rev-parse"]:
                return SimpleNamespace(returncode=0, stdout="abc123\n")
            return SimpleNamespace(returncode=codice_gh, stdout=json_gh if json_gh is not None else _json.dumps([{"headRefOid": sha_pr}]))

        return esegui

    def test_pr_unita_in_squash_con_lo_stesso_ramo_e_in_main(self):
        self.assertTrue(sup.in_main_git("s1", esegui=self._squash("abc123")))

    def test_pr_unita_ma_ramo_andato_avanti_dopo_vuol_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("altro")))

    def test_errori_di_github_vogliono_dire_no(self):
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("abc123", codice_gh=1)))
        self.assertFalse(sup.in_main_git("s1", esegui=self._squash("abc123", json_gh="non json")))

    def test_usa_il_ramo_della_casa(self):
        esegui = _git(0, "")
        sup.in_main_git("s1", esegui=esegui)
        self.assertEqual(esegui.chiamato, ["git", "cherry", "origin/main", "ai-house/s1"])


class TestStatiVivi(unittest.TestCase):
    def _con_stato(self, stato):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runs = Path(tmp.name)
        (runs / "a").mkdir()
        (runs / "a" / "stato-sessione.json").write_text(json.dumps({"stato": stato, "storico": []}), encoding="utf-8")
        return runs

    def test_da_rifare_in_corso_e_spezzata_non_sono_superate(self):
        for stato in ("da rifare", "in corso", "spezzata"):
            runs = self._con_stato(stato)
            voci = sup.superate([_s("a", "non approvata", 1)], lambda n: True, runs_dir=runs)
            self.assertEqual(voci, [], stato)

    def test_non_approvata_senza_ripresa_si_puo_togliere(self):
        runs = self._con_stato("non approvata")
        voci = sup.superate([_s("a", "non approvata", 1)], lambda n: True, runs_dir=runs)
        self.assertEqual(len(voci), 1)

    def test_anche_il_gruppo_dello_stesso_ordine_rispetta_lo_stato(self):
        runs = self._con_stato("da rifare")
        for nome in ("a", "b"):
            _scrivi_ordine(runs, nome, "ordine uno. Tutto il testo")
        sommari = [_s("a", "non approvata", 1), _s("b", "approvata", 2)]
        self.assertEqual(sup.superate(sommari, lambda n: False, runs_dir=runs), [])


class TestStessoOrdineDavvero(unittest.TestCase):
    """B90: la prima frase non basta; conta il file dell'ordine o il testo intero."""

    DUE = (_s("a", "approvata", 1), _s("b", "approvata", 2))

    def nomi(self, runs, sommari=DUE):
        return sorted(v["session"] for v in sup.superate(list(sommari), lambda n: False, runs_dir=runs))

    def test_stessa_prima_frase_ma_testo_diverso(self):
        self.assertEqual(self.nomi(_con_ordini(self, a="ordine uno. Fai la porta", b="ordine uno. Fai la finestra")), [])

    def test_stesso_testo_intero(self):
        self.assertEqual(self.nomi(_con_ordini(self, a="ordine uno. Fai la porta", b="ordine uno.\nFai la  porta")), ["a"])

    def test_stesso_file_d_ordine_anche_se_il_testo_e_stato_ritoccato(self):
        runs = _con_ordini(self, a="ordine uno. Fai la porta", b="ordine uno. Fai la porta rossa")
        (runs / "ordini-casa").mkdir()
        (runs / "ordini-casa" / "fila-porta.log").write_text("🧵 Sessione: a\n🧵 Sessione: b\n", encoding="utf-8")
        self.assertEqual(self.nomi(runs), ["a"])

    def test_un_terzo_ordine_simile_non_nasconde_la_coppia_vera(self):
        runs = _con_ordini(self, a="ordine uno. Porta", b="ordine uno. Porta", c="ordine uno. Finestra")
        self.assertEqual(self.nomi(runs, (*self.DUE, _s("c", "approvata", 3))), ["a"])

    def test_il_rifacimento_porta_il_testo_dell_ordine_di_prima(self):
        runs = _con_ordini(self, a="ordine uno. Porta", b="rifai\nORDINE ORIGINALE:\nordine uno. Porta")
        self.assertEqual(self.nomi(runs), ["a"])

    def test_nel_dubbio_restano_tutte_e_due(self):
        self.assertEqual(sup.superate(list(self.DUE), lambda n: False), [])  # senza la cartella delle sessioni
        self.assertEqual(self.nomi(_con_ordini(self, a="ordine uno. Porta")), [])  # di «b» non si sa niente
        lungo = "ordine uno. Porta\n" + sup.TAGLIATO
        self.assertEqual(self.nomi(_con_ordini(self, a=lungo, b=lungo)), [])  # testo tagliato: non è intero
        rotto = _con_ordini(self, a="ordine uno. Porta", b="ordine uno. Porta")
        (rotto / "b" / "events.jsonl").write_text('{"phase": "session_start", rotta\n', encoding="utf-8")
        self.assertEqual(self.nomi(rotto), [])

    def test_ripresa_senza_testo_e_altri_eventi_non_contano(self):
        runs = _con_ordini(self, a="ordine uno. Porta", b="ordine uno. Porta")
        with (runs / "a" / "events.jsonl").open("a", encoding="utf-8") as f:
            f.write('{"phase": "say", "text": "ciao"}\n{"phase": "session_start", "resumed": true}\n')
        self.assertEqual(self.nomi(runs), ["a"])

    def test_il_segno_di_taglio_e_quello_che_scrive_la_casa(self):
        from tools import visual_office
        self.assertIn(sup.TAGLIATO, Path(visual_office.__file__).read_text(encoding="utf-8"))


class TestSuperate(unittest.TestCase):
    def test_stesso_ordine_con_approvata_piu_nuova(self):
        runs = _con_ordini(self, a="ordine uno. Tutto il testo", b="ordine uno. Tutto il testo")
        voci = sup.superate([_s("a", "non approvata", 1), _s("b", "approvata", 2)], lambda n: False, runs_dir=runs)
        self.assertEqual([v["session"] for v in voci], ["a"])

    def test_codice_gia_in_main(self):
        voci = sup.superate([_s("a", "non approvata", 1, "ordine uno")], lambda n: n == "a")
        self.assertEqual(len(voci), 1)
        self.assertIn("già in main", voci[0]["motivo"])

    def test_ordine_sostituito(self):
        voci = sup.superate([_s("a", "non approvata", 1)], lambda n: False, sostituite={"a"})
        self.assertIn("sostituito", voci[0]["motivo"])

    def test_lavoro_utile_resta(self):
        self.assertEqual(sup.superate([_s("a", "non approvata", 1)], lambda n: False), [])

    def test_mai_in_corso_ne_approvata(self):
        sommari = [_s("a", "in corso", 1, "x"), _s("b", "approvata", 2, "y")]
        self.assertEqual(sup.superate(sommari, lambda n: True, sostituite={"a", "b"}), [])

    def test_gia_chiusa_non_si_rielenca(self):
        self.assertEqual(sup.superate([_s("a", "chiusa", 1)], lambda n: True), [])


if __name__ == "__main__":
    unittest.main()
