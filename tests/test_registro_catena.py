"""O42: il registro a catena. Ogni modo di cambiare la storia si vede, e una riga a metà non fa perdere quelle buone."""
from __future__ import annotations

import contextlib
import fcntl
import io
import json
import os
import runpy
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tools import ferma_tutto
from tools import portiere_progetto as pp
from tools import registro_catena as rc

A, B, C = "a" * 40, "b" * 40, "c" * 40


class Scena(unittest.TestCase):
    def setUp(self):
        dove = tempfile.TemporaryDirectory()
        self.addCleanup(dove.cleanup)
        self.radice = Path(dove.name).resolve()
        self.catena = rc.Catena(self.radice / "uno" / "catena.txt", self.radice / "due" / "catena.txt")
        self.catena.crea()

    def righe(self, quante=4):
        for numero in range(quante):
            self.catena.scrivi("no", dove="sviluppo", punta=A, richiesta=str(100 + numero), adesso=1_800_000_000 + numero)

    def cambia(self, fai, fogli=None):
        for foglio in fogli or (self.catena.registro,):
            righe = foglio.read_bytes().splitlines(keepends=True)
            foglio.write_bytes(b"".join(fai(righe)))

    def non_torna(self, frase, **scelte):
        with self.assertRaisesRegex(rc.Rotto, frase):
            self.catena.controlla(**scelte)

    def comando(self, *argv):
        fuori, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(fuori), contextlib.redirect_stderr(errori):
            esito = rc.main(list(argv), self.catena)
        return esito, fuori.getvalue() + errori.getvalue()


def riscritta(righe, da, **cambi):
    """Un ladro bravo: cambia una riga e rifà tutte le impronte dopo."""
    nuove, prima = list(righe[:da]), righe[da - 1][:64].decode() if da else rc.INIZIO
    for riga in righe[da:]:
        voce = {**json.loads(riga[65:]), **cambi, "prima": prima}
        cambi, corpo = {}, json.dumps(voce).encode()
        prima = rc._impronta(corpo)
        nuove.append(prima.encode() + b" " + corpo + b"\n")
    return nuove


class LaStoria(Scena):
    def test_intera(self):
        self.assertEqual([], self.catena.controlla())
        self.assertEqual((0, "Il registro è intero. Non c'è ancora nessuna riga.\n"), self.comando("controlla"))
        self.righe()
        righe = self.catena.controlla(visto=(0, ""))
        self.assertEqual([1, 2, 3, 4], [riga["n"] for riga in righe])
        self.assertEqual([rc.INIZIO, *(riga["impronta"] for riga in righe[:-1])], [riga["prima"] for riga in righe])
        self.assertEqual(self.catena.registro.read_bytes(), self.catena.copia.read_bytes())
        esito, testo = self.comando("controlla")
        self.assertEqual((0, f"Il registro è intero. Registro: riga 4, impronta {righe[3]['impronta'][:16]}.\n"), (esito, testo))

    def test_riga_cambiata_dice_quale_anche_se_e_l_ultima(self):
        self.righe()
        for posto in range(4):
            with self.subTest(posto=posto):
                prima = self.catena.registro.read_bytes()
                self.cambia(lambda r, p=posto: [*r[:p], r[p].replace(b'"no"', b'"si"'), *r[p + 1:]])
                esito, testo = self.comando("controlla")
                self.assertEqual((1, f"NO: la riga {posto + 1} del registro è stata cambiata\n"), (esito, testo))
                self.catena.registro.write_bytes(prima)

    def test_riga_tolta_in_mezzo_o_all_inizio(self):
        self.righe()
        buone = self.catena.registro.read_bytes()
        for posto in (0, 1, 2):
            self.catena.registro.write_bytes(buone)
            self.cambia(lambda r, p=posto: r[:p] + r[p + 1:])
            self.non_torna(f"riga {posto + 1} del registro non si attacca")

    def test_numero_giusto_ma_catena_staccata(self):
        self.righe()
        self.cambia(lambda r: [*r[:1], *riscritta(r, 1, richiesta="999")[1:2], *r[2:]])
        self.non_torna("riga 3 del registro non si attacca")

    def test_ultime_righe_tagliate(self):
        self.righe()
        for quante in (1, 3, 4):
            buone = self.catena.registro.read_bytes()
            self.cambia(lambda r, q=quante: r[:-q])
            self.non_torna(f"mancano le ultime righe: la copia va oltre la riga {4 - quante}")
            self.catena.registro.write_bytes(buone)
        self.catena.registro.write_bytes(buone[:-5])  # anche se sembra una riga a metà: la copia ce l'ha intera
        self.non_torna("mancano le ultime righe")
        with self.assertRaises(rc.Rotto):
            self.righe(1)
        self.assertEqual(buone[:-5], self.catena.registro.read_bytes())  # non si tocca: serve per capire

    def test_storia_riscritta_da_capo(self):
        self.righe()
        for da in (0, 2, 3):
            buone = self.catena.registro.read_bytes()
            self.cambia(lambda r, d=da: riscritta(r, d, richiesta="999"))
            self.assertEqual(4, len(rc.leggi_righe(self.catena.registro.read_bytes())))  # da sola sembra buona
            self.non_torna(f"riga {da + 1} del registro è diversa dalla copia")
            self.catena.registro.write_bytes(buone)

    def test_riscritta_anche_la_copia_se_ne_accorge_chi_ricorda(self):
        self.righe()
        visto = (3, self.catena.controlla()[2]["impronta"])
        tutti = (self.catena.registro, self.catena.copia)
        self.catena.controlla(visto)
        self.cambia(lambda r: riscritta(r, 1, richiesta="999"), tutti)
        self.assertEqual(4, len(self.catena.controlla()))
        self.non_torna("riga 3 del registro non è più quella di prima", visto=visto)
        self.cambia(lambda r: r[:2], tutti)
        self.non_torna("riga 3 del registro non è più quella di prima", visto=visto)
        esito, testo = self.comando("controlla", visto[1][:16])
        self.assertEqual((1, True), (esito, "questa impronta nel registro non c'è" in testo))

    def test_l_impronta_arrivata_a_titolare(self):
        self.righe()
        riga = self.catena.controlla()[1]
        corta = rc.conferma(riga).split()[-1].rstrip(".")
        esito, testo = self.comando("controlla", corta)
        self.assertEqual(0, esito)
        self.assertIn("2. 15/01/2027", testo)
        self.assertEqual(1, self.comando("controlla", corta[:4])[0])  # troppo corta: la fabbrica chiunque

    def test_righe_che_non_si_capiscono(self):
        buona = {"n": 1, "ora": 1, "cosa": "no", "dove": "main", "chi": "portiere", "richiesta": "", "punta": A, "base": "", "contenuto": "",
                 "prima": rc.INIZIO}
        corpo = json.dumps(buona).encode()
        self.assertEqual(1, len(rc.leggi_righe(rc._impronta(corpo).encode() + b" " + corpo + b"\n")))
        strane = [{**buona, "ora": "ieri"}, {**buona, "punta": "x"}, {**buona, "chi": None}]
        for corpo in (b"{}", b"non json", b"[1]", *(json.dumps(voce).encode() for voce in strane),
                      json.dumps(buona).encode()[:-1] + b',"x":' + b"[" * 200_000 + b"]" * 200_000 + b"}"):
            dati = rc._impronta(corpo).encode() + b" " + corpo + b"\n"
            with self.assertRaisesRegex(rc.Rotto, "riga 1 del registro non si capisce"):
                rc.leggi_righe(dati)

    def test_manca_un_foglio(self):
        self.righe(1)
        for foglio, nome in ((self.catena.copia, "la copia del registro non si apre"), (self.catena.registro, "il registro non si apre")):
            foglio.unlink()
            self.non_torna(nome)
            with self.assertRaises(rc.Rotto):
                self.righe(1)
        self.catena.registro.symlink_to(self.radice / "altrove")
        self.non_torna("il registro non si apre")

    def test_un_tubo_o_un_foglio_enorme_non_bloccano_chi_legge(self):
        self.righe(1)
        for foglio, nome in ((self.catena.registro, "il registro non si apre"), (self.catena.copia, "la copia del registro non si apre")):
            buono = foglio.read_bytes()
            foglio.unlink()
            os.mkfifo(foglio)
            lettore = os.open(foglio, os.O_RDONLY | os.O_NONBLOCK)  # così, se il riparo manca, la prova non resta appesa
            self.addCleanup(os.close, lettore)
            with open(foglio, "wb"):
                self.non_torna(nome)
            foglio.unlink()
            foglio.write_bytes(buono)
            os.truncate(foglio, rc.GRANDE + 1)
            self.non_torna(nome)
            foglio.write_bytes(buono)
        self.assertEqual(1, len(self.catena.controlla()))

    def test_non_si_ricomincia(self):
        self.assertEqual((1, "NO: il registro c'è già: non si ricomincia da capo\n"), self.comando("crea"))
        self.catena.registro.unlink()
        self.assertEqual(1, self.comando("crea")[0])
        self.catena.copia.unlink()
        self.assertEqual((0, "Il registro è nato, vuoto.\n"), self.comando("crea"))


class LaCorrenteVaVia(Scena):
    def test_in_qualunque_punto_si_riparte_senza_perdere_niente(self):
        self.righe(2)
        prima = self.catena.registro.read_bytes()
        self.righe(1)
        tutto = self.catena.registro.read_bytes()
        nuova = len(tutto) - len(prima)
        for scritti in (*range(0, 2 * nuova, 7), nuova - 1, nuova, nuova + 1, 2 * nuova - 1, 2 * nuova):
            with self.subTest(scritti=scritti):
                self.catena.registro.write_bytes(tutto[:len(prima) + min(scritti, nuova)])
                self.catena.copia.write_bytes(tutto[:len(prima) + max(0, scritti - nuova)])
                attese = 2 if scritti < nuova else 3
                self.assertEqual(attese, len(self.catena.controlla()))
                self.righe(1)
                self.assertEqual(attese + 1, len(self.catena.controlla()))
                self.assertEqual(self.catena.registro.read_bytes(), self.catena.copia.read_bytes())

    def test_la_copia_non_puo_restare_indietro_di_piu(self):
        self.righe(3)
        self.cambia(lambda r: r[:1], [self.catena.copia])
        self.non_torna("alla copia del registro mancano delle righe")

    def test_la_copia_si_allunga_soltanto(self):
        self.righe(1)
        aperti = []
        vero = os.open

        def spia(foglio, modo, *resto, **scelte):
            aperti.append((Path(foglio), modo))
            return vero(foglio, modo, *resto, **scelte)

        with mock.patch.object(rc.os, "open", spia):
            self.righe(1)
        self.assertTrue(dict(aperti)[self.catena.copia] & os.O_APPEND)

    def test_disco_che_scrive_a_pezzi(self):
        vero = os.write
        with mock.patch.object(rc.os, "write", lambda foglio, dati: vero(foglio, dati[:10])):
            self.righe(2)
        self.assertEqual(2, len(self.catena.controlla()))

    def test_occupato(self):
        with open(self.catena.registro, "rb") as altro, mock.patch.object(rc, "ATTESA", 0.1):
            fcntl.flock(altro, fcntl.LOCK_EX)
            self.non_torna("il registro resta occupato")


class CheCosaSiScrive(Scena):
    def test_niente_testo_libero(self):
        buoni = {"cosa": "blocco", "dove": "main", "punta": A}
        segreto = "ghp_" + "a1B2" * 9
        for cambi in ({"cosa": "altro"}, {"dove": "prova"}, {"punta": "abc"}, {"punta": ""}, {"chi": segreto}, {"richiesta": segreto},
                      {"richiesta": "codice 123456"}, {"base": "x"}, {"contenuto": "x"}, {"cosa": rc.ARRIVO}, {"cosa": rc.ENTRATA}):
            with self.subTest(cambi=cambi), self.assertRaises(ValueError) as errore:
                self.catena.scrivi(**{**buoni, **cambi})
            self.assertNotIn(segreto, str(errore.exception))
        self.assertEqual([], self.catena.controlla())

    def test_del_si_restano_solo_testo_e_firma(self):
        si = {"testo": "{}", "firma": "xx", "codice": "123456"}
        riga = self.catena.scrivi(rc.ARRIVO, dove="main", punta=A, base=B, contenuto=C, richiesta="O42", chi="padrone", si=si)
        self.assertEqual({"testo": "{}", "firma": "xx"}, self.catena.controlla()[0]["si"])
        self.assertEqual(riga, self.catena.controlla()[0])
        self.assertNotIn(b"123456", self.catena.registro.read_bytes())
        esito, testo = self.comando("mostra")
        self.assertEqual(0, esito)
        self.assertIn(f"in arrivo · main, lavoro O42, versione {A[:8]} (padrone)", testo)

    def test_mostra_senza_lavoro_e_vuoto(self):
        self.assertEqual((0, "Il registro è vuoto.\n"), self.comando("mostra"))
        self.catena.scrivi("blocco", dove="sviluppo", punta=A)
        self.assertIn(f"blocco · sviluppo, versione {A[:8]} (portiere)", self.comando("mostra")[1])

    def test_entrate_ferme(self):
        self.catena.ferma()
        with self.assertRaisesRegex(rc.Rotto, "le entrate sono ferme"):
            self.catena.scrivi(rc.ARRIVO, dove="main", punta=A, contenuto=C)
        self.catena.scrivi("blocco", dove="main", punta=A)  # il diario va avanti
        self.catena.riapri()
        self.catena.riapri()
        self.catena.scrivi(rc.ARRIVO, dove="main", punta=A, contenuto=C)
        self.assertEqual(2, len(self.catena.controlla()))

    def test_comando_sconosciuto_e_avvio(self):
        self.assertEqual(1, self.comando("boh")[0])
        with mock.patch.object(sys, "argv", ["registro_catena", "boh"]), contextlib.redirect_stderr(io.StringIO()), \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")
            runpy.run_module("tools.registro_catena", run_name="__main__")
        self.assertEqual(1, uscita.exception.code)


class IlPortiere(Scena):
    def test_con_il_registro_rotto_si_ferma_e_avvisa_una_volta_sola(self):
        """Il portiere vero, che prima di aprire il progetto rilegge la catena."""
        cartella, avvisi, aperti = self.radice / "portiere", [], []
        (cartella / "posta").mkdir(parents=True)
        (cartella / pp.ACCESO).touch()
        acceso = cartella / pp.INTERRUTTORE / ferma_tutto.FILE  # la casa è accesa: qui si guarda solo il registro
        acceso.parent.mkdir()
        acceso.write_text("acceso\n", encoding="utf-8")
        os.utime(acceso, (1000.0, 1000.0))
        self.righe(2)
        self.cambia(lambda r: r[:1])

        @contextlib.contextmanager
        def permesso(progetto, cosa):
            self.catena.controlla()
            aperti.append(progetto)
            yield ""

        for _ in range(3):
            portiere = pp.Portiere(cartella, 1000.0, permesso=permesso, avvisa=lambda *voce: avvisi.append(voce) or True)
            self.assertIn("mancano le ultime righe", pp.un_giro(portiere)[0])
        self.assertEqual([], aperti)
        self.assertEqual(1, len(avvisi))


if __name__ == "__main__":
    unittest.main()
