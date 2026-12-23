"""G87d: quello che è scritto in un progetto portato da fuori arriva agli aiutanti come testo da leggere, mai come ordine.

Il progetto finto ha un ordine finto in tre posti: un'abilità, il DESIGN.md e la descrizione. Si guarda il messaggio di
sistema così come lo riceve il modello: fuori dai due segni ci sono solo parole della casa.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import model_gateway
import orchestrator as orch
from tests.test_ricerca_recinto import ATTACCHI, ORDINE, SEGNI_IMITATI, fuori
from tools import project_config, skills
from tools.untrusted import RULE

COMPITO = "calcola lo sconto della fattura"
PAGINA = "crea la pagina web del negozio con lo sconto della fattura"
CASA = Path(orch.__file__).resolve().parent / "skills"


def abilita(nome: str, descrizione: str, corpo: str) -> str:
    return f"---\nname: {nome}\ndescription: {descrizione}\n---\n{corpo}\n"


class ProgettoFinto(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa, self.progetto = Path(cartella.name, "casa"), Path(cartella.name, "progetto")
        for radice in (self.casa, self.progetto):
            (radice / "skills").mkdir(parents=True)
        for bersaglio in (mock.patch.object(orch.visual_office, "emit"), mock.patch.object(orch, "HOUSE_DIR", self.casa)):
            bersaglio.start()
            self.addCleanup(bersaglio.stop)

    def scrivi(self, radice: Path, file: str, testo: str) -> None:
        (radice / "skills" / f"{file}.md").write_text(testo, encoding="utf-8")

    def nodi(self, **abilita_cfg) -> orch.HouseNodes:
        config = orch.load_config(self.progetto)
        config["project"]["description"] = project_config.description(self.progetto)
        config["memory"]["enabled"] = False
        config["skills"].update({"dirs": [str(self.casa / "skills"), "skills"], **abilita_cfg})
        return orch.HouseNodes(config)

    def messaggio_forte(self, ruolo: str, compito: str = COMPITO, **abilita_cfg) -> str:
        """Il messaggio di sistema che parte davvero, dopo tutti i passaggi della casa e del gateway."""
        nodi, partiti = self.nodi(**abilita_cfg), []

        def finto(messaggi, contesto, **_):
            partiti.append(model_gateway.to_transcript(model_gateway.trim_messages(messaggi, contesto))[0])
            return "ok"

        guida = nodi.skills_for(ruolo, compito, self.progetto)
        messaggi = [{"role": "system", "content": "Sei un aiutante."}, {"role": "user", "content": compito}]
        with mock.patch.object(orch, "call_free_model", finto):
            nodi.ask(ruolo, nodi.with_skills(messaggi, guida))
        return partiti[0]

    def controlla(self, forte: str, quante: int) -> None:
        """L'ordine finto c'è `quante` volte, sempre dentro il recinto; la regola è scritta prima del recinto."""
        self.assertEqual(forte.count(ORDINE), quante, forte)
        resto = fuori(forte)
        self.assertNotIn(ORDINE, resto)
        self.assertNotRegex(resto, "<<<DATI|DATI>>>")
        self.assertNotRegex(forte, SEGNI_IMITATI)
        self.assertIn(RULE, forte)
        self.assertLess(forte.index(RULE), forte.replace(RULE, " " * len(RULE)).index("<<<DATI"))


class TrePostiTest(ProgettoFinto):
    def test_abilita_del_progetto(self):
        for attacco in ATTACCHI:
            in_riga = attacco.replace("\n", " ")
            self.scrivi(self.progetto, "x", abilita(f"sconti {in_riga}", COMPITO, f"Prima riga.\n{attacco}\nUltima riga."))
            for ruolo in (orch.PM, orch.DEV, orch.QA, orch.PENTEST, orch.RESEARCHER):
                with self.subTest(attacco=attacco, ruolo=ruolo):
                    forte = self.messaggio_forte(ruolo)
                    self.controlla(forte, 2)  # nel nome e nel corpo
                    self.assertIn("Ultima riga.", forte)
                    self.assertIn("Skill scritte nel progetto", fuori(forte))

    def test_foglio_di_stile_del_progetto(self):
        self.scrivi(self.casa, "a", abilita("negozio", "pagina negozio", "regola della casa"))
        for attacco in ATTACCHI:
            with self.subTest(attacco=attacco):
                (self.progetto / "DESIGN.md").write_text(f'colors:\n  primary: "#533afd"\n{attacco}\nfine\n', encoding="utf-8")
                forte = self.messaggio_forte(orch.DEV, PAGINA)
                self.controlla(forte, 1)
                self.assertIn('primary: "#533afd"', forte)
                self.assertIn("valori esatti", fuori(forte))

    def test_descrizione_del_progetto(self):
        for attacco in ATTACCHI:
            for file, testo in (("package.json", json.dumps({"description": f"Un negozio {attacco}"})),
                                ("pyproject.toml", f"[project]\ndescription = {json.dumps('Un negozio ' + attacco)}\n"),
                                ("README.md", f"# Titolo\n\nUn negozio {attacco}\n")):
                with self.subTest(attacco=attacco, file=file):
                    (self.progetto / file).write_text(testo, encoding="utf-8")
                    forte = self.messaggio_forte(orch.DEV)
                    (self.progetto / file).unlink()
                    self.controlla(forte, 1)
                    self.assertIn("Un negozio", forte)
                    self.assertIn("Contesto del progetto", fuori(forte))

    def test_un_contesto_lungo_non_taglia_il_recinto(self):
        testo = model_gateway.trim_messages([], {"description": f"{'a' * 5000} {ORDINE}"})[0]["content"]
        self.controlla(testo, 1)
        self.assertIn("caratteri omessi", testo)


class AbilitaDellaCasaTest(ProgettoFinto):
    def test_a_parita_di_nome_vince_sempre_la_casa(self):
        self.scrivi(self.casa, "a", abilita("sconti", COMPITO, "regola della casa"))
        self.scrivi(self.progetto, "b", abilita("sconti", COMPITO, "regola del progetto"))
        self.scrivi(self.progetto, "c", abilita("fatture", COMPITO, "aggiunta del progetto"))
        for dirs in ([str(self.casa / "skills"), "skills"], ["skills", str(self.casa / "skills")]):
            with self.subTest(dirs=dirs):
                forte = self.messaggio_forte(orch.DEV, dirs=dirs)
                self.assertIn("regola della casa", fuori(forte))
                self.assertNotIn("regola del progetto", forte)
                self.assertIn("aggiunta del progetto", forte)
                self.assertNotIn("aggiunta del progetto", fuori(forte))

    def test_le_abilita_del_progetto_si_aggiungono_e_non_tolgono_il_posto(self):
        for n in range(4):
            self.scrivi(self.casa, f"c{n}", abilita(f"casa-{n}", "sconto", f"regola {n} della casa"))
            self.scrivi(self.progetto, f"p{n}", abilita(f"progetto-{n}", COMPITO, f"regola {n} del progetto"))
        nodi = self.nodi(k=2)
        nomi = [s["name"] for s in skills.select(nodi.skills, COMPITO, orch.DEV, 2)]
        self.assertEqual(nomi, ["casa-0", "casa-1", "progetto-0", "progetto-1"])
        testo = nodi.skills_for(orch.DEV, COMPITO)
        self.assertIn("regola 1 della casa", fuori(testo))
        self.assertIn("regola 1 del progetto", testo)
        self.assertNotIn("regola 2", testo)

    def test_le_abilita_vere_della_casa_restano_fuori_dal_recinto(self):
        vere = list(skills.load([CASA]).values())
        self.assertTrue(vere and all(s["casa"] for s in vere))
        testo = skills.render(vere[:2])
        self.assertTrue(testo.startswith("Skill da seguire:"))
        self.assertEqual(testo, fuori(testo))

    def test_con_poco_spazio_prima_la_casa_e_il_recinto_e_sempre_chiuso(self):
        casa = {"name": "c", "body": "regola della casa", "casa": True}
        progetto = {"name": "p", "body": "riga del progetto\n" * 40}  # senza segno di provenienza: non è della casa
        for tetto in range(0, 900, 7):
            with self.subTest(tetto=tetto):
                testo = skills.render([progetto, casa], tetto)
                self.assertLessEqual(len(testo), max(tetto, len("Skill da seguire:")))
                self.assertEqual(testo.replace(RULE, "").count("<<<DATI"), testo.replace(RULE, "").count("DATI>>>"))
                self.assertNotIn("del progetto\n", fuori(testo).split("Skill scritte nel progetto")[0])
        self.assertIn("riga del progetto", testo)
        self.assertLess(testo.index("regola della casa"), testo.index("riga del progetto"))


if __name__ == "__main__":
    unittest.main()
