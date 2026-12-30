"""S22: la sentinella prova ogni giorno i fogli nel recinto, pochi per volta, e avvisa se uno cade senza il segno."""
import contextlib
import json
import subprocess
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from tests.test_sonar_copertura_ambiente import RecintoFinto
from tools import load_guard, notifica_mac, pulizia_tutta, recinto, sonar_copertura
from tools import sentinella_recinto as sentinella

CADE = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        raise PermissionError('/bin/ps')\n"
CON_IL_SEGNO = CADE.replace("    def test_a", "    @unittest.skip('serve fuori dal recinto: ps')\n    def test_a")
VERDE = CADE.replace("raise PermissionError('/bin/ps')", "self.assertTrue(True)")


class Orologio:
    """Un orologio finto: ogni foglio dura `passo` secondi."""

    def __init__(self, passo=1):
        self.ora, self.passo = 0, passo

    def __call__(self):
        return self.ora


class Base(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name).resolve() / "casa"
        self.copia = Path(cartella.name).resolve() / "copia"
        (self.copia / "tests").mkdir(parents=True)
        (self.copia / "tests" / "__init__.py").write_text("", encoding="utf-8")
        self.copie, self.partiti = [], []

        @contextlib.contextmanager
        def copia_pubblica(*argomenti):
            self.copie.append(argomenti)
            yield self.copia

        self.metti(sonar_copertura, "copia_pubblica", copia_pubblica)
        self.metti(sentinella.sistema, "nome", lambda: "mac")
        self.metti(load_guard, "busy_reason", lambda: None)
        self.metti(notifica_mac, "manda", lambda comando, *a, **k: self.partiti.append(comando) or True)
        self.ambiente = mock.patch.dict(sentinella.os.environ, {"LOAD_GUARD_DIR": str(self.casa / "coda")})
        self.ambiente.start()
        self.addCleanup(self.ambiente.stop)
        sentinella.os.environ.pop("LOAD_GUARD_OFF", None)

    def metti(self, dove, nome, valore):
        toppa = mock.patch.object(dove, nome, valore)
        toppa.start()
        self.addCleanup(toppa.stop)

    def foglio(self, nome, testo=VERDE):
        (self.copia / "tests" / nome).write_text(testo, encoding="utf-8")

    def stato(self):
        return json.loads((self.casa / "runs" / sentinella.STATO).read_text(encoding="utf-8"))


class NelRecinto(Base):
    """I fogli girano davvero, con unittest; al posto del recinto vero c'è quello finto delle altre prove."""

    def setUp(self):
        super().setUp()
        self.recinto = RecintoFinto(vero=True)
        self.metti(recinto, "chiuso", self.recinto)

    def test_avvisa_solo_per_chi_cade_senza_il_segno(self):
        self.foglio("test_cade.py", CADE)
        self.foglio("test_segno.py", CON_IL_SEGNO)
        self.foglio("test_verde.py")
        self.foglio("test_vuoto.py", "x = 1\n")
        righe = sentinella.passo(self.casa, "20261223", applica=True)
        self.assertEqual(self.stato()["caduti"], ["tests/test_cade.py"])
        self.assertEqual(len(self.stato()["fatti"]), 4)
        self.assertIn("tests/test_cade.py cade nel recinto e non ha il segno", righe[0])
        self.assertIn("PermissionError: /bin/ps", righe[0])
        self.assertIn("4 fogli in 0 minuti, 1 caduti", righe[1])
        self.assertEqual([lavoro for _, lavoro in self.recinto.chiamate], [self.copia] * 4)
        self.assertEqual(self.copie, [(self.casa, "origin/sviluppo", "origin/sviluppo")])
        testo = notifica_mac.titolo_e_testo(self.partiti[0])[1]
        self.assertIn("cade la prova test_cade", testo)
        self.assertIn("Tu: dillo a Claude", testo)

    def test_il_giorno_dopo_rifa_il_giro_ma_non_ripete_l_avviso(self):
        self.foglio("test_cade.py", CADE)
        self.assertEqual(len(sentinella.passo(self.casa, "20261223", applica=True)), 2)
        self.assertEqual(sentinella.passo(self.casa, "20261223", applica=True), [])  # oggi ha già finito
        self.assertEqual(len(self.copie), 1)
        self.assertEqual(len(sentinella.passo(self.casa, "20261224", applica=True)), 2)
        self.assertEqual(len(self.partiti), 1)

    def test_un_foglio_che_non_finisce_o_lascia_acceso_e_caduto(self):
        scade = mock.Mock(side_effect=subprocess.TimeoutExpired("x", 1))
        self.assertIn("non ha finito in 30 minuti", sentinella.prova_nel_recinto("tests/test_a.py", self.copia, scade))
        self.metti(recinto, "chiuso", mock.Mock(side_effect=recinto.ProgrammaRimastoAcceso("numero 12")))
        self.assertEqual(sentinella.prova_nel_recinto("tests/test_a.py", self.copia), "ProgrammaRimastoAcceso: numero 12")

    def test_due_prove_dello_stesso_foglio_in_giorni_diversi_sono_due_avvisi(self):
        rotta = CADE.replace("raise PermissionError('/bin/ps')", "self.fail('rotta')")
        for giorno, prova in (("20261223", "test_a"), ("20261224", "test_seconda")):
            self.foglio("test_cade.py", rotta.replace("test_a", prova))
            sentinella.passo(self.casa, giorno, applica=True)
        self.assertEqual(len(self.partiti), 2)

    def test_l_ambiente_e_quello_pulito(self):
        visto = {}

        def esegui(argv, **opzioni):
            visto.update(opzioni, argv=argv)
            return subprocess.CompletedProcess(argv, 0)

        with mock.patch.dict(sentinella.os.environ, {"GH_TOKEN": "finto"}):
            self.assertIsNone(sentinella.prova_nel_recinto("tests/test_a.py", self.copia, esegui))
        self.assertEqual(visto["argv"][1:], ["-m", "unittest", "tests.test_a"])
        self.assertNotIn("GH_TOKEN", visto["env"])
        self.assertEqual(visto["env"]["LOAD_GUARD_OFF"], "1")


class UnPocoPerVolta(Base):
    def setUp(self):
        super().setUp()
        for nome in ("test_a.py", "test_b.py", "test_c.py"):
            self.foglio(nome)
        self.orologio = Orologio()
        self.provati = []

    def prova(self, foglio, _copia):
        self.provati.append(foglio)
        self.orologio.ora += self.orologio.passo

    def passo(self, oggi="20261223"):
        return sentinella.passo(self.casa, oggi, True, self.prova, self.orologio)

    def test_finito_il_tempo_continua_al_passaggio_dopo(self):
        self.orologio.passo = sentinella.SECONDI_PER_GIRO - 1
        self.assertEqual(self.passo(), [])
        self.assertEqual(self.provati, ["tests/test_a.py", "tests/test_b.py"])
        self.assertIn("giro di oggi finito, 3 fogli in 6 minuti, 0 caduti", self.passo()[0])
        self.assertEqual(self.provati, ["tests/test_a.py", "tests/test_b.py", "tests/test_c.py"])

    def test_se_l_ultimo_foglio_sparisce_il_giro_e_finito_lo_stesso(self):
        self.orologio.passo = sentinella.SECONDI_PER_GIRO - 1
        self.passo()
        (self.copia / "tests" / "test_c.py").unlink()
        self.assertEqual(self.passo(), [])
        self.assertTrue(self.stato()["finito"])
        self.assertEqual(self.provati, ["tests/test_a.py", "tests/test_b.py"])

    def test_una_copia_senza_fogli_non_e_un_giro_finito(self):
        for foglio in (self.copia / "tests").glob("test_*.py"):
            foglio.unlink()
        self.assertEqual(self.passo(), [])
        self.assertFalse((self.casa / "runs" / sentinella.STATO).exists())

    def test_col_posto_occupato_o_il_computer_carico_smette_e_lo_dice_una_volta(self):
        aspetto = "Sentinella del recinto: aspetto che il computer si liberi ({}); oggi ho guardato 0 fogli, poi riprendo dal prossimo."
        with load_guard.slot("suite", lower=False):
            self.assertEqual(self.passo(), [aspetto.format("sta girando un'altra suite di prove")])
        with mock.patch.object(load_guard, "busy_reason", side_effect=[None, "carico alto (13.1 su 12)"]):
            self.assertEqual(self.passo(), [aspetto.format("carico alto (13.1 su 12)")])
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (14.2 su 12)"):
            self.assertEqual(self.passo(), [])  # il motivo è lo stesso, cambiano solo i numeri: già detto
        self.assertEqual(self.provati, [])
        self.assertEqual(len(self.copie), 2)  # già carico in partenza: nemmeno la copia
        self.passo()
        self.assertEqual(len(self.provati), 3)  # il posto è tornato libero

    def test_le_durate_non_entrano_nella_stima_della_coda(self):
        with mock.patch("tools.stima_coda.registra") as registra:
            self.passo()
        self.assertEqual({c.args[0] for c in registra.call_args_list}, {"sentinella"})

    def test_uno_stato_rovinato_riparte_da_zero(self):
        stato = self.casa / "runs" / sentinella.STATO
        stato.parent.mkdir(parents=True)
        for rovinato in ("{", "[]", "{}"):
            with self.subTest(rovinato=rovinato):
                stato.write_text(rovinato, encoding="utf-8")
                self.provati.clear()
                self.passo()
                self.assertEqual(len(self.provati), 3)

    def test_dove_non_tocca_a_lei_non_fa_niente(self):
        self.assertEqual(sentinella.passo(self.casa, "20261223", False, self.prova), [])
        with mock.patch.dict(sentinella.os.environ, {"LOAD_GUARD_OFF": "1"}):
            self.assertEqual(self.passo(), [])
        with mock.patch.object(sentinella.sistema, "nome", return_value="linux"):
            self.assertEqual(self.passo(), [])
        self.assertEqual((self.provati, self.copie), ([], []))

    def test_recinto_mancante_avvisa_una_volta(self):
        manca = mock.Mock(side_effect=recinto.RecintoMancante("qui non c'è"))
        for _ in range(2):
            righe = sentinella.passo(self.casa, "20261223", True, manca, self.orologio)
            self.assertEqual(righe, ["Sentinella del recinto: il recinto non si accende (qui non c'è)."])
        self.assertEqual(len(self.partiti), 1)


class AGiorni(Base):
    """Quattro fogli e un orologio finto: ogni chiamata a `giorno` è un passaggio della sentinella."""

    def setUp(self):
        super().setUp()
        for nome in ("test_a.py", "test_b.py", "test_c.py", "test_d.py"):
            self.foglio(nome)
        self.orologio = Orologio()
        self.provati = []

    def prova(self, foglio, _copia):
        self.provati.append(foglio.removeprefix("tests/test_").removesuffix(".py"))
        self.orologio.ora += self.orologio.passo
        return "PermissionError: /bin/ps\n" if "raise" in (self.copia / foglio).read_text(encoding="utf-8") else None

    def giorno(self, oggi, quanti=100):
        """Un passaggio solo, col tempo per `quanti` fogli; quelli guardati, in ordine."""
        self.provati.clear()
        self.orologio.passo = sentinella.SECONDI_PER_GIRO / quanti
        self.righe = sentinella.passo(self.casa, oggi, True, self.prova, self.orologio)
        return "".join(self.provati)

    def date_dei_fogli(self):
        return {foglio.removeprefix("tests/test_").removesuffix(".py"): voce["guardato"]
                for foglio, voce in self.stato()["fogli"].items()}


class PrimaINuoviPoiRiprende(AGiorni):
    """S22f: un foglio nato ieri non aspetta il suo turno in ordine alfabetico, e un giorno corto non riparte dal primo."""

    def test_un_foglio_nuovo_che_cade_si_guarda_per_primo_e_l_avviso_lo_nomina(self):
        self.giorno("20261223")
        self.foglio("test_z.py", CADE)
        self.assertEqual(self.giorno("20261224", quanti=1), "z")
        self.assertIn("tests/test_z.py cade nel recinto", self.righe[0])
        self.assertIn("cade la prova test_z", notifica_mac.titolo_e_testo(self.partiti[0])[1])

    def test_anche_un_foglio_cambiato_passa_davanti(self):
        self.giorno("20261223")
        self.foglio("test_c.py", VERDE + "\n")
        self.assertEqual(self.giorno("20261224"), "cabd")
        self.assertEqual(self.giorno("20261225"), "abcd")  # guardato: non è più una novità

    def test_un_foglio_nuovo_si_vede_anche_se_il_primo_giro_non_e_mai_finito(self):
        self.assertEqual(self.giorno("20261223", quanti=1), "a")
        self.foglio("test_z.py")
        self.assertEqual(self.giorno("20261224"), "zbcda")

    def test_fermata_a_meta_riprende_dal_foglio_dopo(self):
        self.assertEqual(self.giorno("20261223", quanti=2), "ab")
        self.assertEqual(self.date_dei_fogli(), {"a": "20261223", "b": "20261223", "c": "", "d": ""})
        self.assertEqual(self.giorno("20261224", quanti=1), "c")
        self.assertEqual(self.giorno("20261224", quanti=2), "da")
        self.assertEqual(self.giorno("20261225", quanti=2), "ba")
        self.assertEqual(self.date_dei_fogli(), {"a": "20261225", "b": "20261225", "c": "20261224", "d": "20261224"})

    def test_ucciso_mentre_guarda_un_foglio_lo_riguarda_e_non_riparte_dal_primo(self):
        def uccisa(foglio, copia):
            if foglio == "tests/test_c.py":
                raise KeyboardInterrupt
            return self.prova(foglio, copia)

        with self.assertRaises(KeyboardInterrupt):
            sentinella.passo(self.casa, "20261223", True, uccisa, self.orologio)
        self.assertEqual(self.giorno("20261223"), "cd")

    def test_un_foglio_tolto_esce_dal_registro(self):
        self.giorno("20261223")
        (self.copia / "tests" / "test_b.py").unlink()
        self.assertEqual(self.giorno("20261224"), "acd")
        self.assertEqual(set(self.date_dei_fogli()), {"a", "c", "d"})

    def test_il_registro_di_prima_dell_ordine_vale_ancora(self):
        stato = self.casa / "runs" / sentinella.STATO
        stato.parent.mkdir(parents=True)
        vecchio = {"giorno": "20261223", "fatti": ["tests/test_a.py"], "caduti": [], "secondi": 3, "finito": False}
        stato.write_text(json.dumps(vecchio), encoding="utf-8")
        self.assertEqual(self.giorno("20261223"), "bcd")
        self.assertEqual(self.giorno("20261224"), "abcd")

    def test_un_registro_con_i_fogli_rovinati_riparte_da_zero(self):
        stato = self.casa / "runs" / sentinella.STATO
        for fogli in ([], {"tests/test_a.py": 3}, {"tests/test_a.py": {"impronta": "x"}},
                      {"tests/test_a.py": {"impronta": "x", "guardato": "ieri"}},
                      {"tests/test_a.py": {"impronta": None, "guardato": "20261222"}}):
            with self.subTest(fogli=fogli):
                stato.parent.mkdir(parents=True, exist_ok=True)
                stato.write_text(json.dumps({"giorno": "20261222", "fogli": fogli}), encoding="utf-8")
                self.assertEqual(self.giorno("20261223"), "abcd")

    def test_con_un_passaggio_corto_al_giorno_il_giro_si_chiude_nei_giorni_promessi(self):
        for numero in range(60):
            self.foglio(f"test_n{numero:02}.py")  # con a, b, c, d sono 64: dieci al giorno bastano per sette giorni
        primo = date(2026, 12, 1)
        for passato in range(21):
            self.foglio("test_nuovo.py", VERDE + f"# {passato}\n")  # e ogni giorno un foglio cambia
            oggi = (primo + timedelta(days=passato)).strftime("%Y%m%d")
            self.giorno(oggi, quanti=10)
            self.assertEqual(self.righe, [])
            limite = (primo + timedelta(days=passato - sentinella.GIORNI_PER_GIRO)).strftime("%Y%m%d")
            if passato >= sentinella.GIORNI_PER_GIRO:
                self.assertGreaterEqual(min(self.date_dei_fogli().values()), limite)
        self.assertEqual(self.partiti, [])

    def test_se_il_giro_non_si_chiude_nei_giorni_promessi_avvisa_una_volta(self):
        self.giorno("20261201", quanti=1)  # gli altri tre non li ha guardati mai: per loro si conta da oggi
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (13.0 su 12)"):
            for giorno in range(2, 10):
                self.giorno(f"202612{giorno:02}")
                self.assertEqual(len(self.righe), 1, self.righe)  # solo «aspetto»: fino al settimo giorno va bene
            self.assertEqual(self.partiti, [])
            for giorno in (10, 11):
                self.giorno(f"202612{giorno}")
                self.assertIn("4 fogli di prove aspettano da più di 7 giorni", self.righe[0])
        titolo, testo = notifica_mac.titolo_e_testo(self.partiti[0])
        self.assertIn("NON riuscito: guardare tutte le prove", titolo)
        self.assertIn("Tu: lascia il Mac acceso", testo)
        self.assertEqual(len(self.partiti), 1)

    def test_un_mac_spento_per_giorni_non_e_un_giro_troppo_lungo(self):
        self.giorno("20261201")
        self.assertEqual(self.giorno("20261220"), "abcd")
        self.assertEqual((len(self.righe), self.partiti), (1, []))


class UnAvvisoPerOgniFoglioCaduto(AGiorni):
    """S22g: due fogli fermati dallo stesso tipo di errore sono due guasti; tanti fogli caduti insieme sono un avviso solo."""

    def prova(self, foglio, _copia):
        super().prova(foglio, _copia)
        testo = (self.copia / foglio).read_text(encoding="utf-8")
        return f"PermissionError: [Errno 1] Operation not permitted: '/casa/{foglio}'\n" if "raise" in testo else None

    def avvisi(self):
        return [notifica_mac.titolo_e_testo(comando)[1] for comando in self.partiti]

    def test_un_foglio_nuovo_che_cade_come_un_altro_di_ieri_avvisa_con_il_suo_nome(self):
        self.foglio("test_b.py", CADE)
        self.giorno("20261223")
        self.assertIn("cade la prova test_b (", self.avvisi()[0])
        self.foglio("test_z.py", CADE)
        self.assertEqual(self.giorno("20261224", quanti=1), "z")
        self.assertEqual(len(self.partiti), 2)
        self.assertIn("cade la prova test_z (PermissionError", self.avvisi()[1])
        self.giorno("20261224")  # b è ancora rotto, ma è già stato detto
        self.assertEqual(len(self.partiti), 2)

    def test_lo_stesso_foglio_rotto_per_giorni_e_un_avviso_solo(self):
        self.foglio("test_b.py", CADE)
        for giorno in range(1, 21):
            self.giorno(f"202612{giorno:02}")
            self.assertEqual(self.stato()["caduti"], ["tests/test_b.py"])
        self.assertEqual(len(self.partiti), 1)

    def test_se_torna_dopo_piu_di_sette_giorni_di_silenzio_avvisa_di_nuovo(self):
        self.foglio("test_b.py", CADE)
        for giorno in ("01", "08", "16"):  # mai riparato: nei giorni in mezzo il Mac è rimasto spento
            self.giorno(f"202612{giorno}")
        self.assertEqual(len(self.partiti), 2)  # il giorno 1 e il 16; l'8 sono passati sette giorni giusti
        (self.copia / "tests" / "test_b.py").unlink()
        self.foglio("test_c.py", CADE)
        self.giorno("20261230")
        self.assertEqual(list(self.stato()["segnalati"].values()), ["20261230"])  # quello scaduto non resta nel registro

    def test_un_foglio_riparato_che_si_rompe_di_nuovo_avvisa_di_nuovo(self):
        for giorno in range(1, 21):  # rotto il giorno 1, sano il 2, rotto dal 3 in poi
            self.foglio("test_b.py", VERDE if giorno == 2 else CADE)
            self.giorno(f"202612{giorno:02}")
            self.assertEqual(len(self.partiti), 1 if giorno < 3 else 2, f"giorno {giorno}")
        self.assertIn("cade la prova test_b (PermissionError", self.avvisi()[1])

    def test_un_foglio_riparato_non_fa_ridire_gli_altri(self):
        for nome in ("test_a.py", "test_ab.py", "test_b.py"):
            self.foglio(nome, CADE)
        self.giorno("20261201")
        self.foglio("test_a.py", VERDE)
        self.giorno("20261202")
        self.assertEqual(sorted(causa.split(":")[0] for causa in self.stato()["segnalati"]), ["tests/test_ab.py", "tests/test_b.py"])
        self.foglio("test_a.py", CADE)
        self.giorno("20261203")
        self.assertEqual(len(self.partiti), 2)
        self.assertIn("cade la prova test_a (", self.avvisi()[1])

    def test_l_avviso_rimasto_indietro_col_mac_spento_a_lungo_non_si_ripete(self):
        self.foglio("test_a.py", CADE)
        self.giorno("20261201", quanti=2)  # il Mac si spegne a metà giro, prima dell'avviso
        self.assertEqual(self.partiti, [])
        self.giorno("20261212")  # l'avviso parte adesso; poi, nello stesso giorno, il foglio cade ancora
        self.assertEqual(self.stato()["caduti"], ["tests/test_a.py"])
        self.assertEqual(len(self.partiti), 1)

    def test_dieci_fogli_nuovi_caduti_insieme_sono_un_avviso_anche_in_piu_passaggi(self):
        self.giorno("20261223")
        for numero in range(10):
            self.foglio(f"test_n{numero}.py", CADE)
        self.giorno("20261224", quanti=4)
        self.giorno("20261224", quanti=4)
        self.assertEqual(self.partiti, [])  # ne mancano ancora due
        self.giorno("20261224", quanti=4)
        self.giorno("20261224")
        self.assertEqual(len(self.partiti), 1)
        self.assertIn("cadono 10 prove: test_n0, test_n1, test_n2, test_n3, test_n4 e altre 5 (la prima: Perm", self.avvisi()[0])

    def test_dieci_fogli_vecchi_caduti_insieme_sono_un_avviso_a_fine_giro(self):
        for numero in range(10):
            self.foglio(f"test_n{numero}.py", CADE)
        self.giorno("20261223", quanti=9)
        self.assertEqual(self.partiti, [])
        self.giorno("20261223", quanti=9)
        self.assertEqual(len(self.partiti), 1)
        self.assertIn("cadono 10 prove", self.avvisi()[0])

    def test_i_nuovi_si_dicono_subito_i_vecchi_a_fine_giro(self):
        self.giorno("20261223")
        self.foglio("test_z.py", CADE)
        vecchia = self.prova
        self.prova = lambda foglio, copia: vecchia(foglio, copia) or ("OSError: x\n" if foglio == "tests/test_a.py" else None)
        self.giorno("20261224", quanti=2)
        self.assertEqual(self.provati, ["z", "a"])
        self.assertEqual(len(self.partiti), 1)
        self.assertNotIn("test_a", self.avvisi()[0])
        self.giorno("20261224")
        self.assertIn("cade la prova test_a (OSError", self.avvisi()[1])

    def test_se_il_giro_non_finisce_lo_dice_il_giorno_dopo_anche_col_mac_occupato(self):
        self.foglio("test_a.py", CADE)
        self.giorno("20261223", quanti=2)
        self.assertEqual(self.partiti, [])
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (13.0 su 12)"):
            self.giorno("20261224")
        self.assertIn("cade la prova test_a (", self.avvisi()[0])
        self.giorno("20261224")
        self.assertEqual(len(self.partiti), 1)

    def test_chi_aspetta_l_avviso_passa_al_giorno_dopo_e_i_nuovi_stanno_davanti(self):
        for nome in "abcdef":
            self.foglio(f"test_{nome}.py", CADE)
        with mock.patch.object(notifica_mac, "manda", return_value=False):
            self.giorno("20261223")
            self.foglio("test_z.py", CADE)
            self.giorno("20261224", quanti=1)
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (13.0 su 12)"):
            self.giorno("20261225")
        self.assertIn("cadono 7 prove: test_z, test_a, test_b, test_c, test_d e altre 2 (", self.avvisi()[0])

    def test_un_avviso_che_non_parte_si_riprova(self):
        self.foglio("test_b.py", CADE)
        with mock.patch.object(notifica_mac, "manda", return_value=False):
            self.giorno("20261223")
        self.assertEqual(self.stato()["segnalati"], {})
        self.assertEqual(self.giorno("20261223"), "")  # il giro è finito: riprova solo l'avviso
        self.assertEqual(len(self.partiti), 1)
        self.giorno("20261223")
        self.assertEqual(len(self.partiti), 1)

    def test_un_foglio_riparato_prima_dell_avviso_non_si_dice_piu(self):
        self.foglio("test_b.py", CADE)
        with mock.patch.object(notifica_mac, "manda", return_value=False):
            self.giorno("20261223")
            self.foglio("test_b.py", VERDE)
            self.giorno("20261224")
        self.giorno("20261224")
        self.assertEqual(self.partiti, [])

    def test_un_foglio_che_fa_morire_la_pulizia_alla_terza_conta_come_caduto_e_non_blocca_gli_altri(self):
        self.giorno("20261223")
        self.foglio("test_n.py")
        vecchia = self.prova

        def uccide(foglio, copia):
            vecchia(foglio, copia)
            if foglio == "tests/test_n.py":
                raise KeyboardInterrupt

        self.prova = uccide
        for giorno in ("20261224", "20261225"):  # il conto passa anche al giorno dopo
            with self.assertRaises(KeyboardInterrupt):
                self.giorno(giorno)
        self.assertEqual(self.giorno("20261225"), "abcd")
        self.assertEqual(len(self.partiti), 1)
        self.assertIn("cade la prova test_n (la pulizia si è fermata 2 volte", self.avvisi()[0])

    def test_se_manca_il_recinto_o_il_posto_e_preso_il_foglio_non_c_entra(self):
        vecchia = self.prova
        self.prova = mock.Mock(side_effect=recinto.RecintoMancante("qui non c'è"))
        for _ in range(4):
            self.giorno("20261223")
        with load_guard.slot("suite", lower=False):
            for _ in range(4):
                self.giorno("20261223")
        self.prova = vecchia
        self.assertEqual(self.giorno("20261223"), "abcd")
        self.assertEqual((self.stato()["caduti"], self.stato()["in_corso"]), ([], {}))

    def test_un_registro_con_gli_avvisi_rovinati_riparte_da_zero(self):
        stato = self.casa / "runs" / sentinella.STATO
        self.foglio("test_b.py", CADE)
        for rovinato in ({"segnalati": {"x": "ieri"}}, {"segnalati": []}, {"da_dire": {"x": {"errore": "e"}}},
                         {"da_dire": {"x": {"errore": 1, "causa": "c"}}}, {"in_corso": {"tests/test_a.py": "due"}}):
            with self.subTest(rovinato=rovinato):
                stato.parent.mkdir(parents=True, exist_ok=True)
                stato.write_text(json.dumps({"giorno": "20261222", **rovinato}), encoding="utf-8")
                self.assertEqual(self.giorno("20261223"), "abcd")


class NellaPulizia(unittest.TestCase):
    def test_e_una_fase_e_scrive_nel_registro(self):
        fase = dict(pulizia_tutta.FASI)["sentinella del recinto"]
        with mock.patch.object(sentinella, "passo", return_value=["riga"]) as passo, \
                mock.patch.object(pulizia_tutta.pulizia_automatica, "registra") as registra:
            self.assertEqual(fase(Path("x"), "20261223", False, None), [])
            passo.assert_not_called()
            self.assertEqual(fase(Path("x"), "20261223", True, None), ["riga"])
        registra.assert_called_once_with(Path("x"), ["riga"])


if __name__ == "__main__":
    unittest.main()
