import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import doc_giro_settimanale, pulizia_tutta, telegram_testi


def git(d, *argomenti):
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *argomenti], cwd=d, check=True, capture_output=True)


def commit(d, nome, file):
    p = Path(d, file); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(nome)
    for a in (("add", "."), ("commit", "-m", nome)):
        subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)


def repo(n_codice, n_con_doc=0):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-b", "main"], cwd=d, check=True, capture_output=True)
    for i in range(n_codice):
        commit(d, f"codice {i}", f"tools/m{i}.py")
    for i in range(n_con_doc):
        p = Path(d, "tools", f"d{i}.py"); p.parent.mkdir(exist_ok=True); p.write_text("x")
        Path(d, "docs", "architettura").mkdir(parents=True, exist_ok=True)
        Path(d, "docs", "architettura", f"{i}.md").write_text("x"); Path(d, "docs", "GUIDA_SEMPLICE.md").write_text(str(i))
        for a in (("add", "."), ("commit", "-m", f"con docs {i}")):
            subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)
    return Path(d)


class GiroTest(unittest.TestCase):
    def test_quattro_commit_senza_documenti_scrivono_il_file(self):
        d = repo(4)
        self.assertEqual(len(doc_giro_settimanale.giro(d)), 4)
        self.assertIn("4 lavori", (d / "runs" / "doc-in-ritardo.txt").read_text())

    def test_due_commit_non_scrivono(self):
        d = repo(2)
        doc_giro_settimanale.giro(d)
        self.assertFalse((d / "runs" / "doc-in-ritardo.txt").exists())

    def test_i_commit_con_documenti_non_contano_e_il_file_vecchio_sparisce(self):
        d = repo(1, n_con_doc=3)
        (d / "runs").mkdir(); (d / "runs" / "doc-in-ritardo.txt").write_text("vecchio")
        self.assertEqual(len(doc_giro_settimanale.giro(d)), 1)
        self.assertFalse((d / "runs" / "doc-in-ritardo.txt").exists())

    def test_un_unione_conta_una_volta_sola_con_tutti_i_suoi_file(self):
        """S24: il codice in un commit e le guide in un altro, nella stessa richiesta, sono un lavoro a posto."""
        d = repo(1)
        git(d, "checkout", "-q", "-b", "lavoro")
        for nome, file in (("codice", "tools/a.py"), ("codice", "tools/b.py"), ("tecnica", "docs/architettura/a.md"), ("semplice", "docs/guida/a.md")):
            commit(d, nome, file)
        git(d, "checkout", "-q", "main")
        git(d, "merge", "-q", "--no-ff", "-m", "Unisce la PR 1", "lavoro")
        self.assertEqual([t.split(" ", 1)[1] for t in doc_giro_settimanale.commit_senza_documenti(d)], ["codice 0"])

    def test_si_guarda_il_ramo_base_scaricato(self):
        d = repo(2)
        git(d, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        commit(d, "solo qui", "tools/qui.py")
        with mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            self.assertEqual(len(doc_giro_settimanale.commit_senza_documenti(d)), 2)
        with mock.patch.dict(os.environ, {"RAMO_BASE": "che-non-c-e"}):
            self.assertEqual(len(doc_giro_settimanale.commit_senza_documenti(d)), 3)


class CampanelloTest(unittest.TestCase):
    """Il campanello con un filo finto: suona una volta sola finché il numero non cresce."""

    def setUp(self):
        self.d, self.avvisi, self.parte = repo(4), [], True

    def avvisa(self, titolo, testo):
        self.avvisi.append((titolo, testo))
        return self.parte

    def passo(self, giorno):
        return doc_giro_settimanale.passo(self.d, giorno, self.avvisa)

    def test_suona_una_volta_e_poi_solo_se_il_numero_cresce(self):
        self.assertEqual(self.passo("20261223"), ["Guide: 4 lavori degli ultimi 7 giorni hanno cambiato il codice senza aggiornare le guide."])
        titolo, testo = self.avvisi[0]
        self.assertEqual(telegram_testi.semplifica(titolo, testo), (titolo, testo))  # arriva così com'è
        self.assertTrue(titolo.startswith("Serve te: "))
        self.assertEqual(len(testo.splitlines()), 2)
        for giorno in ("20261223", "20261224", "20261225"):
            self.assertEqual(self.passo(giorno), [])
        commit(self.d, "un altro", "tools/altro.py")
        self.assertEqual(self.passo("20261225"), [])  # una volta al giorno
        self.assertIn("5 lavori", self.passo("20261226")[0])
        self.assertEqual(len(self.avvisi), 2)

    def test_sotto_la_soglia_tace(self):
        self.d = repo(3)
        self.assertEqual(self.passo("20261223"), [])
        self.assertEqual(self.avvisi, [])

    def test_se_scende_e_poi_risale_suona_di_nuovo(self):
        with mock.patch.object(doc_giro_settimanale, "commit_senza_documenti", side_effect=[["a"] * 9, ["a"] * 5, ["a"] * 6]):
            self.assertEqual([len(self.passo(giorno)) for giorno in "abc"], [1, 0, 1])

    def test_una_pagina_che_nomina_un_file_sparito(self):
        self.d = repo(1)
        commit(self.d, "vedi `tools/sparito.py`", "docs/guida/a.md")
        self.assertEqual(self.passo("20261223"), ["Guide: le guide nominano 1 file che non esistono più."])
        self.assertIn("tools/sparito.py", (self.d / "runs" / "doc-non-allineata.txt").read_text(encoding="utf-8"))
        self.assertEqual(self.passo("20261224"), [])
        commit(self.d, "vedi tools/m0.py", "docs/guida/a.md")
        self.assertEqual(self.passo("20261225"), [])
        self.assertFalse((self.d / "runs" / "doc-non-allineata.txt").exists())

    def test_un_avviso_che_non_parte_si_riprova_il_giorno_dopo(self):
        self.parte = False
        self.assertIn("riprovo domani", self.passo("20261223")[0])
        self.assertEqual(self.passo("20261223"), [])
        self.parte = True
        self.assertEqual(self.passo("20261224"), ["Guide: 4 lavori degli ultimi 7 giorni hanno cambiato il codice senza aggiornare le guide."])
        self.assertEqual(self.passo("20261225"), [])

    def test_memoria_rovinata_vale_come_vuota(self):
        (self.d / "runs").mkdir()
        for testo in ("{", "[]", '{"giorno": "ieri", "lavori": "tanti"}'):
            (self.d / "runs" / "doc-campanello.json").write_text(testo, encoding="utf-8")
            self.assertEqual(len(self.passo("20261223")), 1, testo)

    def test_se_git_non_risponde_nessun_foglio_viene_toccato(self):
        (self.d / "runs").mkdir()
        foglio = self.d / "runs" / "doc-in-ritardo.txt"
        foglio.write_text("di ieri", encoding="utf-8")
        with mock.patch.object(doc_giro_settimanale, "riferimento", return_value="non-esiste"), self.assertRaises(RuntimeError):
            self.passo("20261223")
        self.assertEqual(foglio.read_text(encoding="utf-8"), "di ieri")
        self.assertFalse((self.d / "runs" / "doc-campanello.json").exists())

    def test_la_pulizia_della_casa_lo_lancia_davvero(self):
        self.assertIn("guide aggiornate", dict(pulizia_tutta.FASI))
        fase = dict(pulizia_tutta.FASI)["guide aggiornate"]
        with mock.patch.object(doc_giro_settimanale.notifica_esito, "manda", self.avvisa):
            self.assertEqual(fase(self.d, "20261223", False, None), [])
            self.assertEqual(self.avvisi, [])
            self.assertEqual(len(fase(self.d, "20261223", True, None)), 1)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("senza aggiornare le guide", (self.d / "runs" / "pulizia-automatica.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
