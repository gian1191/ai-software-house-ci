"""O12: il programmino che chiede a Oracle la macchina gratuita. Qui l'attrezzo di Oracle è finto."""
import fcntl
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tools import oracle_posto as op

SEGRETO = "CHIAVEFINTARICONOSCIBILE"
CONTO = f"ocid1.tenancy.oc1..{SEGRETO}conto"
ADESSO = datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)
A1 = "VM.Standard.A1.Flex"
SOTTO = f"ocid1.compartment.oc1..{SEGRETO}sotto"
ESAURITI = ("InternalError", "Out of host capacity.", 500)


def esito(dati=None, codice=0, errore=""):
    # L'attrezzo vero, quando l'elenco è vuoto, non scrive niente.
    uscita = json.dumps({"data": dati}) if dati else ""
    return subprocess.CompletedProcess([], codice, uscita, errore)


def rifiuto(codice, messaggio, stato):
    corpo = {"code": codice, "message": messaggio, "status": stato, "opc-request-id": SEGRETO}
    return esito(codice=1, errore=f"Warning: {SEGRETO}\nServiceError:\n{json.dumps(corpo, indent=4)}\n")


def troppe():
    # Così risponde l'attrezzo vero (3.99.1) a un 429: «TransientServiceError».
    corpo = {"code": "TooManyRequests", "message": SEGRETO, "status": 429}
    return esito(codice=1, errore=f"Warning: {SEGRETO}\nTransientServiceError:\n{json.dumps(corpo, indent=4)}\n")


def guasto(codice, stato, messaggio="Internal error occurred"):
    # Un guasto di Oracle come lo può scrivere l'attrezzo vero: «TransientServiceError», con il numero della risposta.
    corpo = {"code": codice, "message": f"{messaggio} {SEGRETO} {CONTO}", "status": stato}
    return esito(codice=1, errore=f"Warning: {SEGRETO}\nTransientServiceError:\n{json.dumps(corpo, indent=4)}\n")


def senza_rete(nome="RequestException"):
    # Così risponde l'attrezzo vero a porta chiusa, nome che non si trova, linea che cade o Oracle muto
    # («RequestException») e quando la chiamata non riceve proprio risposta («ConnectTimeout»).
    corpo = {"message": f"The request timed out. {SEGRETO} {CONTO}", "target_service": "CLI"}
    return esito(codice=1, errore=f"Warning: {SEGRETO}\n{nome}:\n{json.dumps(corpo, indent=4)}\n")


def macchina(nome=op.NOME, stato="RUNNING", forma=A1):
    return {"display-name": nome, "lifecycle-state": stato, "shape": forma, "id": f"ocid1.instance.{SEGRETO}",
            "availability-domain": "Xy:EU-MILAN-1-AD-1", "compartment-id": CONTO}


def dischi(*misure, stato="AVAILABLE"):
    return esito([{"id": f"ocid1.volume.{SEGRETO}{n}", "size-in-gbs": gb, "lifecycle-state": stato}
                  for n, gb in enumerate(misure)])


def sottocartelle(*stati):
    return esito([{"id": SOTTO, "name": SEGRETO, "lifecycle-state": stato} for stato in stati])


def copia(giorni, stato="AVAILABLE", disco="ocid1.bootvolume.x", nome=None):
    quando = ADESSO - timedelta(days=giorni)
    return {"id": f"ocid1.bootvolumebackup.{giorni}", "display-name": nome or f"{op.NOME_COPIA}{giorni}",
            "lifecycle-state": stato, "time-created": quando.isoformat(), "boot-volume-id": disco}


class Finto:
    """L'attrezzo «oci» finto: risponde secondo il comando e ricorda tutto quello che gli viene chiesto."""

    def __init__(self, *lanci, **cambi):
        self.lanci = list(lanci)
        self.chiamate = []
        self.opzioni = []
        self.risposte = {
            "iam region-subscription list": esito([{"region-name": "eu-parigi-1", "is-home-region": False},
                                                   {"region-name": "eu-milan-1", "is-home-region": True}]),
            "iam availability-domain list": esito([{"compartment-id": CONTO, "name": "Xy:EU-MILAN-1-AD-1"}]),
            "compute image list": esito([{"id": "ocid1.image.x"}]),
            "network subnet list": esito([{"id": "ocid1.subnet.chiusa", "prohibit-public-ip-on-vnic": True},
                                          {"id": "ocid1.subnet.x", "prohibit-public-ip-on-vnic": False}]),
            "compute instance list": esito(),
            "compute boot-volume-attachment list": esito([{"boot-volume-id": "ocid1.bootvolume.x"}]),
            "iam compartment list": esito(),
            "bv boot-volume list": esito(),
            "bv volume list": esito(),
            "bv boot-volume-backup list": esito(),
            "bv backup list": esito(),
            "bv boot-volume-backup create": esito({"id": "ocid1.bootvolumebackup.nuova"}),
            "bv boot-volume-backup delete": esito(),
            **{nome.replace("_", " ").replace("  ", "-"): r for nome, r in cambi.items()},
        }

    def __call__(self, comando, **opzioni):
        self.chiamate.append(comando)
        self.opzioni.append(opzioni)
        parti = comando[comando.index("--no-retry") + 1:]
        if parti[0] == "--region":
            parti = parti[2:]
        nome = " ".join(parti[:3])
        risposta = self.lanci.pop(0) if nome == "compute instance launch" else self.risposte[nome]
        if isinstance(risposta, dict):  # una risposta per ogni cartella del conto
            risposta = risposta.get(comando[comando.index("--compartment-id") + 1], esito())
        if isinstance(risposta, list):
            risposta = risposta.pop(0)
        if isinstance(risposta, BaseException):
            raise risposta
        return risposta

    def quante(self, nome):
        return [c for c in self.chiamate if nome in " ".join(c)]


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.cartella = Path(temporanea.name)
        self.chiave = self.cartella / "chiave.pub"
        self.chiave.write_text(f"ssh-ed25519 {SEGRETO}\n", encoding="utf-8")
        self.pause = []
        self.avvisi = []
        self.adesso = ADESSO
        self.avviso_parte = None  # quello che risponde l'avviso: False vuol dire «non è partito»

    def lancia(self, finto, *argomenti, dormi=None):
        uscita = io.StringIO()
        if "copia" not in argomenti and "--chiave-pubblica" not in argomenti:
            argomenti = (*argomenti, "--chiave-pubblica", str(self.chiave))
        with redirect_stdout(uscita), redirect_stderr(uscita), \
                mock.patch.object(op.sistema, "cartella_registri", return_value=self.cartella):
            codice = op.main(list(argomenti), esegui=finto, dormi=dormi or self.pause.append,
                             avvisa=lambda *a: self.avvisi.append(a) or self.avviso_parte, adesso=lambda: self.adesso)
        registro = self.cartella / op.REGISTRO
        self.scritto = uscita.getvalue() + (registro.read_text(encoding="utf-8") if registro.exists() else "")
        # In ogni prova: niente chiavi e niente codici del conto, né a video, né nel registro, né nell'avviso.
        for testo in (self.scritto, str(self.avvisi)):
            self.assertNotIn(SEGRETO, testo)
            self.assertNotIn("ocid1.", testo)
        return codice


class ChiediTest(Base):
    def test_creata_avvisa_una_volta_e_si_ferma(self):
        finto = Finto(esito(macchina(stato="PROVISIONING")))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [])
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("la macchina Oracle c'è", self.avvisi[0][0])
        self.assertIn("compute instance launch", " ".join(finto.chiamate[-1]))

    def test_il_comando_chiede_solo_la_misura_gratuita(self):
        finto = Finto(esito(macchina(stato="PROVISIONING")))
        self.lancia(finto, "--profilo", "CASA")
        lancio = finto.chiamate[-1]
        self.assertEqual(lancio[:6], ["oci", "--profile", "CASA", "--no-retry", "--region", "eu-milan-1"])
        coppie = dict(zip(lancio[9::2], lancio[10::2], strict=True))
        self.assertEqual(coppie["--shape"], A1)
        self.assertEqual(json.loads(coppie["--shape-config"]), {"ocpus": 2, "memoryInGBs": 12})
        self.assertEqual(coppie["--compartment-id"], CONTO)
        self.assertEqual(coppie["--boot-volume-size-in-gbs"], "50")  # il disco contato è proprio quello chiesto
        self.assertEqual(coppie["--image-id"], "ocid1.image.x")
        self.assertEqual(coppie["--subnet-id"], "ocid1.subnet.x")
        self.assertEqual(coppie["--ssh-authorized-keys-file"], str(self.chiave))
        self.assertEqual(coppie["--display-name"], op.NOME)
        self.assertEqual(finto.opzioni[-1]["stdin"], subprocess.DEVNULL)
        self.assertGreater(finto.opzioni[-1]["timeout"], 0)

    def test_posti_esauriti_riprova_ogni_cinque_minuti_sempre(self):
        esauriti = [rifiuto(*ESAURITI) for _ in range(10)]
        finto = Finto(*esauriti, esito(macchina(stato="PROVISIONING")))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [300] * 10)
        self.assertEqual(len(finto.quante("instance launch")), 11)
        self.assertEqual(len(self.avvisi), 1)
        # Due volte per giro: a video e nel registro.
        self.assertEqual(self.scritto.count("posti esauriti, riprovo fra 5 minuti"), 20)

    def test_con_la_casa_ferma_aspetta_senza_chiedere(self):
        finto = Finto(esito(macchina(stato="PROVISIONING")))
        chiamate = []

        def dorme(_):
            chiamate.append(len(finto.chiamate))

        with mock.patch.object(op.ferma_tutto, "motivo", side_effect=["casa ferma", "casa ferma", ""]):
            self.assertEqual(self.lancia(finto, dormi=dorme), 0)
        self.assertEqual(chiamate, [0, 0])
        self.assertIn("non chiedo niente, casa ferma", self.scritto)

    def test_anche_l_altra_frase_di_posti_esauriti(self):
        altra = rifiuto("InternalError", f"Out of capacity for shape {A1} in availability domain AD-1.", 500)
        self.assertEqual(self.lancia(Finto(altra, esito(macchina()))), 0)
        self.assertEqual(self.pause, [300])

    def test_prova_ogni_zona_prima_di_aspettare(self):
        zone = esito([{"compartment-id": CONTO, "name": n} for n in ("AD-1", "AD-2")])
        finto = Finto(rifiuto(*ESAURITI), esito(macchina()), iam_availability__domain_list=zone)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [])
        self.assertIn("AD-2", finto.chiamate[-1])

    def test_un_altro_errore_si_ferma_e_lo_dice(self):
        # Non passano da soli. Un motivo conosciuto ferma anche se arriva con il numero di un guasto (QuotaExceeded).
        casi = (("NotAuthenticated", 401), ("NotAllowed", 403), ("NotAuthorizedOrNotFound", 404),
                ("InvalidParameter", 400), ("LimitExceeded", 400), ("QuotaExceeded", 500),
                ("MethodNotImplemented", 501), (SEGRETO, 409), ("InternalError", None))
        for codice, stato in casi:
            with self.subTest(codice=codice, stato=stato):
                self.avvisi.clear()
                finto = Finto(rifiuto(codice, f"guasto {SEGRETO}", stato))
                self.assertEqual(self.lancia(finto), 1)
                self.assertEqual(self.pause, [])
                self.assertEqual(len(finto.quante("instance launch")), 1)
                self.assertEqual(len(self.avvisi), 1)
                self.assertTrue(self.avvisi[0][0].startswith("Serve te"))
        self.assertIn("LimitExceeded", self.scritto)

    def test_un_guasto_breve_di_oracle_aspetta_mezz_ora_e_riprova(self):
        casi = (("ServiceUnavailable", 503), ("InternalError", 500), ("BadGateway", 502),
                (None, 500), (None, 502), (None, 503), (None, 504))  # senza codice: una pagina al posto della risposta
        for codice, stato in casi:
            with self.subTest(codice=codice, stato=stato):
                self.pause.clear()
                self.avvisi.clear()
                finto = Finto(guasto(codice, stato), esito(macchina()))
                self.assertEqual(self.lancia(finto), 0)
                self.assertEqual(self.pause, [1800])
                self.assertEqual(len(finto.quante("instance launch")), 2)
                self.assertEqual(len(self.avvisi), 1)  # solo «riuscito»
                self.assertTrue(self.avvisi[0][0].startswith("Riuscito"))
                self.assertIn(f"guasto di Oracle, di solito passa (errore {stato}): riprovo", self.scritto)

    def test_dopo_un_intoppo_il_registro_dice_i_minuti_giusti(self):
        casi = {"troppe richieste": troppe(), "rete": senza_rete(), "guasto": guasto("ServiceUnavailable", 503)}
        for nome, intoppo in casi.items():
            with self.subTest(intoppo=nome):
                (self.cartella / op.REGISTRO).unlink(missing_ok=True)
                self.assertEqual(self.lancia(Finto(intoppo, esito(macchina()))), 0)
                registro = (self.cartella / op.REGISTRO).read_text(encoding="utf-8")
                self.assertIn(": riprovo fra 30 minuti (1 di 48)", registro)
                self.assertNotIn("fra 5 minuti", registro)

    def test_un_guasto_dopo_il_si_non_chiede_una_seconda_macchina(self):
        elenchi = [esito(), esito([macchina(stato="PROVISIONING")])]
        finto = Finto(guasto("InternalError", 500), compute_instance_list=elenchi)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(len(finto.quante("instance launch")), 1)
        self.assertEqual(self.pause, [1800])

    def test_i_guasti_stanno_nello_stesso_tetto_degli_altri_intoppi(self):
        guasti = [guasto("ServiceUnavailable", 503) for _ in range(op.RIPROVE)]
        finto = Finto(troppe(), *guasti)  # il primo è di un altro tipo, l'ultimo (il 49°) è un guasto
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual(self.pause, [1800] * 48)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("48 volte di fila", self.avvisi[0][1])

    def test_errori_che_non_sono_di_oracle(self):
        casi = (esito(codice=2, errore=f"Usage: oci {SEGRETO}"), esito(codice=1, errore="ServiceError:\n{rotto"),
                subprocess.CompletedProcess([], 0, f"non è json {SEGRETO}", ""),
                subprocess.CompletedProcess([], 0, f'["{SEGRETO}"]', ""),
                subprocess.TimeoutExpired(["oci", CONTO], 1, output=SEGRETO), FileNotFoundError(SEGRETO),
                RuntimeError(SEGRETO))
        for guasto in casi:
            with self.subTest(guasto=type(guasto).__name__):
                self.avvisi.clear()
                self.assertEqual(self.lancia(Finto(guasto)), 1)
                self.assertEqual((self.pause, len(self.avvisi)), ([], 1))

    def test_dice_posti_esauriti_solo_se_lo_dice_il_messaggio(self):
        # La frase in un altro campo, o fuori dalla risposta, non basta per riprovare.
        corpo = {"code": "NotAuthenticated", "message": "no", "altro": "Out of host capacity."}
        finto = Finto(esito(codice=1, errore=f"Out of host capacity.\nServiceError:\n{json.dumps(corpo)}"))
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual(self.pause, [])

    def test_troppe_richieste_aspetta_mezz_ora_e_riprova(self):
        finto = Finto(troppe(), troppe(), esito(macchina()))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [1800, 1800])
        self.assertEqual(len(finto.quante("instance launch")), 3)
        self.assertEqual(len(self.avvisi), 1)  # solo «riuscito»
        self.assertTrue(self.avvisi[0][0].startswith("Riuscito"))
        self.assertIn("troppe richieste", self.scritto)
        self.assertIn("(2 di 48)", self.scritto)

    def test_troppe_richieste_si_riconosce_anche_solo_dal_numero(self):
        senza_codice = rifiuto(None, "<html>", 429)
        self.assertEqual(self.lancia(Finto(senza_codice, esito(macchina()))), 0)
        self.assertEqual(self.pause, [1800])

    def test_la_rete_manca_un_attimo_e_non_avvisa(self):
        # Anche durante i preparativi: la zona di casa si aggiunge una volta sola.
        zone = [senza_rete(), esito([{"compartment-id": CONTO, "name": "AD-1"}])]
        finto = Finto(esito(macchina()), iam_availability__domain_list=zone)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [1800])
        self.assertEqual(finto.chiamate[-1].count("--region"), 1)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("manca la rete", self.scritto)

    def test_la_chiamata_senza_risposta_e_rete_che_manca(self):
        finto = Finto(senza_rete("ConnectTimeout"), esito(macchina()))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual((self.pause, len(self.avvisi)), ([1800], 1))
        self.assertIn("manca la rete", self.scritto)

    def test_un_certificato_che_non_va_ferma_subito(self):
        self.assertEqual(self.lancia(Finto(senza_rete("SSLException"))), 1)
        self.assertEqual((self.pause, len(self.avvisi)), ([], 1))

    def test_risposta_persa_dopo_il_si_non_chiede_una_seconda_macchina(self):
        elenchi = [esito(), esito([macchina(stato="PROVISIONING")])]
        finto = Finto(senza_rete(), compute_instance_list=elenchi)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(len(finto.quante("instance launch")), 1)
        self.assertEqual(self.pause, [1800])

    def test_al_tetto_si_ferma_con_un_avviso_solo(self):
        finto = Finto(*(troppe() for _ in range(op.RIPROVE + 1)))
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual((op.RIPROVE, self.pause), (48, [1800] * 48))
        self.assertEqual(len(finto.quante("instance launch")), 49)
        self.assertEqual(len(self.avvisi), 1)
        self.assertTrue(self.avvisi[0][0].startswith("Serve te"))
        self.assertIn("48 volte di fila", self.avvisi[0][1])

    def test_il_tetto_conta_solo_gli_intoppi_di_fila(self):
        intoppi = [senza_rete() for _ in range(op.RIPROVE)]
        finto = Finto(*intoppi, rifiuto(*ESAURITI), troppe(), esito(macchina()))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(self.pause, [1800] * 48 + [300, 1800])

    def test_dopo_un_intoppo_un_errore_vero_ferma_subito(self):
        chiave_sbagliata = rifiuto("NotAuthenticated", "no", 401)
        self.assertEqual(self.lancia(Finto(troppe(), chiave_sbagliata)), 1)
        self.assertEqual((self.pause, len(self.avvisi)), ([1800], 1))

    def test_l_avviso_dice_da_quale_computer(self):
        with mock.patch.object(op.platform, "node", return_value="mac-di-casa"):
            self.lancia(Finto(esito(macchina())))
            self.lancia(Finto(FileNotFoundError(SEGRETO)))
        self.assertEqual(len(self.avvisi), 2)
        for _titolo, testo in self.avvisi:
            self.assertIn("computer «mac-di-casa»", testo)
            self.assertIn("\nTu: ", testo)

    def test_la_frase_finale_resta_nel_registro(self):
        self.lancia(Finto(esito(macchina())))
        registro = (self.cartella / op.REGISTRO).read_text(encoding="utf-8")
        self.assertIn("la macchina Oracle c'è: mi fermo", registro)

    def test_il_comando_chiede_il_sistema_piu_nuovo_e_un_indirizzo_pubblico(self):
        finto = Finto(esito(macchina()))
        self.lancia(finto)
        (sistemi,) = finto.quante("compute image list")
        self.assertIn("--sort-by TIMECREATED --sort-order DESC --limit 1", " ".join(sistemi))
        self.assertIn("--assign-public-ip true", " ".join(finto.chiamate[-1]))

    def test_gli_elenchi_guardano_tutto_il_conto(self):
        # Senza «--all» Oracle dà solo la prima pagina: una macchina in più potrebbe non vedersi.
        finto = Finto(esito(macchina()))
        self.lancia(finto)
        for elenco in ("compute instance list", "network subnet list", "iam compartment list",
                       "bv boot-volume list", "bv volume list"):
            self.assertIn("--all", finto.quante(elenco)[0], elenco)

    def test_la_macchina_creata_ma_gia_spenta_non_vale(self):
        self.assertEqual(self.lancia(Finto(esito(macchina(stato="TERMINATED")))), 1)
        self.assertTrue(self.avvisi[0][0].startswith("Serve te"))

    def test_forma_a_pagamento_rifiutata_prima_di_chiedere(self):
        for forma in ("VM.Standard.E5.Flex", "VM.Standard.A2.Flex", "vm.standard.a1.flex", ""):
            with self.subTest(forma=forma):
                finto = Finto()
                self.assertEqual(self.lancia(finto, "--forma", forma), 1)
                self.assertEqual(finto.chiamate, [])
        self.assertIn("a pagamento", self.scritto)
        with self.assertRaises(op.Fermo):
            op.misure("BM.GPU4.8")

    def test_se_la_macchina_c_e_gia_non_ne_chiede_un_altra(self):
        finto = Finto(compute_instance_list=esito([macchina(stato="STOPPED")]))
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(finto.quante("instance launch"), [])
        self.assertEqual(len(self.avvisi), 1)

    def test_le_sottocartelle_si_rileggono_prima_di_ogni_richiesta(self):
        # La sottocartella con la macchina compare mentre si aspetta.
        finto = Finto(rifiuto(*ESAURITI), iam_compartment_list=[esito(), sottocartelle("ACTIVE")],
                      compute_instance_list={SOTTO: esito([macchina(nome="altra")])})
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual(len(finto.quante("instance launch")), 1)
        self.assertIn("si pagherebbe", self.scritto)

    def test_ricontrolla_prima_di_ogni_richiesta(self):
        elenchi = [esito(), esito([macchina()])]
        finto = Finto(rifiuto(*ESAURITI), compute_instance_list=elenchi)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(len(finto.quante("instance launch")), 1)

    def test_un_altra_macchina_arm_farebbe_pagare(self):
        finto = Finto(compute_instance_list=esito([macchina(nome="altra")]))
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual(finto.quante("instance launch"), [])
        self.assertIn("si pagherebbe", self.scritto)

    def test_una_macchina_arm_in_una_sottocartella_ferma_tutto(self):
        for stato in ("ACTIVE", "INACTIVE", "DELETING"):
            with self.subTest(stato=stato):
                finto = Finto(iam_compartment_list=sottocartelle(stato),
                              compute_instance_list={SOTTO: esito([macchina(nome="altra")])})
                self.assertEqual(self.lancia(finto), 1)
                self.assertEqual(finto.quante("instance launch"), [])
                self.assertIn("si pagherebbe", self.avvisi[-1][1])

    def test_le_sottocartelle_si_chiedono_tutte_anche_quelle_dentro_le_altre(self):
        finto = Finto(esito(macchina()))
        self.lancia(finto)
        (domanda,) = finto.quante("iam compartment list")
        self.assertIn(f"--compartment-id {CONTO} --compartment-id-in-subtree true --access-level ANY",
                      " ".join(domanda))

    def test_una_sottocartella_che_non_si_puo_guardare_ferma_tutto(self):
        vietata = rifiuto("NotAuthorizedOrNotFound", SEGRETO, 404)
        finto = Finto(iam_compartment_list=sottocartelle("ACTIVE"), compute_instance_list={SOTTO: vietata})
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual(finto.quante("instance launch"), [])

    def test_una_sottocartella_cancellata_non_si_guarda(self):
        vietata = rifiuto("NotAuthorizedOrNotFound", SEGRETO, 404)
        finto = Finto(esito(macchina()), iam_compartment_list=sottocartelle("DELETED"),
                      compute_instance_list={SOTTO: vietata})
        self.assertEqual(self.lancia(finto), 0)

    def test_oltre_i_dischi_gratuiti_si_ferma_prima_di_chiedere(self):
        # Il disco della macchina nuova è di 50 GB: con 151 già usati si arriva a 201.
        casi = {"solo dischi di avvio": {"bv_boot__volume_list": dischi(100, 51)},
                "un po' e un po'": {"bv_boot__volume_list": dischi(50), "bv_volume_list": dischi(101)},
                "in una sottocartella": {"iam_compartment_list": sottocartelle("ACTIVE"),
                                         "bv_boot__volume_list": {CONTO: dischi(50), SOTTO: dischi(50)},
                                         "bv_volume_list": {SOTTO: dischi(51)}},
                "rotti o in uscita": {"bv_boot__volume_list": dischi(100, stato="FAULTY"),
                                      "bv_volume_list": dischi(51, stato="TERMINATING")}}
        for nome, cambi in casi.items():
            with self.subTest(nome):
                self.avvisi.clear()
                finto = Finto(**cambi)
                self.assertEqual(self.lancia(finto), 1)
                self.assertEqual(finto.quante("instance launch"), [])
                self.assertEqual((self.pause, len(self.avvisi)), ([], 1))
                self.assertIn("201 GB", self.avvisi[0][1])

    def test_fino_a_duecento_giga_e_gratis(self):
        cancellati = {CONTO: dischi(500, stato="TERMINATED")}
        finto = Finto(esito(macchina()), bv_boot__volume_list=dischi(50, 100), bv_volume_list=cancellati)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(len(finto.quante("instance launch")), 1)

    def test_i_dischi_si_ricontano_prima_di_ogni_richiesta(self):
        finto = Finto(rifiuto(*ESAURITI), bv_volume_list=[dischi(100), dischi(200)])
        self.assertEqual(self.lancia(finto), 1)
        self.assertEqual((self.pause, len(finto.quante("instance launch"))), ([300], 1))

    def test_un_disco_senza_misura_ferma_tutto(self):
        for misura in (None, SEGRETO):
            with self.subTest(misura=misura):
                finto = Finto(bv_volume_list=dischi(misura))
                self.assertEqual(self.lancia(finto), 1)
                self.assertEqual(finto.quante("instance launch"), [])
                self.assertIn("strana", self.avvisi[-1][1])

    def test_macchine_cancellate_o_di_altra_forma_non_contano(self):
        vecchie = esito([macchina(stato="TERMINATED"), macchina(nome="altra", stato="TERMINATING"),
                         macchina(nome="micro", forma="VM.Standard.E2.1.Micro")])
        finto = Finto(esito(macchina()), compute_instance_list=vecchie)
        self.assertEqual(self.lancia(finto), 0)
        self.assertEqual(len(finto.quante("instance launch")), 1)

    def test_due_copie_insieme_la_seconda_esce(self):
        with open(self.cartella / op.TURNO, "w", encoding="utf-8") as prima:
            fcntl.flock(prima, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finto = Finto()
            self.assertEqual(self.lancia(finto), 3)
            self.assertEqual((finto.chiamate, self.avvisi), ([], []))
        self.assertIn("già acceso", self.scritto)
        self.assertEqual(self.lancia(Finto(esito(macchina()))), 0)

    def test_il_turno_resta_preso_mentre_aspetta(self):
        secondi = []

        def dormi(_):
            dentro = Finto()
            with redirect_stdout(io.StringIO()):
                secondi.append(op.main(["--chiave-pubblica", str(self.chiave)], esegui=dentro))
            self.assertEqual(dentro.chiamate, [])

        self.assertEqual(self.lancia(Finto(rifiuto(*ESAURITI), esito(macchina())), dormi=dormi), 0)
        self.assertEqual(secondi, [3])

    def test_chiave_e_profilo_sbagliati_si_fermano_prima(self):
        privata = self.cartella / "chiave"
        privata.write_text(SEGRETO, encoding="utf-8")
        for argomenti in (("--chiave-pubblica", str(privata)), ("--chiave-pubblica", str(self.cartella / "no.pub")),
                          ("--profilo", f"--{SEGRETO}"), ("--profilo", f"a {SEGRETO}")):
            with self.subTest(argomenti=argomenti[0]):
                finto = Finto()
                argomenti = argomenti if argomenti[0] == "--chiave-pubblica" else (
                    f"{argomenti[0]}={argomenti[1]}",)
                self.assertEqual(self.lancia(finto, *argomenti), 1)
                self.assertEqual(finto.chiamate, [])

    def test_quello_che_manca_su_oracle_si_dice(self):
        casi = {"iam_region__subscription_list": "zona di casa", "compute_image_list": "Ubuntu",
                "network_subnet_list": "rete", "iam_availability__domain_list": "strana"}
        for comando, parola in casi.items():
            with self.subTest(comando=comando):
                finto = Finto(**{comando: esito()})
                self.assertEqual(self.lancia(finto), 1)
                self.assertIn(parola, self.avvisi[-1][1])
                self.assertEqual(finto.quante("instance launch"), [])

    def test_fermato_da_tastiera(self):
        self.assertEqual(self.lancia(Finto(rifiuto(*ESAURITI)), dormi=mock.Mock(side_effect=KeyboardInterrupt)), 130)
        self.assertEqual(self.avvisi, [])


class CopiaTest(Base):
    def copia(self, *copie, blocchi=(), **cambi):
        self.finto = Finto(**{"compute_instance_list": esito([macchina()]),
                              "bv_boot__volume__backup_list": esito(list(copie)),
                              "bv_backup_list": esito(list(blocchi)), **cambi})
        codice = self.lancia(self.finto, "copia")
        self.fatte = len(self.finto.quante("boot-volume-backup create"))
        self.tolte = [c[c.index("--boot-volume-backup-id") + 1] for c in self.finto.quante("boot-volume-backup delete")]
        return codice

    def test_la_prima_copia(self):
        self.assertEqual(self.copia(), 0)
        self.assertEqual((self.fatte, self.tolte, self.avvisi), (1, [], []))
        nuova = self.finto.chiamate[-1]
        self.assertIn("ocid1.bootvolume.x", nuova)
        self.assertIn(f"{op.NOME_COPIA}2027-01-20", nuova)

    def test_la_copia_lavora_nella_zona_di_casa(self):
        self.assertEqual(self.copia(), 0)
        for comando in self.finto.chiamate[1:]:
            self.assertEqual(comando[4:6], ["--region", "eu-milan-1"], comando)

    def test_gli_elenchi_delle_copie_guardano_tutto_il_conto(self):
        self.copia()
        for elenco in ("compute instance list", "bv boot-volume-backup list", "bv backup list",
                       "bv boot-volume list", "bv volume list"):
            self.assertIn("--all", self.finto.quante(elenco)[0], elenco)

    def test_la_settimana_ha_mezza_giornata_di_margine(self):
        for giorni, fatte in ((6.4, 0), (6.6, 1)):
            with self.subTest(giorni=giorni):
                self.assertEqual(self.copia(copia(giorni)), 0)
                self.assertEqual(self.fatte, fatte)

    def test_la_copia_con_la_rete_che_manca_si_ferma_e_lo_dice(self):
        # Si lancia ogni giorno: non resta accesa ad aspettare.
        self.assertEqual(self.lancia(Finto(senza_rete()), "copia"), 1)
        self.assertEqual((self.pause, len(self.avvisi)), ([], 1))

    def test_meno_di_una_settimana_non_fa_niente(self):
        self.assertEqual(self.copia(copia(3), copia(10)), 0)
        self.assertEqual((self.fatte, self.tolte), (0, []))

    def test_una_copia_rotta_non_conta_come_copia_della_settimana(self):
        self.assertEqual(self.copia(copia(3, stato="FAULTY"), copia(10)), 0)
        self.assertEqual((self.fatte, self.tolte), (1, []))

    def test_alla_quarta_toglie_la_piu_vecchia_e_poi_copia(self):
        self.assertEqual(self.copia(copia(14), copia(28), copia(7), copia(21)), 0)
        self.assertEqual((self.fatte, self.tolte), (1, ["ocid1.bootvolumebackup.28"]))
        ordine = [" ".join(c) for c in self.finto.chiamate[-2:]]
        self.assertIn("delete", ordine[0])
        self.assertIn("--wait-for-state TERMINATED", ordine[0])
        self.assertIn("create", ordine[1])

    def test_se_togliere_non_riesce_non_copia(self):
        no = rifiuto("NotAuthorizedOrNotFound", SEGRETO, 404)
        self.assertEqual(self.copia(*(copia(g) for g in (7, 14, 21, 28)), bv_boot__volume__backup_delete=no), 1)
        self.assertEqual((self.fatte, len(self.avvisi)), (0, 1))

    def test_le_copie_di_altri_non_si_toccano(self):
        # Contano nel tetto di quattro, ma il programma cancella solo le sue. Neanche quelle rotte degli altri.
        altre = [copia(41, disco="ocid1.bootvolume.altro", stato="FAULTY")]
        self.assertEqual(self.copia(*altre, copia(7), copia(14), copia(21)), 0)
        self.assertEqual((self.fatte, self.tolte), (1, ["ocid1.bootvolumebackup.21"]))
        self.assertEqual(self.copia(copia(40, nome="a mano", stato="FAULTY"), *altre, copia(7), copia(14),
                                    blocchi=[copia(50)]), 1)
        self.assertEqual((self.fatte, self.tolte), (0, []))

    def test_mai_meno_di_due_copie_buone_ne_piu_di_quattro(self):
        def altre(quante):
            return [copia(40 + n, nome="a mano") for n in range(quante)]

        casi = {"una buona": [*altre(3), copia(7)], "due buone": [*altre(2), copia(7), copia(14)],
                "due buone e una che nasce": [*altre(1), copia(7, stato="CREATING"), copia(14), copia(21)],
                "già oltre quattro": [*altre(2), copia(7), copia(14), copia(21)],
                "oltre quattro anche senza la rotta": [*altre(3), copia(1, stato="FAULTY"), copia(7), copia(14)]}
        for nome, copie in casi.items():
            with self.subTest(nome):
                self.avvisi.clear()
                (self.cartella / op.RICORDO).unlink(missing_ok=True)
                self.assertEqual(self.copia(*copie), 1)
                self.assertEqual((self.fatte, self.tolte, len(self.avvisi)), (0, [], 1))
        self.assertIn("due copie buone", self.scritto)

    def test_per_far_posto_toglie_prima_le_sue_copie_rotte(self):
        rotte = [copia(g, stato="FAULTY") for g in (1, 2)]
        self.assertEqual(self.copia(*rotte, copia(7), copia(14), copia(21)), 0)
        self.assertEqual((self.fatte, self.tolte), (1, ["ocid1.bootvolumebackup.1", "ocid1.bootvolumebackup.2"]))
        self.assertIn("copie rotte trovate: 2", self.scritto)
        # Se tolte le rotte manca ancora il posto, per ultima va la buona più vecchia.
        self.assertEqual(self.copia(*rotte[:1], copia(7), copia(14), copia(21), copia(28)), 0)
        self.assertEqual((self.fatte, self.tolte), (1, ["ocid1.bootvolumebackup.1", "ocid1.bootvolumebackup.28"]))

    def test_copie_rotte_per_giorni_non_mandano_via_le_buone(self):
        # La prova del controllore di O12: prima da quattro buone ne restava una.
        for buone in (2, 3, 4):
            with self.subTest(buone=buone):
                sul_conto = [copia(7 * n) for n in range(1, buone + 1)]
                for giorno in range(1, 11):
                    self.assertEqual(self.copia(*sul_conto), 0)
                    self.assertEqual(self.fatte, 1)
                    sul_conto = [c for c in sul_conto if c["id"] not in self.tolte]
                    sul_conto.append({**copia(0, stato="FAULTY"), "id": f"ocid1.bootvolumebackup.rotta{giorno}"})
                    self.assertLessEqual(len(sul_conto), op.COPIE_TENUTE)
                self.assertEqual(len([c for c in sul_conto if c["lifecycle-state"] == "AVAILABLE"]), min(buone, 3))

    def test_le_copie_nelle_sottocartelle_contano_nelle_quattro(self):
        cambi = {"iam_compartment_list": sottocartelle("ACTIVE"),
                 "bv_boot__volume__backup_list": {CONTO: esito([copia(7), copia(14)]),
                                                  SOTTO: esito([copia(40, nome="a mano")])},
                 "bv_backup_list": {SOTTO: esito([copia(50), copia(51)])}}
        self.assertEqual(self.copia(**cambi), 1)
        self.assertEqual((self.fatte, self.tolte), (0, []))

    def test_la_macchina_in_una_sottocartella_si_copia(self):
        dove = esito([{**macchina(), "compartment-id": SOTTO}])
        self.assertEqual(self.copia(iam_compartment_list=sottocartelle("ACTIVE"),
                                    compute_instance_list={SOTTO: dove}), 0)
        (dischi_suoi,) = self.finto.quante("boot-volume-attachment list")
        self.assertEqual(dischi_suoi[dischi_suoi.index("--compartment-id") + 1], SOTTO)
        self.assertEqual(self.fatte, 1)

    def test_oltre_i_dischi_gratuiti_non_copia_e_non_toglie(self):
        copie = [copia(g) for g in (7, 14, 21, 28, 35)]
        self.assertEqual(self.copia(*copie, bv_boot__volume_list=dischi(50), bv_volume_list=dischi(151)), 1)
        self.assertEqual((self.fatte, self.tolte, len(self.avvisi)), (0, [], 1))
        self.assertIn("201 GB", self.avvisi[0][1])
        # La copia non aggiunge dischi: a duecento giusti si fa.
        self.assertEqual(self.copia(bv_boot__volume_list=dischi(50), bv_volume_list=dischi(150)), 0)
        self.assertEqual(self.fatte, 1)

    def test_le_copie_gia_cancellate_non_contano(self):
        self.assertEqual(self.copia(*(copia(g, stato="TERMINATED") for g in range(1, 9))), 0)
        self.assertEqual((self.fatte, self.tolte), (1, []))

    def test_senza_macchina_o_disco_si_ferma(self):
        self.assertEqual(self.lancia(Finto(), "copia"), 1)
        self.assertIn("ancora", self.scritto)
        self.assertEqual(self.copia(compute_boot__volume__attachment_list=esito()), 1)
        self.assertEqual(self.fatte, 0)

    def test_una_data_strana_si_ferma(self):
        strana = {**copia(7), "time-created": SEGRETO}
        self.assertEqual(self.copia(strana), 1)
        self.assertEqual((self.fatte, self.tolte), (0, []))


    def test_i_dischi_delle_sottocartelle_contano_anche_per_la_copia(self):
        cambi = {"iam_compartment_list": sottocartelle("ACTIVE"),
                 "bv_boot__volume_list": {CONTO: dischi(50)}, "bv_volume_list": {SOTTO: dischi(151)}}
        self.assertEqual(self.copia(**cambi), 1)
        self.assertEqual(self.fatte, 0)
        self.assertIn("201 GB", self.avvisi[0][1])

    def test_una_copia_che_sta_nascendo_vale_per_la_settimana(self):
        for stato in ("CREATING", "REQUEST_RECEIVED"):
            with self.subTest(stato=stato):
                self.assertEqual(self.copia(copia(1, stato=stato), copia(10)), 0)
                self.assertEqual(self.fatte, 0)

    def test_dice_quante_copie_buone_restano(self):
        self.assertEqual(self.copia(*(copia(g) for g in (7, 14, 21, 28))), 0)
        self.assertIn("buone rimaste: 3)", self.scritto)

    def test_con_la_copia_della_settimana_i_dischi_non_si_controllano(self):
        self.assertEqual(self.copia(copia(3), bv_volume_list=dischi(201)), 0)
        self.assertEqual((self.fatte, self.avvisi), (0, []))


class CopiaVecchiaTest(Base):
    """O12d: se le copie non riescono da più di due settimane, Titolare lo viene a sapere."""

    copia = CopiaTest.copia

    def giorno(self, quanti, *copie):
        """Un lancio «quanti» giorni dopo ADESSO; le copie restano quelle di prima."""
        self.avvisi.clear()
        self.adesso = ADESSO + timedelta(days=quanti)
        self.assertEqual(self.copia(*copie), 0)
        return [testo for _titolo, testo in self.avvisi]

    def test_una_buona_di_quindici_giorni_avvisa_e_la_copia_si_fa_lo_stesso(self):
        (testo,) = self.giorno(0, copia(15))
        self.assertIn("La copia di scorta non riesce da 15 giorni", testo)
        self.assertIn("\nTu: ", testo)
        self.assertTrue(self.avvisi[0][0].startswith("Serve te"))
        self.assertEqual(self.fatte, 1)
        self.assertIn("la copia di scorta non riesce da 15 giorni", self.scritto)

    def test_fino_a_quattordici_giorni_non_avvisa(self):
        for giorni in (7, 13, 14):
            with self.subTest(giorni=giorni):
                self.assertEqual(self.giorno(0, copia(giorni)), [])

    def test_conta_la_buona_piu_nuova_non_le_rotte_ne_quelle_che_nascono(self):
        for stato in ("FAULTY", "CREATING", "REQUEST_RECEIVED"):
            with self.subTest(stato=stato):
                (self.cartella / op.RICORDO).unlink(missing_ok=True)
                (testo,) = self.giorno(0, copia(30), copia(20), copia(1, stato=stato))
                self.assertIn("da 20 giorni", testo)

    def test_al_massimo_un_avviso_ogni_sette_giorni(self):
        sul_conto = (copia(15), copia(1, stato="FAULTY"))
        avvisati = [giorno for giorno in range(16) if self.giorno(giorno, *sul_conto)]
        self.assertEqual(avvisati, [0, 7, 14])

    def test_un_avviso_non_partito_si_riprova_il_giorno_dopo(self):
        self.avviso_parte = False
        self.assertEqual(len(self.giorno(0, copia(15))), 1)
        self.avviso_parte = True
        self.assertEqual(len(self.giorno(1, copia(15))), 1)
        self.assertEqual(self.giorno(2, copia(15)), [])

    def test_senza_nessuna_buona_conta_dal_primo_giorno_che_lo_vede(self):
        rotta = copia(0, stato="FAULTY")
        self.assertEqual(self.giorno(0), [])
        self.assertEqual(self.giorno(14, rotta), [])
        (testo,) = self.giorno(15, rotta)
        self.assertIn("da 15 giorni", testo)
        # Arriva una buona: si ricomincia a contare da capo.
        self.assertEqual(self.giorno(22, copia(-21)), [])
        self.assertEqual(self.giorno(30, rotta), [])
        self.assertEqual(len(self.giorno(46, rotta)), 1)

    def test_un_ricordo_rovinato_o_nel_futuro_non_zittisce(self):
        domani = (ADESSO + timedelta(days=400)).date().isoformat()
        for scritto in ("{rotto", "[]", '{"ultimo_avviso": 3, "senza_buone_da": "ieri"}',
                        json.dumps({"ultimo_avviso": domani})):
            with self.subTest(scritto=scritto):
                (self.cartella / op.RICORDO).write_text(scritto, encoding="utf-8")
                self.assertEqual(len(self.giorno(0, copia(15))), 1)
                self.assertEqual(self.giorno(0, copia(15)), [])


class CopiaFermaTest(Base):
    """O50: se la copia non si fa, o non si riesce a guardare, l'avviso è uno solo e dice «non so»."""

    copia = CopiaTest.copia

    def giorno(self, quanti, *copie, **cambi):
        """Un lancio «quanti» giorni dopo ADESSO. Torna (codice, testi degli avvisi partiti)."""
        self.avvisi.clear()
        self.adesso = ADESSO + timedelta(days=quanti)
        return self.copia(*copie, **cambi), [testo for _titolo, testo in self.avvisi]

    def test_un_anno_di_copie_non_passa_mai_quattro(self):
        sul_conto = []
        for giorno in range(365):
            self.assertEqual(self.giorno(giorno, *sul_conto), (0, []))
            sul_conto = [c for c in sul_conto if c["id"] not in self.tolte]
            if self.fatte:
                sul_conto.append(copia(-giorno))
            self.assertLessEqual(len(sul_conto), 4)
        self.assertEqual(len(sul_conto), 4)
        piu_vecchia = ADESSO + timedelta(days=364) - min(datetime.fromisoformat(c["time-created"]) for c in sul_conto)
        self.assertLessEqual(piu_vecchia, timedelta(days=28))

    def test_se_non_riesce_a_guardare_dice_non_so_una_volta_sola(self):
        casi = {"rete": {"iam_region-subscription_list": senza_rete()},
                "permesso": {"bv_boot__volume__backup_list": rifiuto("NotAuthorizedOrNotFound", SEGRETO, 404)},
                "illeggibile": {"bv_backup_list": subprocess.CompletedProcess([], 0, f"{{{SEGRETO}", "")},
                "strana": {"bv_boot__volume__backup_list": esito([SEGRETO])},
                "futuro": {"bv_boot__volume__backup_list": esito([copia(-30)])}}
        for nome, cambi in casi.items():
            with self.subTest(nome):
                (self.cartella / op.RICORDO).unlink(missing_ok=True)
                codice, (testo,) = self.giorno(0, **cambi)
                self.assertEqual((codice, self.fatte), (1, 0))
                self.assertIn("Non so se le copie di scorta vanno bene", testo)
                self.assertIn("\nTu: ", testo)
                self.assertEqual([len(self.giorno(g, **cambi)[1]) for g in range(1, 8)], [0] * 6 + [1])

    def test_un_motivo_diverso_avvisa_subito(self):
        self.giorno(0, **{"iam_region-subscription_list": senza_rete()})
        self.assertEqual(len(self.giorno(1, compute_instance_list=esito())[1]), 1)
        self.assertEqual(self.giorno(2, **{"iam_region-subscription_list": senza_rete()}), (1, []))

    def test_un_avviso_non_partito_si_riprova_e_un_ricordo_rovinato_non_zittisce(self):
        senza = {"compute_instance_list": esito()}
        self.avviso_parte = False
        self.assertEqual(len(self.giorno(0, **senza)[1]), 1)
        self.avviso_parte = None
        self.assertEqual(len(self.giorno(1, **senza)[1]), 1)
        (self.cartella / op.RICORDO).write_text('{"fermi": 3}', encoding="utf-8")
        self.assertEqual(len(self.giorno(2, **senza)[1]), 1)

    def test_l_avviso_di_copia_vecchia_resta_segnato(self):
        self.assertEqual(len(self.giorno(0, copia(15))[1]), 1)
        self.giorno(1, compute_instance_list=esito())
        self.assertEqual(self.giorno(2, copia(15)), (0, []))


class AvvioTest(Base):
    def test_l_aiuto_dice_di_accenderlo_su_un_computer_solo(self):
        with redirect_stdout(io.StringIO()) as uscita, self.assertRaises(SystemExit):
            op.main(["--help"])
        self.assertIn("un computer solo", " ".join(uscita.getvalue().split()))

    def test_l_aiuto_dice_ogni_quanto_riprova(self):
        with redirect_stdout(io.StringIO()) as uscita, self.assertRaises(SystemExit):
            op.main(["--help"])
        aiuto = " ".join(uscita.getvalue().split())
        self.assertIn("Con i posti esauriti riprova ogni 5 minuti", aiuto)
        self.assertIn("Dopo «troppe richieste», senza rete o con un guasto di Oracle aspetta 30 minuti", aiuto)

    def test_l_aiuto_da_la_riga_pronta_per_la_copia_a_orario(self):
        # La riga si prova come la lancia l'orario del computer: quasi senza ambiente, da un'altra cartella.
        with redirect_stdout(io.StringIO()) as uscita, self.assertRaises(SystemExit):
            op.main(["--help"])
        self.assertIn(op.RIGA_ORARIO, uscita.getvalue().splitlines())
        minuto, ora, *giorni, comando = op.RIGA_ORARIO.split(" ", 5)
        self.assertEqual((minuto.isdigit(), ora.isdigit(), giorni), (True, True, ["*"] * 3))
        self.assertNotIn("%", comando)  # in quella riga il segno «%» vuol dire «a capo»
        finto_python = self.cartella / "Ai-Software-House" / ".venv" / "bin" / "python"
        finto_python.parent.mkdir(parents=True)
        finto_python.write_text('#!/bin/sh\necho "$@"\npwd\necho "$PATH"\n', encoding="utf-8")
        finto_python.chmod(0o755)
        fatto = subprocess.run(["/bin/sh", "-c", comando], env={"HOME": str(self.cartella), "PATH": os.defpath},
                               cwd="/", capture_output=True, text=True, timeout=30, check=True)
        argomenti, cartella, percorso = fatto.stdout.splitlines()
        self.assertEqual(argomenti, "-m tools.oracle_posto copia")
        self.assertEqual(Path(cartella).resolve(), (self.cartella / "Ai-Software-House").resolve())
        self.assertIn(f"{self.cartella}/bin", percorso.split(":"))  # lì l'attrezzo di Oracle si installa da solo

    def test_l_avviso_vero_passa_dalla_strada_comune(self):
        with mock.patch.object(op.notifica_esito, "manda") as manda, redirect_stdout(io.StringIO()), \
                mock.patch.object(op.sistema, "cartella_registri", return_value=self.cartella):
            op.main(["--chiave-pubblica", str(self.chiave)], esegui=Finto(esito(macchina())))
        titolo, testo = manda.call_args.args
        self.assertEqual(titolo, "Riuscito: la macchina Oracle c'è")
        self.assertIn("\nTu: ", testo)

    def test_da_riga_di_comando_senza_attrezzo(self):
        ambiente = {"PATH": str(self.cartella), "HOME": str(self.cartella)}
        with mock.patch.dict("os.environ", ambiente), redirect_stdout(io.StringIO()) as uscita, \
                mock.patch("tools.notifica_esito.manda"), mock.patch.dict(sys.modules), \
                mock.patch.object(sys, "argv", ["oracle_posto", "copia"]), self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.oracle_posto")
            runpy.run_module("tools.oracle_posto", run_name="__main__")
        self.assertEqual(fine.exception.code, 1)
        self.assertIn("attrezzo di Oracle", uscita.getvalue())


if __name__ == "__main__":
    unittest.main()
