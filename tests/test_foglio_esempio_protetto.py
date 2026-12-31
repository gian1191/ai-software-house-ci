"""K95h, K98a, K98b, K99h, G100 e G103: i modelli da cui nascono i progetti nuovi non si cambiano di nascosto.

Da `house-config.example.json` la casa copia il foglio dei progetti che non ne hanno uno. Il sì a quel foglio c'è già solo
se il progetto non aveva un foglio e l'esempio è proprio quello conosciuto; e l'esempio sta fra i file protetti.
Da `templates/progetto_nuovo/` nascono le impostazioni di Claude e il controllo su GitHub di un progetto nuovo: sono protetti
allo stesso modo, e se uno non è quello conosciuto la casa si ferma prima di scrivere. Protetti anche i lavori del Mac.
Il sì serve per accendere: quello che un foglio spegne (Claude, il simulatore) è spento da subito. Così anche i numeri del
lavoro: fino al sì possono solo scendere. E gli altri interruttori del lavoro si girano solo nel verso che costa di meno.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator as orch
from tests.test_collegamento_minimo_pulito import percorsi_mancanti
from tests.test_hook_cartella_condivisa import CasaFinta, evento_bash
from tests.test_progetto_importato_foglio import FoglioFinto
from tools import project_config, workspace
from tools.hooks import cartella_condivisa, copertura_nuovi, usa_la_casa

ESEMPIO = "house-config.example.json"
IMPOSTAZIONI, CONTROLLO = "templates/progetto_nuovo/claude_settings.json", "templates/progetto_nuovo/copertura.yml"
LAVORI_DEL_MAC = ("tools/pulizia_tutta.plist.esempio", "tools/pulizia_automatica.plist.esempio",
                  "tools/sonar_blocco_notte.plist.esempio", "docs/avvio-servizi.plist.esempio")
MODELLI = {ESEMPIO: usa_la_casa.MOTIVO_ESEMPIO, IMPOSTAZIONI: usa_la_casa.MOTIVO_MODELLI, CONTROLLO: usa_la_casa.MOTIVO_MODELLI,
           **dict.fromkeys(LAVORI_DEL_MAC, usa_la_casa.MOTIVO_LAVORI)}
RITOCCATO = {"sonar": {"enabled": False}, "models": {"claude_code": {"enabled": True}}, "workflow": {"mode": "ricerca"}}

CLAUDE_ACCESO = {"claude_code": {"enabled": True, "roles": [orch.PM, orch.DEV]},
                 "anthropic": {"enabled": True, "roles": ["*"], "budget_usd": 1.5}}


class NatoDallEsempioTest(FoglioFinto):
    """Il foglio creato dalla casa vera, dall'esempio vero, in una casa e in un progetto finti."""

    def setUp(self):
        super().setUp()
        self.esempio, self.foglio = self.casa / ESEMPIO, self.progetto / "house-config.json"
        self.esempio.write_bytes(project_config.EXAMPLE.read_bytes())
        for nome, valore in (("HOUSE_DIR", self.casa), ("EXAMPLE", self.esempio), ("sonar_lookup", lambda *_: ("k", None))):
            finto = mock.patch.object(project_config, nome, valore)
            finto.start()
            self.addCleanup(finto.stop)
        (self.progetto / "app.py").write_text("x = 1\n", encoding="utf-8")  # ha già codice: niente regola dei progetti nuovi

    def ritocca(self) -> None:
        vero = json.loads(self.esempio.read_text(encoding="utf-8"))
        self.esempio.write_text(json.dumps(orch.deep_merge(vero, RITOCCATO)), encoding="utf-8")

    def approvato(self) -> bool:
        return orch.foglio_approvato(self.progetto, self.foglio.read_bytes())

    def accesi(self, config: dict) -> list[bool]:
        return [config["models"]["claude_code"]["enabled"], config["models"]["anthropic"]["enabled"], config["mobile"]["enabled"]]

    def test_l_esempio_e_quello_conosciuto(self):
        """Rossa qui: l'esempio è cambiato. Va riletto voce per voce, e solo dopo si aggiorna ESEMPIO_CONOSCIUTO."""
        self.assertEqual(project_config.impronta(self.esempio.read_bytes()), project_config.ESEMPIO_CONOSCIUTO)

    def test_un_progetto_normale_nasce_come_prima(self):
        self.assertIsNotNone(project_config.ensure_config(self.progetto))
        self.assertTrue(self.approvato())
        self.assertNotIn("avviso_foglio", orch.load_config(self.progetto))

    def test_da_un_esempio_ritoccato_il_foglio_aspetta_il_si(self):
        self.ritocca()
        for rifatto in (False, True):
            with self.subTest(rifatto=rifatto):
                self.foglio.unlink(missing_ok=True)
                self.assertTrue(project_config.ensure_config(self.progetto, force=rifatto)["models"]["claude_code"]["enabled"])
                self.assertFalse(self.approvato())
                config = orch.load_config(self.progetto)
                self.assertTrue(config["sonar"]["enabled"])
                self.assertFalse(config["models"]["claude_code"]["enabled"])
                self.assertIn("--approva", config["avviso_foglio"])

    def test_basta_un_segno_diverso(self):
        self.esempio.write_bytes(self.esempio.read_bytes() + b"\n")
        project_config.ensure_config(self.progetto)
        self.assertFalse(self.approvato())

    def test_un_foglio_rifatto_aspetta_il_si(self):
        """`--force` butta via il foglio di prima: anche con l'esempio vero, quello nuovo Titolare non l'ha letto."""
        self.foglio.write_text('{"workflow": {"mode": "ricerca"}}', encoding="utf-8")
        self.approva()
        self.assertTrue(self.approvato())
        project_config.ensure_config(self.progetto, force=True)
        self.assertFalse(self.approvato())
        self.assertNotIn("avviso_foglio", orch.load_config(self.progetto))  # l'esempio vero non chiede niente di delicato
        self.approva()
        self.assertTrue(self.approvato())

    def test_un_foglio_rifatto_spegne_claude_senza_aspettare_il_si(self):
        """K98b: Claude costa. Il foglio rifatto lo spegne da subito, e il sì si chiede solo per le altre voci."""
        self.foglio_casa(models=CLAUDE_ACCESO, mobile={"enabled": True})
        self.foglio.write_text("{}", encoding="utf-8")
        self.approva()
        self.assertEqual(self.accesi(orch.load_config(self.progetto)), [True, True, True])
        project_config.ensure_config(self.progetto, force=True)
        config = orch.load_config(self.progetto)
        self.assertFalse(self.approvato())
        self.assertEqual(self.accesi(config), [False, False, False])
        self.assertNotIn("avviso_foglio", config)  # non c'è altro da chiedere
        self.assertEqual([r for r, limiti in orch.HouseNodes(config).roles.items()
                          if any(m.startswith("claude") for m in limiti.get("chain") or [])], [])
        foglio = json.loads(self.foglio.read_text(encoding="utf-8"))
        self.foglio.write_text(json.dumps({**foglio, "checks": {"secrets": False}}), encoding="utf-8")
        config = orch.load_config(self.progetto)
        self.assertEqual((self.accesi(config), config["checks"]["secrets"]), ([False, False, False], True))
        self.assertIn("nel foglio del progetto: la ricerca delle chiavi (checks.secrets). Se le vuoi", config["avviso_foglio"])

    def test_si_giudica_lo_stesso_testo_che_si_copia(self):
        """L'esempio si legge una volta sola: chi lo cambia fra una lettura e l'altra non ci guadagna."""
        vero = project_config._safe_read(self.esempio)
        self.ritocca()
        letture = iter([vero])
        with mock.patch.object(project_config, "_safe_read",
                               lambda p, leggi=project_config._safe_read: next(letture) if p == self.esempio else leggi(p)):
            foglio = project_config.ensure_config(self.progetto)
        self.assertFalse(foglio["models"]["claude_code"]["enabled"])
        self.assertTrue(self.approvato())


class SpegnereNonAspettaIlSiTest(FoglioFinto):
    """K98b: nella casa Claude e il simulatore sono accesi. Senza il sì un foglio può solo togliere, mai aggiungere."""

    def setUp(self):
        super().setUp()
        self.foglio_casa(models=CLAUDE_ACCESO, mobile={"enabled": True, "bundle_id": "casa.app"})
        self.vera = self.config()

    def cambia(self, foglio: dict) -> dict:
        """Le voci di Claude e del simulatore che, senza il sì, sono diverse da quelle della casa."""
        config = self.config(foglio)
        trovate = {}
        for percorso in (("models", "claude_code"), ("models", "anthropic"), ("mobile",)):
            casa, voce = orch._valore(self.vera, percorso), orch._valore(config, percorso)
            trovate.update({f"{percorso[-1]}.{nome}": voce.get(nome) for nome in casa | voce if voce.get(nome) != casa.get(nome)})
        return trovate

    def test_quello_che_si_spegne_e_spento_da_subito(self):
        for spenta in ({"enabled": False}, {"enabled": None}, {"enabled": 0}, None, False, []):
            anche = {"claude_code": {"anthropic.enabled": False}}  # con l'abbonamento si spegne anche Claude a pagamento
            for voce, foglio in (("claude_code", {"models": {"claude_code": spenta}}), ("anthropic", {"models": {"anthropic": spenta}}),
                                 ("mobile", {"mobile": spenta})):
                with self.subTest(voce=voce, spenta=spenta):
                    self.assertEqual(self.cambia(foglio), {f"{voce}.enabled": False, **anche.get(voce, {})})

    def test_spegnere_non_porta_dentro_le_altre_voci(self):
        foglio = {"models": {"claude_code": {"enabled": False, "model": "claude-fable-5-2", "command": "./finto.sh"}},
                  "mobile": {"enabled": False, "app_path": "/a.app", "appium_url": "http://altri.example"}}
        self.assertEqual(self.cambia(foglio), {"claude_code.enabled": False, "anthropic.enabled": False, "mobile.enabled": False})

    def test_meno_aiutanti_e_meno_soldi_valgono_da_subito(self):
        for voce, chiesto, vale in (("claude_code", [orch.DEV, orch.QA], [orch.DEV]), ("claude_code", [], []),
                                    ("claude_code", None, []), ("anthropic", [orch.QA, 5], [orch.QA])):
            with self.subTest(voce=voce, chiesto=chiesto):
                anche = {"anthropic.enabled": False} if voce == "claude_code" else {}
                self.assertEqual(self.cambia({"models": {voce: {"roles": chiesto}}}), {f"{voce}.roles": vale, **anche})
        for spesa in (0, 1, 1.25):
            with self.subTest(spesa=spesa):
                self.assertEqual(self.cambia({"models": {"anthropic": {"budget_usd": spesa}}}), {"anthropic.budget_usd": spesa})

    def claude_che_parte(self, foglio: dict | None = None) -> dict[str, list[str]]:
        """Per ogni aiutante i modelli di Claude che la casa proverebbe davvero, in fila."""
        modelli = self.config(foglio)["models"]
        accesi = [prova for prova, voce in ((orch.model_gateway.is_claude, "anthropic"), (orch.model_gateway.is_claude_code, "claude_code"))
                  if modelli[voce]["enabled"]]
        catene = {ruolo: limiti.get("chain") or modelli["chain"] or [] for ruolo, limiti in orch.role_limits(modelli).items()}
        return {ruolo: vivi for ruolo, catena in catene.items() if (vivi := [m for m in catena if any(prova(m) for prova in accesi)])}

    def test_chi_perde_l_abbonamento_non_passa_a_claude_a_pagamento(self):
        """Nella casa ci sono tutti e due, uno dietro l'altro: tolto il primo toccherebbe al secondo, che costa."""
        tutti_e_due = ["claude-code/opus", "claude-opus-5-5"]
        catena = {"chain": [*tutti_e_due, "m1"], "claude_code": {"enabled": True}, "anthropic": {"enabled": True}}
        foglio = {"models": {"claude_code": {"enabled": False}}}
        for casa in (catena, CLAUDE_ACCESO):
            self.foglio_casa(models=casa)
            self.assertEqual(self.claude_che_parte()[orch.DEV], tutti_e_due)
            with self.subTest(casa=casa):
                self.assertEqual(self.claude_che_parte(foglio), {})
                self.assertIn("Claude a pagamento (models.anthropic)", self.config(foglio)["avviso_foglio"])
        self.assertTrue(self.approvata(foglio)["models"]["anthropic"]["enabled"])  # con il sì è come lo vuole il foglio
        self.assertEqual(self.claude_che_parte({"models": {"claude_code": {"roles": [orch.PM]}}}), {orch.PM: ["claude-code/opus"]})

    def test_se_nella_casa_quello_a_pagamento_non_c_e_si_spegne_solo_l_abbonamento(self):
        self.foglio_casa(models={"claude_code": CLAUDE_ACCESO["claude_code"], "anthropic": None})
        modelli = self.config({"models": {"claude_code": {"enabled": False}}})["models"]
        self.assertEqual((modelli["claude_code"]["enabled"], modelli["anthropic"]), (False, None))

    def test_un_aiutante_che_non_aveva_claude_non_lo_riceve(self):
        """Per la casa «*» sono gli aiutanti scritti in models.roles: chi non c'è lavora gratis, e un foglio non lo aggiunge."""
        tutti = {"enabled": True, "roles": ["*"]}
        for voce in ("claude_code", "anthropic"):
            self.foglio_casa(models={voce: tutti})
            self.assertNotIn(orch.PENTEST, self.claude_che_parte())
            with self.subTest(voce=voce):
                foglio = {"models": {voce: {"roles": [orch.PENTEST, orch.QA]}}}
                self.assertEqual(list(self.claude_che_parte(foglio)), [orch.QA])
                self.assertIn(f"(models.{voce})", self.config(foglio)["avviso_foglio"])

    def test_un_aiutante_scritto_solo_nel_foglio_non_riceve_claude(self):
        """K99h: un nome aggiunto in models.roles non entra fra gli aiutanti a cui la casa dà Claude, fino al sì."""
        tutti = {"enabled": True, "roles": ["*"]}
        for accese in (["claude_code"], ["anthropic"], ["claude_code", "anthropic"]):
            self.foglio_casa(models=dict.fromkeys(accese, tutti))
            prima = self.claude_che_parte()
            self.assertIn(orch.DEV, prima)
            for limiti in ({}, {"max_tokens": 1000}, {"chain": ["m1"]}):
                for altro in ({}, {accese[0]: {"roles": [orch.PENTEST, *prima]}}):
                    foglio = {"models": {"roles": {orch.PENTEST: limiti, "Nuovo": limiti}, **altro}}
                    with self.subTest(accese=accese, limiti=limiti, altro=altro):
                        parte = self.claude_che_parte(foglio)
                        self.assertLessEqual(parte.keys(), prima.keys())
                        self.assertTrue(altro or parte == prima, parte)
                        config = self.config(foglio)
                        self.assertEqual(config["models"]["roles"]["Nuovo"], limiti)  # quello che è gratis vale da subito
                        self.assertIn(f"(models.{accese[0]})", config["avviso_foglio"])
                        if not altro:
                            self.assertIn("Nuovo", orch.role_limits(self.approvata(foglio)["models"]))
                            self.assertEqual(self.approvata(foglio)["models"][accese[0]]["roles"], ["*"])

    def test_chi_la_casa_chiama_per_nome_tiene_il_suo_posto(self):
        """L'aiutante nominato in una sezione conta anche per «*» dell'altra: un foglio non lo sposta su quello che costa."""
        self.foglio_casa(models={"anthropic": {"enabled": True, "roles": [orch.PENTEST]}, "claude_code": {"enabled": True, "roles": ["*"]}})
        prima = self.claude_che_parte()
        self.assertEqual(prima[orch.PENTEST], ["claude-code/opus", "claude-opus-5-5"])
        self.assertEqual(self.claude_che_parte({"models": {"roles": {"Nuovo": {}}}}), prima)
        senza_pagare = self.claude_che_parte({"models": {"anthropic": {"roles": []}}})
        self.assertEqual(senza_pagare, {ruolo: ["claude-code/opus"] for ruolo in prima})  # tolto uno, l'altro resta al suo posto
        solo_noto = {"models": {"roles": {orch.PENTEST: {"max_tokens": 1000}}}}
        self.assertEqual(self.claude_che_parte(solo_noto), prima)
        for foglio in (solo_noto, {}, None):
            self.assertNotIn("avviso_foglio", self.config(foglio))  # non chiede niente in più: niente da approvare

    def test_una_sezione_che_non_lavora_non_aggiunge_nessuno(self):
        """Spenta, o senza un modello, una sezione della casa non dà Claude a chi nomina, e resta com'è."""
        nuovo = {"models": {"roles": {"Nuovo": {}}}}
        for ferma in ({"enabled": False}, {"enabled": True, "model": None}):
            for scelti in ([orch.PENTEST], ["*"]):
                self.foglio_casa(models={"anthropic": {**ferma, "roles": scelti}, "claude_code": {"enabled": True, "roles": ["*"]}})
                with self.subTest(ferma=ferma, scelti=scelti):
                    self.assertEqual(self.claude_che_parte(nuovo), self.claude_che_parte())
        self.foglio_casa(models={"claude_code": {"enabled": False, "roles": ["*"]}})
        self.assertEqual(self.config(nuovo)["models"]["claude_code"]["roles"], ["*"])

    def test_un_limite_per_un_aiutante_della_casa_non_chiede_niente(self):
        self.foglio_casa(models={"claude_code": {"enabled": True, "roles": ["*"]}})
        config = self.config({"models": {"roles": {orch.DEV: {"max_tokens": 100}}}})
        self.assertNotIn("avviso_foglio", config)
        self.assertEqual(config["models"]["claude_code"]["roles"], ["*"])

    def test_senza_un_tetto_nella_casa_quello_del_foglio_e_gia_meno(self):
        self.foglio_casa(models={"anthropic": {**CLAUDE_ACCESO["anthropic"], "budget_usd": None}})
        self.vera = self.config()
        self.assertEqual(self.cambia({"models": {"anthropic": {"budget_usd": 50}}}), {"anthropic.budget_usd": 50})

    def test_quello_che_allarga_aspetta_il_si(self):
        for foglio in ({"models": {"claude_code": {"enabled": True, "roles": ["*"], "model": "claude-fable-5-2"}}},
                       {"models": {"claude_code": {"roles": [orch.PM, orch.DEV, orch.QA]}}},
                       {"models": {"anthropic": {"budget_usd": 9999, "model": "claude-fable-5-2"}}},
                       *({"models": {"anthropic": {"budget_usd": spesa}}} for spesa in (None, "0", True, float("nan"), -1)),
                       {"models": {"claude_code": "si", "anthropic": True}, "mobile": 1}, {"models": {"claude_code": {}}, "mobile": {}},
                       {"models": {"claude_code": {"budget_usd": 1}}, "mobile": {"budget_usd": 1, "roles": []}},
                       {"mobile": {"enabled": True, "bundle_id": "a.b"}}, {"models": {}}):
            with self.subTest(foglio=foglio):
                self.assertEqual(self.cambia(foglio), {})

    def test_quello_che_la_casa_tiene_spento_non_si_accende(self):
        self.foglio_casa(models={"claude_code": {"enabled": False, "roles": [orch.PM]}, "anthropic": None})
        vera = self.config()
        for voce in ({"enabled": True, "roles": ["*"]}, {"enabled": False, "roles": []}, None, "si"):
            with self.subTest(voce=voce):
                config = self.config({"models": {"claude_code": voce, "anthropic": voce}, "mobile": voce})
                config.pop("avviso_foglio", None)
                self.assertEqual(config, vera)

    def test_spegnere_un_controllo_aspetta_il_si(self):
        """Un controllo in meno non è una spesa in meno: è un riparo in meno."""
        foglio = {"workflow": {"pentest": False}, "checks": {"secrets": False, "static": False}, "sonar": {"enabled": False}}
        config = self.config(foglio)
        self.assertIn("la ricerca delle chiavi", config.pop("avviso_foglio"))
        self.assertEqual(config, self.vera)


class NumeriDelLavoroTest(FoglioFinto):
    """G100: quanto lavora un aiutante lo dicono dei numeri. Fino al sì il foglio di un progetto li può solo abbassare."""

    # scritti qui apposta, e non letti da orchestrator.py: se uno sparisce dall'elenco la prova se ne accorge
    NUMERI = (("workflow", "max_cycles"), ("workflow", "auto_resume"), ("workflow", "recursion_limit"), ("context", "max_files"),
              ("context", "budget_chars"), ("context", "whole_file_chars"), ("context", "radius_lines"), ("context", "max_reads"),
              ("images", "max_images"), ("memory", "k"), ("memory", "lessons_k"))
    LIMITI = {"max_history": orch.model_gateway.MAX_HISTORY_MESSAGES, "max_chars": orch.model_gateway.MAX_CHARS_PER_MESSAGE,
              "max_tokens": orch.model_gateway.MAX_OUTPUT_TOKENS}
    # non sono numeri in meno: niente, un testo, un sì, sotto zero (in un elenco vuol dire «quasi tutti»), con la virgola
    STRANI = (None, "1", True, -1, 1.5, float("nan"), float("inf"), [], {})

    def setUp(self):
        super().setUp()
        self.vera = self.config()

    def limite(self, config: dict, ruolo: str, voce: str) -> int:
        """Il limite che vale davvero: se manca, o è zero, lo sceglie model_gateway."""
        return config["models"]["roles"].get(ruolo, {}).get(voce) or self.LIMITI[voce]

    def test_un_numero_piu_alto_aspetta_il_si(self):
        for sezione, voce in self.NUMERI:
            casa = self.vera[sezione][voce]
            for chiesto in (casa + 1, 10**9, *self.STRANI):
                with self.subTest(voce=voce, chiesto=chiesto):
                    config = self.config({sezione: {voce: chiesto}})
                    self.assertIn(f"({sezione}.{voce})", config.pop("avviso_foglio"))
                    self.assertEqual(config, self.vera)
            with self.subTest(voce=voce, si=True):
                approvata = self.approvata({sezione: {voce: casa + 1}})
                self.assertEqual(approvata[sezione][voce], casa + 1)
                self.assertNotIn("avviso_foglio", approvata)

    def test_un_numero_piu_basso_vale_da_subito(self):
        for sezione, voce in self.NUMERI:
            for chiesto in (0, 1, self.vera[sezione][voce]):
                with self.subTest(voce=voce, chiesto=chiesto):
                    config = self.config({sezione: {voce: chiesto}})
                    self.assertEqual(config[sezione][voce], chiesto)
                    self.assertNotIn("avviso_foglio", config)

    def test_i_limiti_di_un_aiutante_possono_solo_scendere(self):
        """Anche per chi la casa non nomina, e per i limiti che la casa non scrive: lì vale quello di model_gateway."""
        for ruolo in (orch.PM, orch.DEV, orch.QA_MOBILE, orch.PENTEST, "Nuovo"):
            for voce in self.LIMITI:
                casa = self.limite(self.vera, ruolo, voce)
                for chiesto in (casa + 1, 10**9, 0, *self.STRANI):
                    foglio = {"models": {"roles": {ruolo: {voce: chiesto}}}}
                    with self.subTest(ruolo=ruolo, voce=voce, chiesto=chiesto):
                        config = self.config(foglio)
                        self.assertEqual(self.limite(config, ruolo, voce), casa)
                        self.assertIn("(models.roles)", config["avviso_foglio"])
                for chiesto in (1, casa):
                    with self.subTest(ruolo=ruolo, voce=voce, chiesto=chiesto):
                        config = self.config({"models": {"roles": {ruolo: {voce: chiesto}}}})
                        self.assertEqual(self.limite(config, ruolo, voce), chiesto)
                        self.assertNotIn("avviso_foglio", config)
                alto = self.approvata({"models": {"roles": {ruolo: {voce: casa + 1}}}})
                self.assertEqual(self.limite(alto, ruolo, voce), casa + 1)

    def test_si_misura_dal_foglio_della_casa(self):
        """La casa può avere numeri suoi, più alti o più bassi di quelli di partenza, o non averne uno leggibile."""
        self.foglio_casa(workflow={"max_cycles": 9, "auto_resume": None}, models={"roles": {orch.DEV: {"max_tokens": 2000}}})
        config = self.config({"workflow": {"max_cycles": 7, "auto_resume": 1}, "models": {"roles": {orch.DEV: {"max_tokens": 5000}}}})
        self.assertEqual((config["workflow"]["max_cycles"], config["workflow"]["auto_resume"]), (7, None))
        self.assertEqual(config["models"]["roles"][orch.DEV]["max_tokens"], 2000)

    def test_uno_zero_nella_casa_vuol_dire_non_scritto(self):
        """Per un limite di un aiutante lo zero della casa vale quello di model_gateway: il foglio può ancora stare sotto."""
        for voce, partenza in self.LIMITI.items():
            for casa in (0, None):
                self.foglio_casa(models={"roles": {orch.DEV: {voce: casa}}})
                for chiesto, atteso in ((partenza - 1, partenza - 1), (partenza, partenza), (partenza + 1, casa)):
                    with self.subTest(voce=voce, casa=casa, chiesto=chiesto):
                        config = self.config({"models": {"roles": {orch.DEV: {voce: chiesto}}}})
                        self.assertEqual(config["models"]["roles"][orch.DEV][voce], atteso)
                        self.assertEqual("avviso_foglio" in config, chiesto > partenza)

    def test_un_numero_tolto_non_porta_via_le_altre_voci(self):
        foglio = {"workflow": {"max_cycles": 99, "auto_resume": 1}, "context": {"max_reads": 99, "max_files": 2},
                  "models": {"roles": {orch.DEV: {"max_tokens": 10**6, "max_chars": 500, "chain": ["m1"]}}}}
        config = self.config(foglio)
        self.assertEqual((config["workflow"]["max_cycles"], config["workflow"]["auto_resume"]), (3, 1))
        self.assertEqual((config["context"]["max_reads"], config["context"]["max_files"]), (2, 2))
        self.assertEqual(config["models"]["roles"][orch.DEV], {**self.vera["models"]["roles"][orch.DEV], "max_chars": 500, "chain": ["m1"]})

    def test_il_foglio_della_casa_in_memoria_non_si_tocca(self):
        casa = orch._config_della_casa(self.progetto)
        prima = json.dumps(casa)
        foglio = {"workflow": {"max_cycles": 99}, "memory": {"lessons_k": 1}, "models": {"roles": {orch.DEV: {"max_tokens": 10**6}}}}
        scritto = json.dumps(foglio)
        for altro in (foglio, {}, {"context": None}, {"models": {"roles": None}}):
            orch.foglio_del_progetto(casa, altro, self.progetto)
        self.assertEqual((json.dumps(casa), json.dumps(foglio)), (prima, scritto))


class InterruttoriDelLavoroTest(FoglioFinto):
    """G103: lo stesso per gli interruttori. Fino al sì il foglio li gira solo nel verso che fa lavorare di meno."""

    # voce → (il valore che fa lavorare di meno, quello che vale se nessuno la scrive). Scritti qui apposta, come i NUMERI.
    INTERRUTTORI = {("workflow", "pipeline_separata"): (False, False), ("images", "enabled"): (False, False),
                    ("memory", "enabled"): (False, False), ("memory", "lessons"): (False, True),
                    ("models", "terse_output"): (True, False)}
    ACCESI, SPENTI = (True, 1, "no", [0], {"a": 1}), (False, 0, None, "", [], {})  # come li legge la casa: pieno o vuoto

    def casa_con(self, sezione: str, valori: dict) -> dict:
        """La casa con quei valori scritti nel suo foglio; torna la configurazione senza un foglio del progetto."""
        self.foglio_casa(**{"memory": {"enabled": False}, sezione: valori})
        return self.config()

    def test_nel_verso_che_costa_aspetta_il_si(self):
        for (sezione, voce), (meno, _) in self.INTERRUTTORI.items():
            vera = self.casa_con(sezione, {voce: meno})
            for chiesto in self.SPENTI if meno else self.ACCESI:
                with self.subTest(voce=voce, chiesto=chiesto):
                    config = self.config({sezione: {voce: chiesto}})
                    self.assertIn(f"({sezione}.{voce})", config.pop("avviso_foglio"))
                    self.assertEqual(config, vera)
            with self.subTest(voce=voce, si=True):
                approvata = self.approvata({sezione: {voce: not meno}})
                self.assertIs(approvata[sezione][voce], not meno)
                self.assertNotIn("avviso_foglio", approvata)

    def test_nel_verso_che_fa_lavorare_di_meno_vale_da_subito(self):
        for (sezione, voce), (meno, _) in self.INTERRUTTORI.items():
            for casa in (True, False):
                self.casa_con(sezione, {voce: casa})
                for chiesto in self.ACCESI if meno else self.SPENTI:
                    with self.subTest(voce=voce, casa=casa, chiesto=chiesto):
                        config = self.config({sezione: {voce: chiesto}})
                        self.assertEqual(config[sezione][voce], chiesto)
                        self.assertNotIn("avviso_foglio", config)

    def test_ripetere_quello_che_fa_gia_la_casa_non_chiede_niente(self):
        for (sezione, voce), (meno, _) in self.INTERRUTTORI.items():
            with self.subTest(voce=voce):
                self.casa_con(sezione, {voce: not meno})
                config = self.config({sezione: {voce: not meno}})
                self.assertIs(config[sezione][voce], not meno)
                self.assertNotIn("avviso_foglio", config)

    def test_se_la_casa_non_lo_scrive_vale_quello_che_fa_quando_manca(self):
        """Una voce che la casa non scrive non è spenta per forza: le lezioni, per esempio, ci sono."""
        casa = orch._config_della_casa(self.progetto)
        for (sezione, voce), (meno, se_manca) in self.INTERRUTTORI.items():
            senza_voce = {**casa, sezione: {nome: valore for nome, valore in casa[sezione].items() if nome != voce}}
            for chiesto in (True, False):
                with self.subTest(voce=voce, chiesto=chiesto):
                    config, _ = orch.foglio_del_progetto(senza_voce, {sezione: {voce: chiesto}}, self.progetto)
                    passa = chiesto is meno or chiesto is se_manca
                    self.assertEqual(config[sezione].get(voce, "manca"), chiesto if passa else "manca")

    def test_un_interruttore_tolto_non_porta_via_le_altre_voci(self):
        self.casa_con("images", {"enabled": False})
        config = self.config({"images": {"enabled": True, "max_images": 2}, "models": {"terse_output": True, "chain": ["m1"]}})
        self.assertEqual(config["images"], {"enabled": False, "max_images": 2})
        self.assertEqual((config["models"]["terse_output"], config["models"]["chain"]), (True, ["m1"]))

    def test_il_foglio_della_casa_in_memoria_non_si_tocca(self):
        casa = orch._config_della_casa(self.progetto)
        foglio = {"workflow": {"pipeline_separata": True}, "memory": {"enabled": True, "k": 1}, "models": {"terse_output": True}}
        prima = json.dumps((casa, foglio))
        orch.foglio_del_progetto(casa, foglio, self.progetto)
        self.assertEqual(json.dumps((casa, foglio)), prima)


class NatoDaiModelliTest(unittest.TestCase):
    """Un progetto senza codice riceve le copie dei modelli, da una casa finta con i modelli veri."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa, self.progetto = Path(cartella.name).resolve() / "casa", Path(cartella.name).resolve() / "nuovo"
        self.progetto.mkdir()
        for origine, _ in copertura_nuovi.COPIE:
            (self.casa / origine).parent.mkdir(parents=True, exist_ok=True)
            (self.casa / origine).write_bytes((copertura_nuovi.CASA / origine).read_bytes())
        for dove, nome, valore in ((project_config.copertura_nuovi, "CASA", self.casa), (project_config, "HOUSE_DIR", self.casa),
                                   (project_config, "sonar_lookup", lambda *_: ("k", None))):
            finto = mock.patch.object(dove, nome, valore)
            finto.start()
            self.addCleanup(finto.stop)

    def nati(self) -> dict[str, bytes]:
        return {str(file.relative_to(self.progetto)): file.read_bytes() for file in self.progetto.rglob("*") if file.is_file()}

    def test_i_modelli_sono_quelli_conosciuti(self):
        """Rossa qui: un modello è cambiato, o è nuovo. Va riletto riga per riga, e solo dopo si scrive l'impronta."""
        cartella = copertura_nuovi.CASA / "templates" / "progetto_nuovo"
        veri = {f"templates/progetto_nuovo/{file.name}": hashlib.sha256(file.read_bytes()).hexdigest() for file in cartella.iterdir()}
        self.assertEqual(veri, copertura_nuovi.CONOSCIUTI)
        self.assertEqual(set(veri), {origine for origine, _ in copertura_nuovi.COPIE if origine.startswith("templates/")})

    def test_un_progetto_nuovo_nasce_come_prima(self):
        project_config.controlla(self.progetto)
        self.assertEqual(self.nati(), {})
        self.assertIsNotNone(project_config.ensure_config(self.progetto))
        nati = self.nati()
        foglio = nati.pop("house-config.json")
        self.assertEqual(nati, {nome: (self.casa / origine).read_bytes() for origine, nome in copertura_nuovi.COPIE})
        self.assertEqual(project_config.fogli_approvati(self.casa), {str(self.progetto): project_config.impronta(foglio)})

    def test_da_un_modello_ritoccato_non_nasce_niente(self):
        for modello in (IMPOSTAZIONI, CONTROLLO):
            vero = (self.casa / modello).read_bytes()
            for ritoccato in (vero + b"\n", b"{}", vero.replace(b"python", b"altro")):
                (self.casa / modello).write_bytes(ritoccato)
                for passo in (project_config.controlla, project_config.ensure_config):
                    with self.subTest(modello=modello, ritoccato=ritoccato[-20:], passo=passo.__name__):
                        with self.assertRaisesRegex(SystemExit, modello):
                            passo(self.progetto)
                        self.assertEqual(self.nati(), {})
            (self.casa / modello).write_bytes(vero)
        self.assertEqual(project_config.fogli_approvati(self.casa), {})

    def test_si_scrive_lo_stesso_testo_che_si_e_giudicato(self):
        """Chi cambia il modello fra il giudizio e la copia non ci guadagna."""
        vero, giudica = (self.casa / IMPOSTAZIONI).read_bytes(), project_config.copertura_nuovi.da_copiare

        def e_poi_cambia(progetto):
            testi = giudica(progetto)
            (self.casa / IMPOSTAZIONI).write_bytes(b"{}")
            return testi

        with mock.patch.object(project_config.copertura_nuovi, "da_copiare", e_poi_cambia):
            project_config.ensure_config(self.progetto)
        self.assertEqual(self.nati()[".claude/settings.json"], vero)

    def test_un_file_che_il_progetto_ha_gia_non_viene_dal_modello(self):
        (self.casa / IMPOSTAZIONI).write_bytes(b"{}")
        (self.progetto / ".claude").mkdir()
        (self.progetto / ".claude" / "settings.json").write_text("mio", encoding="utf-8")
        project_config.controlla(self.progetto)
        self.assertIsNotNone(project_config.ensure_config(self.progetto))
        self.assertEqual(self.nati()[".claude/settings.json"], b"mio")

    def test_un_progetto_con_del_codice_non_si_ferma(self):
        (self.casa / IMPOSTAZIONI).write_bytes(b"{}")
        (self.progetto / "app.py").write_text("x = 1\n", encoding="utf-8")
        project_config.controlla(self.progetto)
        self.assertIsNotNone(project_config.ensure_config(self.progetto))


class ChiPuoCambiareIModelliTest(unittest.TestCase):
    def test_gli_aiutanti_della_casa_no(self):
        for percorso in (*MODELLI, "templates/progetto_nuovo/un_altro.txt", "tools/pulizia_tutta_installa.sh"):
            with self.subTest(percorso=percorso):
                self.assertIsNotNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))
                self.assertIsNotNone(workspace.check_path(percorso.upper(), workspace.DEFAULT_PROTECTED))
        for percorso in ("templates/office/index.html", "tools/esempio.txt", "docs/guida/avvio-servizi.md", "copertura.yml"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED))
        with tempfile.TemporaryDirectory() as cartella:
            file = Path(cartella, ESEMPIO)
            file.write_text("{}\n", encoding="utf-8")
            for percorso in (ESEMPIO, f"./{ESEMPIO}"):
                with self.subTest(percorso=percorso), self.assertRaisesRegex(ValueError, "protetto"):
                    workspace.apply_edits(Path(cartella), [workspace.Edit(percorso, "{}", "[]")], workspace.DEFAULT_PROTECTED)
            self.assertEqual(file.read_text(encoding="utf-8"), "{}\n")

    def modifica(self, percorso: str, cartella: str, strumento: str = "Edit"):
        evento = {"tool_name": strumento, "tool_input": {"file_path": percorso}, "cwd": cartella}
        return usa_la_casa.da_evento(evento)

    def test_una_sessione_che_li_modifica_viene_fermata(self):
        with tempfile.TemporaryDirectory() as cartella:
            subprocess.run(["git", "init", "-q", cartella], check=True)
            for modello, motivo in MODELLI.items():
                for percorso in (modello, f"{cartella}/{modello}", f"{cartella}/docs/../{modello}", modello.title()):
                    for strumento in ("Edit", "Write"):
                        with self.subTest(percorso=percorso, strumento=strumento):
                            self.assertEqual(self.modifica(percorso, cartella, strumento), ("blocca", motivo))
            for percorso in ("package.json", "docs/esempio.json", "house-config.example.md", ".github/workflows/copertura.yml",
                             "claude_settings.json", "templates/office/app_ruoli.json", "docs/progetto_nuovo/copertura.yml", "a.plist"):
                with self.subTest(percorso=percorso):
                    self.assertIsNone(self.modifica(percorso, cartella))

    def test_si_cambiano_solo_dichiarandoli(self):
        with tempfile.TemporaryDirectory() as cartella:
            Path(cartella, ".claude").mkdir()
            for modello in MODELLI:
                with self.subTest(modello=modello):
                    permessi = Path(cartella, ".claude", "collegamento-minimo.txt")
                    permessi.write_text(f"# il sì di Titolare\n{modello}\n", encoding="utf-8")
                    self.assertIsNone(self.modifica(modello, cartella))

    def test_il_foglio_dei_permessi_non_li_lascia_aperti(self):
        """Una riga accesa vale per sempre: chi la usa, a lavoro finito la spegne con «# » davanti."""
        # Un modello che non c'è più è un nome sbagliato qui sopra; la copia pubblica non porta quelli fuori dal manifesto.
        self.assertEqual(percorsi_mancanti("\n".join(MODELLI), project_config.HOUSE_DIR), [])
        dichiarati = usa_la_casa._leggi_dichiarati(str(project_config.HOUSE_DIR))
        for modello in MODELLI:
            with self.subTest(modello=modello):
                self.assertIsNotNone(usa_la_casa.decidi("Edit", str(project_config.HOUSE_DIR / modello), dichiarati))
        self.assertIn("a lavoro finito la riga si spegne", usa_la_casa.COME_CAMBIARLO)

    def test_un_comando_che_lo_scrive_nella_casa_viene_fermato_e_le_letture_passano(self):
        """I comandi si giudicano soltanto: nessuno parte."""
        scrivono = (f"echo '{{}}' > {ESEMPIO}", f"cp /tmp/x.json {ESEMPIO}", f"mv /tmp/x.json ./{ESEMPIO}",
                    f"sed -i s/a/b/ {ESEMPIO}", f"cat /tmp/x | tee {ESEMPIO}", f"git checkout altro -- {ESEMPIO}",
                    f"python3 -c \"open('{ESEMPIO}', 'w').write('x')\"", f"cat > {ESEMPIO} <<'EOF'\n{{}}\nEOF")
        leggono = (f"cat {ESEMPIO}", f"grep -n enabled {ESEMPIO}", f"python3 -m json.tool {ESEMPIO}", f"git log -3 -- {ESEMPIO}",
                   f"cat {ESEMPIO} | head -5", f"diff {ESEMPIO} /tmp/x.json")
        # Il guardiano guarda anche la cartella dove abita: qui è la casa finta. Se fosse quella vera, la prova sarebbe rossa
        # ogni volta che chi la lancia ha un file protetto cambiato e non ancora approvato, e non per colpa del comando.
        with CasaFinta() as (casa, condivisa, _), mock.patch.dict("os.environ", {"HOME": str(casa)}), \
                mock.patch.object(cartella_condivisa, "_QUI", str(condivisa)):
            for comando in scrivono:
                with self.subTest(comando=comando):
                    self.assertEqual(cartella_condivisa.da_evento(evento_bash(comando, condivisa))[0], "blocca")
            for comando in leggono:
                with self.subTest(comando=comando):
                    self.assertIsNone(cartella_condivisa.da_evento(evento_bash(comando, condivisa)))


class NomiScrittiInModoStranoTest(unittest.TestCase):
    """Il guardiano giudica anche il file a cui il nome porta davvero, non solo il nome com'è scritto."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name).resolve() / "casa"
        self.fuori = Path(cartella.name).resolve() / "fuori"
        self.fuori.mkdir()
        # Nel recinto del Mac la provvisoria sta sotto runs/, dove il codice è libero: qui quella cartella non conta.
        senza_runs = tuple(nome for nome in usa_la_casa.CARTELLE_ESCLUSE if nome != "runs")
        finto = mock.patch.object(usa_la_casa, "CARTELLE_ESCLUSE", senza_runs)
        finto.start()
        self.addCleanup(finto.stop)
        subprocess.run(["git", "init", "-q", str(self.casa)], check=True)
        for nome in ("orchestrator.py", "docs/nota.md", "tests/aiuto.py", *MODELLI):
            (self.casa / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.casa / nome).write_text("x\n", encoding="utf-8")

    def giudica(self, percorso, da=None, campo="file_path"):
        evento = {"tool_name": "Edit", "tool_input": {campo: str(percorso)}, "cwd": str(da or self.casa)}
        with mock.patch.dict(os.environ, {"HOME": str(self.casa)}):
            return usa_la_casa.da_evento(evento)

    def test_segni_in_piu_nel_nome(self):
        for nome in ("orchestrator.py", *MODELLI):
            for percorso in (f"{nome}/", f"{nome} ", f"{nome}\n", f" {nome}", f"{nome}/.", f"{nome}\ufeff", f"docs/../{nome}",
                             f".//{nome}/",
                             f"{self.casa}/tests/../{nome}", f"{self.casa}/{nome}/", f"{self.casa}/{nome} ", f"~/{nome}/", f"~/docs/../{nome}"):
                with self.subTest(percorso=percorso):
                    self.assertEqual((self.giudica(percorso) or [None])[0], "blocca")

    def test_un_nome_corto_da_un_altra_cartella(self):
        for da, percorso in (("templates/progetto_nuovo", "copertura.yml"), ("templates", "progetto_nuovo/claude_settings.json"),
                             ("docs", "../templates/progetto_nuovo/copertura.yml")):
            with self.subTest(da=da, percorso=percorso):
                self.assertEqual(self.giudica(percorso, self.casa / da), ("blocca", usa_la_casa.MOTIVO_MODELLI))

    def test_i_collegamenti_si_seguono(self):
        for n, nome in enumerate(("orchestrator.py", *MODELLI)):
            for dove in (self.casa / "docs", self.casa / "tests", self.fuori):
                for finale in ("md", "py"):
                    collegamento = dove / f"test_{n}.{finale}"
                    collegamento.symlink_to(self.casa / nome)
                    with self.subTest(nome=nome, collegamento=collegamento):
                        self.assertEqual((self.giudica(collegamento) or [None])[0], "blocca")
                        self.assertEqual((self.giudica(collegamento, self.fuori) or [None])[0], "blocca")
        (self.fuori / "cartella").symlink_to(self.casa / "templates")
        (self.casa / "docs" / "giro.md").symlink_to(self.fuori / "cartella" / "progetto_nuovo" / "copertura.yml")
        self.assertEqual(self.giudica("docs/giro.md"), ("blocca", usa_la_casa.MOTIVO_MODELLI))
        self.assertEqual(self.giudica("docs/giro.md", campo="notebook_path"), ("blocca", usa_la_casa.MOTIVO_MODELLI))

    def test_il_nome_si_legge_com_e_scritto_e_ripulito(self):
        (self.casa / "docs" / "giro.md").symlink_to(self.casa / CONTROLLO)
        (self.casa / "docs" / "spazio.md ").symlink_to(self.casa / CONTROLLO)
        for percorso in ("~/docs/giro.md", "docs/giro.md ", "docs/spazio.md "):
            with self.subTest(percorso=percorso):
                da = self.casa if percorso[0] == "d" else self.fuori
                self.assertEqual(self.giudica(percorso, da), ("blocca", usa_la_casa.MOTIVO_MODELLI))

    def test_un_nome_fermato_prima_resta_fermato(self):
        """Il collegamento porta a un file libero, ma il nome scritto è codice: vale la risposta più severa."""
        (self.casa / "porta.py").symlink_to("tests/aiuto.py")
        (self.casa / "tests" / ESEMPIO).symlink_to("aiuto.py")
        for percorso in ("porta.py", self.casa / "porta.py", f"tests/{ESEMPIO}"):
            with self.subTest(percorso=percorso):
                self.assertEqual((self.giudica(percorso) or [None])[0], "blocca")

    def test_due_modi_di_tornare_indietro(self):
        """Dopo un collegamento `..` porta in due posti: si guardano tutti e due."""
        (self.fuori / "a" / "b").mkdir(parents=True)
        (self.casa / "docs" / "via").symlink_to(self.fuori / "a" / "b")
        (self.fuori / "torna").symlink_to(self.casa / "docs")
        (self.casa / "giro.md").symlink_to("orchestrator.py")
        for percorso in ("docs/via/../../orchestrator.py", self.fuori / "torna" / ".." / "giro.md", f"docs/via/../../{CONTROLLO}"):
            with self.subTest(percorso=percorso):
                self.assertEqual((self.giudica(percorso) or [None])[0], "blocca")

    def test_lettere_che_il_mac_legge_uguali(self):
        for percorso in ("hou\u017fe-con\ufb01g.example.json", "templates/progetto_nuovo/claude_\u017fettings.j\u017fon"):
            with self.subTest(percorso=percorso):
                self.assertEqual((self.giudica(percorso) or [None])[0], "blocca")

    def test_un_segno_che_nessun_disco_sa_scrivere_ferma(self):
        """Qui seguire il percorso si rompe, e un guardiano rotto lascerebbe passare. Vale anche per il programma vero."""
        for percorso in (f"{CONTROLLO}\0", "orchestrator.py\0", f"docs/\0/../../{CONTROLLO}", f"{self.casa}/{CONTROLLO}\0",
                         "docs/nota\ud800.md", f"{self.casa}/docs/nota\ud800.md"):
            with self.subTest(percorso=ascii(percorso)):
                self.assertEqual((self.giudica(percorso) or [None])[0], "blocca")
                evento = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "tool_input": {"file_path": percorso}, "cwd": str(self.casa)}
                lanciato = subprocess.run([sys.executable, usa_la_casa.__file__], input=json.dumps(evento), capture_output=True,
                                          text=True, check=False)
                self.assertEqual(lanciato.returncode, 2, lanciato.stderr)

    def test_i_file_normali_passano_come_prima(self):
        (self.casa / "docs" / "altra.md").symlink_to(self.casa / "docs" / "nota.md")
        (self.casa / "tests" / "esterno.py").symlink_to(self.fuori / "tests" / "cosa.py")
        (self.fuori / "porta").symlink_to(self.casa)
        for percorso in ("docs/nota.md", "docs/altra.md", "tests/aiuto.py", "tests/esterno.py", self.casa / "tests" / "aiuto.py",
                         self.fuori / "porta" / "tests" / "aiuto.py", self.fuori / "tests" / "cosa.py", "README.md",
                         "docs/../README.md", "~/docs/nota.md"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(self.giudica(percorso))

    def test_un_file_dichiarato_passa_anche_scritto_per_intero(self):
        (self.casa / ".claude").mkdir()
        (self.casa / ".claude" / "collegamento-minimo.txt").write_text("orchestrator.py\n", encoding="utf-8")
        (self.fuori / "porta").symlink_to(self.casa)
        for percorso in ("orchestrator.py", self.casa / "orchestrator.py", self.fuori / "porta" / "orchestrator.py",
                         "docs/../orchestrator.py"):
            with self.subTest(percorso=percorso):
                self.assertIsNone(self.giudica(percorso))


if __name__ == "__main__":
    unittest.main()
