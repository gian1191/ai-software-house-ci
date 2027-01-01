"""Confini di model_gateway che nessuna prova guardava (B61, rilievo R2-3.x): primo tentativo corto, tetto delle 6 ore, pause più lunghe."""
import time
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace as R
from unittest import mock

import httpx
import openai

import model_gateway as mg
from tests.progetto_mio import setUpModule, tearDownModule  # noqa: F401
from tests.test_model_gateway_interno import Isolato


def errore(codice):
    risposta = httpx.Response(codice, request=httpx.Request("POST", "http://prova"))
    return openai.APIStatusError("prova", response=risposta, body=None)


def cliente_che_risponde(esiti):
    messaggio = R(content="ok", tool_calls=None)
    buono = mock.Mock(headers={})
    buono.parse.return_value = R(choices=[R(message=messaggio)], usage=None)
    client = mock.Mock()
    client.chat.completions.with_raw_response.create.side_effect = [buono if e == "ok" else e for e in esiti]
    return client


class Gateway(Isolato):
    def chiama(self, modelli, client):
        with mock.patch.object(mg, "_get_client", return_value=client), mock.patch.object(mg, "_notify_office"), \
                mock.patch.object(mg, "_record_usage"), mock.patch.object(mg, "_usable", return_value=modelli):
            return mg._complete_once([{"role": "user", "content": "ciao"}], modelli)


class PrimoTentativoCorto(Gateway):
    def timeout_usati(self, modelli):
        client = cliente_che_risponde(["ok"])
        with mock.patch.object(mg, "FIRST_ATTEMPT_TIMEOUT", 7.0):
            self.chiama(modelli, client)
        return client.chat.completions.with_raw_response.create.call_args.kwargs["timeout"]

    def test_con_piu_modelli_il_primo_ha_il_timeout_corto(self):
        self.assertEqual(self.timeout_usati(["a", "b"]), 7.0)

    def test_con_un_modello_solo_non_c_e_un_primo_tentativo_corto(self):
        self.assertEqual(self.timeout_usati(["a"]), mg.output_timeout(mg.MAX_OUTPUT_TOKENS))
        self.assertNotEqual(mg.output_timeout(mg.MAX_OUTPUT_TOKENS), 7.0)


class ModelloSparito(Gateway):
    def test_la_pausa_dopo_molti_404_non_supera_il_tetto(self):
        mg._model_missing_strikes["sparito"] = 20
        client = cliente_che_risponde([errore(404), "ok"])
        with mock.patch.object(mg, "_save_cooldowns"):
            self.chiama(["sparito", "vivo"], client)
        pausa = mg._cooldown_until["sparito"] - time.time()
        self.assertLessEqual(pausa, mg.MODEL_MISSING_MAX_COOLDOWN)
        self.assertGreater(pausa, mg.MODEL_MISSING_MAX_COOLDOWN - 60)

    def test_la_pausa_cresce_con_i_colpi_ma_parte_da_quella_base(self):
        client = cliente_che_risponde([errore(404), "ok"])
        with mock.patch.object(mg, "_save_cooldowns"):
            self.chiama(["sparito", "vivo"], client)
        self.assertAlmostEqual(mg._cooldown_until["sparito"] - time.time(), mg.MODEL_MISSING_COOLDOWN, delta=60)


class StatoFornitori(Isolato):
    def test_una_pausa_piu_lunga_gia_registrata_non_si_accorcia(self):
        mg._model_provider.update({"mio-groq": "groq"})
        # Date fisse e lontane, niente orologio vero: la pausa già scritta finisce alle 5, quella nuova all'1.
        gia = datetime(2999, 1, 1, 5, tzinfo=timezone.utc).timestamp()
        mg._cooldown_until["mio-groq"] = gia
        ripresa = "2999-01-01T01:00:00Z"
        risposta = mock.MagicMock()
        risposta.__enter__.return_value.read.return_value = (
            b'{"providers": [{"platform": "groq", "status": "rate_limited", "resume_at": "' + ripresa.encode() + b'"}]}')
        with mock.patch.dict(mg.os.environ, {"GATEWAY_PROVIDER_STATUS": "1"}), \
                mock.patch.object(mg.urllib.request, "urlopen", return_value=risposta):
            messi = mg.refresh_provider_status(force=True)
        self.assertEqual(messi, [])
        self.assertEqual(mg._cooldown_until["mio-groq"], gia)


if __name__ == "__main__":
    unittest.main()
