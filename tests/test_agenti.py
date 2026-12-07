import io
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import agenti, skills


RADICE = Path(__file__).resolve().parent.parent


def foglio(cartella: Path, nome: str, **campi) -> None:
    base = {"name": nome, "description": "Fa una cosa.", "modello": "claude-sonnet-5-5",
            "sforzo": "medio", "ruolo": "Developer_Agent", "sale_a": "Titolare"}
    base.update(campi)
    righe = [f"{k}: {v}" for k, v in base.items() if v is not None]
    (cartella / f"{nome}.md").write_text("---\n" + "\n".join(righe) + "\n---\nCorpo.\n", encoding="utf-8")


class RegistroVero(unittest.TestCase):
    def test_i_fogli_vanno_in_main_e_nel_progetto_pubblico(self):
        # senza questa riga le prove sui fogli veri restano rosse nel pubblico e main resta senza agenti
        manifesto = (RADICE / "tools" / "produzione_manifesto.txt").read_text(encoding="utf-8")
        self.assertIn("agenti/", manifesto.splitlines())

    def test_nove_fogli_si_caricano_e_controlla_non_trova_niente(self):
        reg = agenti.carica(RADICE / "agenti")
        self.assertEqual(sorted(reg), sorted(
            ["scrivano", "costruttore", "artigiano", "ingegnere", "investigatore",
             "fabbro", "architetto", "controllore", "custode"]))
        self.assertEqual(agenti.controlla(reg), [])

    def test_elenco_stampa_una_riga_per_agente(self):
        out = io.StringIO()
        with redirect_stdout(out):
            codice = agenti.main(["elenco"])
        self.assertEqual(codice, 0)
        self.assertEqual(len(out.getvalue().strip().splitlines()), 10)  # intestazione + nove
        self.assertIn("costruttore", out.getvalue())


class RegistroFinto(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cartella = Path(self._tmp.name)

    def test_foglio_senza_modello_nomina_l_agente(self):
        foglio(self.cartella, "prova", modello=None)
        frasi = agenti.controlla(agenti.carica(self.cartella))
        self.assertEqual(len(frasi), 1)
        self.assertIn("prova", frasi[0])
        self.assertIn("modello", frasi[0])

    def test_sale_a_che_non_esiste(self):
        foglio(self.cartella, "uno", sale_a="fantasma")
        frasi = agenti.controlla(agenti.carica(self.cartella))
        self.assertTrue(any("fantasma" in f and "non esiste" in f for f in frasi))

    def test_due_agenti_che_si_passano_il_lavoro_girano_in_tondo(self):
        foglio(self.cartella, "uno", sale_a="due")
        foglio(self.cartella, "due", sale_a="uno")
        frasi = agenti.controlla(agenti.carica(self.cartella))
        self.assertEqual(len(frasi), 1)
        self.assertIn("gira in tondo", frasi[0])

    def test_sforzo_sbagliato(self):
        foglio(self.cartella, "uno", sforzo="enorme")
        self.assertTrue(any("sforzo" in f for f in agenti.controlla(agenti.carica(self.cartella))))

    def test_un_foglio_in_piu_compare_nell_elenco_senza_cambiare_codice(self):
        foglio(self.cartella, "uno")
        self.assertNotIn("nuovo", agenti.carica(self.cartella))
        foglio(self.cartella, "nuovo")
        self.assertIn("nuovo", agenti.carica(self.cartella))
        out = io.StringIO()
        with redirect_stdout(out):
            agenti.main(["elenco"], cartella=self.cartella)
        self.assertIn("nuovo", out.getvalue())

    def test_cartella_che_non_c_e(self):
        self.assertEqual(agenti.carica(self.cartella / "niente"), {})


def abilita_finta(nome: str, roles: list[str] | None) -> dict:
    return {"name": nome, "description": "d", "roles": roles or [], "body": "", "hash": nome, "path": nome}


class Abilita(unittest.TestCase):
    def test_agente_riceve_le_abilita_del_suo_ruolo_e_quelle_senza_ruolo(self):
        lista = [abilita_finta("a", ["QA_Agent"]), abilita_finta("b", None), abilita_finta("c", ["Developer_Agent"])]
        self.assertEqual(agenti.abilita_di({"ruolo": "QA_Agent"}, lista), ["a", "b"])

    def test_agente_senza_ruolo_riceve_solo_quelle_senza_ruolo(self):
        lista = [abilita_finta("a", ["QA_Agent"]), abilita_finta("b", None)]
        self.assertEqual(agenti.abilita_di({"ruolo": ""}, lista), ["b"])

    def test_ruolo_scritto_corto(self):
        self.assertEqual(agenti.abilita_di({"ruolo": "QA_Agent"}, [abilita_finta("a", ["QA"])]), ["a"])

    def test_abilita_con_ruolo_inventato_e_orfana(self):
        reg = {"x": {"ruolo": "QA_Agent"}}
        lista = [abilita_finta("ok", ["QA_Agent"]), abilita_finta("libera", None),
                 abilita_finta("persa", ["Ruolo_Inventato"])]
        self.assertEqual(agenti.orfane(reg, lista), ["persa"])

    def test_sulle_abilita_vere_nessuna_orfana(self):
        reg = agenti.carica(RADICE / "agenti")
        lista = list(skills.load([RADICE / "skills"]).values())
        self.assertGreater(len(lista), 30)
        self.assertEqual(agenti.orfane(reg, lista), [])

    def test_comando_abilita_stampa_una_riga_per_agente(self):
        out = io.StringIO()
        with redirect_stdout(out):
            codice = agenti.main(["abilita"])
        self.assertEqual(codice, 0)
        self.assertIn("costruttore: ", out.getvalue())
        self.assertIn("test-prima", out.getvalue())


class ElencoSulFoglio(unittest.TestCase):
    def test_abilita_scritte_sul_foglio_battono_il_ruolo(self):
        lista = [abilita_finta("a", ["QA_Agent"]), abilita_finta("b", None), abilita_finta("c", ["Developer_Agent"])]
        agente = {"name": "x", "ruolo": "Developer_Agent", "abilita": ["b", "a"]}
        self.assertEqual(agenti.abilita_di(agente, lista), ["b", "a"])

    def test_abilita_scritta_come_testo_semplice(self):
        lista = [abilita_finta("a", None), abilita_finta("b", None)]
        self.assertEqual(agenti.abilita_di({"name": "x", "abilita": "b"}, lista), ["b"])

    def test_abilita_che_nomina_l_agente_arriva_senza_toccare_il_suo_foglio(self):
        extra = {**abilita_finta("nuova", ["Altro"]), "agenti": ["fabbro"]}
        lista = [abilita_finta("a", None), extra]
        fabbro = {"name": "fabbro", "abilita": ["a"]}
        self.assertEqual(agenti.abilita_di(fabbro, lista), ["a", "nuova"])
        self.assertEqual(agenti.abilita_di({"name": "altro", "abilita": ["a"]}, lista), ["a"])

    def test_nessun_doppione(self):
        extra = {**abilita_finta("a", None), "agenti": ["fabbro"]}
        self.assertEqual(agenti.abilita_di({"name": "fabbro", "abilita": ["a"]}, [extra]), ["a"])

    def test_senza_abilita_resta_la_regola_per_ruolo(self):
        lista = [abilita_finta("a", ["QA_Agent"]), abilita_finta("c", ["Developer_Agent"])]
        self.assertEqual(agenti.abilita_di({"name": "x", "ruolo": "QA_Agent"}, lista), ["a"])

    def test_campo_agenti_letto_dal_file_dell_abilita(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "nuova.md").write_text(
                "---\nname: nuova\ndescription: Una prova.\nagenti: [fabbro]\n---\nTesto\n", encoding="utf-8")
            lista = list(skills.load([Path(d)]).values())
            self.assertEqual(agenti.abilita_di({"name": "fabbro"}, lista), ["nuova"])

    def test_nome_di_abilita_che_non_esiste_produce_una_frase(self):
        reg = {"x": {"name": "x", "description": "d", "modello": "m", "sforzo": "medio", "sale_a": "Titolare",
                     "abilita": ["inventata"]}}
        frasi = agenti.controlla(reg, [abilita_finta("a", None)])
        self.assertTrue(any("inventata" in f and "x" in f for f in frasi))

    def test_abilita_che_nomina_un_agente_che_non_esiste_produce_una_frase(self):
        reg = {"x": {"name": "x", "description": "d", "modello": "m", "sforzo": "medio", "sale_a": "Titolare"}}
        extra = {**abilita_finta("strana", None), "agenti": ["fantasma"]}
        frasi = agenti.controlla(reg, [extra])
        self.assertTrue(any("strana" in f and "fantasma" in f for f in frasi))

    def test_sui_fogli_veri(self):
        reg = agenti.carica(RADICE / "agenti")
        lista = list(skills.load([RADICE / "skills"]).values())
        self.assertEqual(agenti.controlla(reg, lista), [])
        ricevute = {n: agenti.abilita_di(a, lista) for n, a in reg.items()}
        self.assertEqual(ricevute["fabbro"], ["hook-di-sicurezza", "sicurezza-web", "pentest-hacker", "test-prima"])
        self.assertEqual(ricevute["investigatore"], ["debugging-sistematico", "reverse-engineering"])

    def test_foglio_claude_elenca_le_abilita_prima_dell_ultima_frase(self):
        agente = {"name": "p", "description": "d", "modello": "claude-opus-5-5", "sforzo": "alto", "corpo": "Corpo."}
        testo = agenti.foglio_claude(agente, ["uno", "due"])
        riga = "Prima di cominciare leggi queste abilità: skills/uno.md, skills/due.md"
        self.assertIn(riga, testo)
        self.assertLess(testo.index(riga), testo.index("Segui l'ordine alla lettera"))
        self.assertNotIn("Prima di cominciare", agenti.foglio_claude(agente))


class FogliPerClaude(unittest.TestCase):
    AGENTE = {"name": "prova", "description": "Fa una prova.", "modello": "claude-opus-5-5",
              "sforzo": "alto", "corpo": "Fa la prova."}

    def test_foglio_claude_ha_modello_e_sforzo_tradotto(self):
        testo = agenti.foglio_claude(self.AGENTE)
        self.assertIn("model: claude-opus-5-5", testo)
        self.assertIn("effort: high", testo)
        self.assertIn("Segui l'ordine alla lettera", testo)
        for it, en in (("basso", "low"), ("medio", "medium")):
            self.assertIn(f"effort: {en}", agenti.foglio_claude({**self.AGENTE, "sforzo": it}))

    def test_descrizione_con_due_punti_si_legge_come_yaml_vero(self):
        import yaml
        agente = {**self.AGENTE, "description": "I lucchetti: sicurezza, guardiani"}
        testo = agenti.foglio_claude(agente)
        meta = yaml.safe_load(testo.split("---")[1])
        self.assertEqual(meta["description"], "I lucchetti: sicurezza, guardiani")

    def test_fogli_veri_si_leggono_come_yaml_vero(self):
        import yaml
        reg = agenti.carica(RADICE / "agenti")
        for nome in reg:
            testo = (RADICE / ".claude" / "agents" / f"{nome}.md").read_text(encoding="utf-8")
            meta = yaml.safe_load(testo.split("---")[1])
            self.assertEqual(meta["name"], nome)
            self.assertEqual(meta["description"], reg[nome]["description"])

    def test_scrivi_crea_un_file_per_agente_e_lascia_intatto_l_estraneo(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            (cartella / "estraneo.md").write_text("mio", encoding="utf-8")
            reg = {"uno": {**self.AGENTE, "name": "uno"}, "due": {**self.AGENTE, "name": "due"}}
            agenti.scrivi(reg, cartella)
            self.assertEqual(sorted(p.name for p in cartella.iterdir()), ["due.md", "estraneo.md", "uno.md"])
            self.assertEqual((cartella / "estraneo.md").read_text(encoding="utf-8"), "mio")

    def test_comando_scrivi_non_scrive_se_il_registro_e_rotto(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as o:
            foglio(Path(d), "rotto", modello=None)
            with redirect_stdout(io.StringIO()):
                codice = agenti.main(["scrivi"], cartella=Path(d), cartella_claude=Path(o))
            self.assertEqual(codice, 1)
            self.assertEqual(list(Path(o).iterdir()), [])

    def test_fogli_veri_uguali_a_quelli_che_il_comando_produrrebbe(self):
        reg = agenti.carica(RADICE / "agenti")
        lista = list(skills.load([RADICE / "skills"]).values())
        for nome, agente in reg.items():
            percorso = RADICE / ".claude" / "agents" / f"{nome}.md"
            self.assertTrue(percorso.exists(), f"manca {percorso.name}: lancia python -m tools.agenti scrivi")
            atteso = agenti.foglio_claude({**agente, "name": nome}, agenti.abilita_di({**agente, "name": nome}, lista))
            self.assertEqual(percorso.read_text(encoding="utf-8"), atteso,
                             f"{nome}.md è stato ritoccato a mano: cambia il registro e rilancia python -m tools.agenti scrivi")


class UsciteDelComando(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name) / "agenti"
        self.abilita = Path(tmp.name) / "skills"
        self.claude = Path(tmp.name) / "claude"
        self.cartella.mkdir()
        self.abilita.mkdir()

    def lancia(self, comando):
        out = io.StringIO()
        with redirect_stdout(out):
            codice = agenti.main([comando], cartella=self.cartella, cartella_skills=self.abilita,
                                 cartella_claude=self.claude)
        return codice, out.getvalue()

    def test_elenco_con_un_problema_lo_scrive_e_risponde_uno(self):
        foglio(self.cartella, "uno", sale_a="fantasma")
        codice, testo = self.lancia("elenco")
        self.assertEqual(codice, 1)
        self.assertIn("«fantasma», che non esiste.", testo)

    def test_abilita_orfana_si_dice_e_risponde_uno(self):
        foglio(self.cartella, "uno")
        (self.abilita / "persa.md").write_text(
            "---\nname: persa\ndescription: d\nroles: [Ruolo_Inventato]\n---\nCorpo.\n", encoding="utf-8")
        codice, testo = self.lancia("abilita")
        self.assertEqual(codice, 1)
        self.assertIn("L'abilità «persa» nomina ruoli che nessun agente ha", testo)

    def test_scrivi_crea_i_fogli_e_li_elenca(self):
        foglio(self.cartella, "uno")
        codice, testo = self.lancia("scrivi")
        self.assertEqual(codice, 0)
        self.assertEqual(testo, "scritto uno.md\n")
        self.assertTrue((self.claude / "uno.md").is_file())

    def test_comando_sconosciuto(self):
        codice, testo = self.lancia("boh")
        self.assertEqual(codice, 2)
        self.assertEqual(testo, "Comandi: elenco, abilita, scrivi\n")

    def test_avvio_come_programma(self):
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "argv", ["agenti", "boh"]), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.agenti", None)
            runpy.run_module("tools.agenti", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
