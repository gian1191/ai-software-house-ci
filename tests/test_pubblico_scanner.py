"""Scanner della copia pubblica (tools/pubblico_scanner.py): chiavi, dati privati, archivi, foto con posizione.

I valori finti sono composti a pezzi: questo file va anche nella copia pubblica e lo scanner non deve trovarli qui.
"""
import contextlib
import errno
import gzip
import hashlib
import io
import os
import struct
import subprocess
import tarfile
import tempfile
import time
import unicodedata
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from tests.nel_recinto import NOME_DA_CHIAVE, VIETATE, serve_fuori_dal_recinto
from tools import pubblico_scanner as scanner

CHIAVE = "gh" + "p_" + "A" * 36
EMAIL = "mario.rossi" + "@" + "posta.it"
IP = ".".join(("10", "1", "2", "3"))
CASA_VERA = "/Us" + "ers/mario/x"
PRIVATE = {"Zorb\u00e8llo": "dato-tuo", "Borgo Fint\u00e8llo": "dato-tuo"}  # parole inventate, mai quelle vere


def scansiona(file: dict[str, bytes], ammessi=(), personali=None):
    """Scrive i file e li passa al portiere.

    Il disco del Mac rifiuta nei nomi i posti che Unicode tiene riservati. Il portiere giudica il nome che riceve,
    non quello sul disco: se il disco rifiuta il nome, il contenuto va in un file dal nome neutro e il nome vero si
    dichiara soltanto. Lo stesso nel recinto per i nomi da chiave (`.env`), che lì non si leggono.
    """
    with tempfile.TemporaryDirectory() as d:
        coppie = []
        for numero, (nome, dati) in enumerate(file.items()):
            intero = Path(d) / nome
            if "chiavi" in VIETATE and NOME_DA_CHIAVE.search(nome):
                intero = Path(d) / f"nome-neutro-{numero}"
            try:
                intero.parent.mkdir(parents=True, exist_ok=True)
                intero.write_bytes(dati)
            except OSError:  # se il guasto è un altro (disco pieno), si ripete qui sotto e la prova diventa rossa
                intero = Path(d) / f"nome-neutro-{numero}"
                intero.write_bytes(dati)
            coppie.append((str(intero), nome))
        return scanner.scansiona(coppie, set(ammessi), personali or {})


@contextlib.contextmanager
def disco_del_mac():
    """Finge il disco del Mac: rifiuta i nomi con un posto riservato di Unicode (Cn). Dà l'elenco dei nomi rifiutati."""
    rifiutati, scrivi = [], Path.write_bytes

    def scrivi_o_rifiuta(percorso, dati):
        if any(unicodedata.category(c) == "Cn" for c in percorso.name):
            rifiutati.append(percorso.name)
            raise OSError(errno.EILSEQ, "Illegal byte sequence", str(percorso))
        return scrivi(percorso, dati)

    with mock.patch.object(Path, "write_bytes", scrivi_o_rifiuta):
        yield rifiutati


def categorie(trovati):
    return sorted({t[0] for t in trovati})


class TestoTest(unittest.TestCase):
    def test_file_pulito(self):
        self.assertEqual(scansiona({"a.py": b"print('ciao')\n"}), [])

    def test_chiave_mascherata_con_riga(self):
        trovati = scansiona({"a.py": f"x = 1\ny = '{CHIAVE}'\n".encode()})
        self.assertEqual([(t[0], t[1], t[2]) for t in trovati], [("token-github", "a.py", 2)])
        self.assertNotIn(CHIAVE, trovati[0][3])
        self.assertTrue(trovati[0][3].endswith("(nascosto)"))

    def test_categorie_varie(self):
        testo = "\n".join([EMAIL, IP, CASA_VERA, "server" + ".tail" + "abcdef.ts.net"])
        self.assertEqual(categorie(scansiona({"n.md": testo.encode()})),
                         ["cartella-utente", "email", "ip", "parola-vietata", "rete-privata"])

    def test_ogni_parola_vietata_della_regola_blocca(self):
        """Il nome, la rete di casa e le cartelle del Mac: ognuna da sola deve fermare il file (a pezzi, vedi sopra)."""
        nome = "Gian" + "luca"
        parole = [nome, nome.upper(), nome.lower(), "private" + "relay", "Desktop/" + "Progetti",
                  "tail" + "0a1b2c", ".".join(("192", "168", "1", "7"))]
        for parola in parole:
            with self.subTest(parola=parola):
                trovati = scansiona({"n.md": f"riga uno\nscritto da {parola} qui\n".encode()})
                self.assertIn(("parola-vietata", "n.md", 2), [(t[0], t[1], t[2]) for t in trovati])
        self.assertIn("parola-vietata", categorie(scansiona({f"cartella/{nome}.md": b"pulito\n"})))
        self.assertEqual(scansiona({"n.md": b"scritto da Titolare, nella rete di casa\n"}), [])

    def test_cose_innocue_passano(self):
        testo = "\n".join(["a" + "@" + "example.com", "logo" + "@" + "2x.png", "127.0.0.1", "8.8.8.8",
                           "/home/u/x", scanner.PROPRIO_NOREPLY, "9.9.9.300"])
        self.assertEqual(scansiona({"n.md": testo.encode()}), [])

    def test_indirizzi_pubblici_noti_solo_quei_quattro(self):
        """I quattro indirizzi famosi passano; un vicino di ognuno no (l'elenco non si è allargato)."""
        noti = [".".join(p) for p in (("8", "8", "8", "8"), ("8", "8", "4", "4"), ("1", "1", "1", "1"),
                                      ("169", "254", "169", "254"))]
        self.assertEqual(sorted(scanner.PUBBLICI_NOTI), sorted(noti))
        for indirizzo in noti:
            self.assertEqual(scansiona({"n.md": indirizzo.encode()}), [], indirizzo)
        for vicino in (("8", "8", "8", "9"), ("8", "8", "4", "5"), ("1", "1", "1", "2"), ("169", "254", "169", "253")):
            self.assertEqual(categorie(scansiona({"n.md": ".".join(vicino).encode()})), ["ip"], vicino)

    def test_ip_dell_ufficio_finto_solo_nel_suo_file(self):
        self.assertEqual(scansiona({"tests/test_ufficio_host.py": scanner.UFFICIO_FINTO.encode()}), [])
        self.assertEqual(categorie(scansiona({"altro.py": scanner.UFFICIO_FINTO.encode()})), ["ip"])

    def test_iban_e_carta_validi_ma_non_quelli_di_prova(self):
        iban = "IT60" + "X0542811101000000123456"
        carta = "4000" + "0566" + "5566" + "5556"
        testo = f"{iban}\n{carta}\n4111{'1' * 12}\nIT00X0000\n".encode()
        self.assertEqual(categorie(scansiona({"d.txt": testo})), ["carta", "iban"])
        sbagliato = "IT00" + "X0542811101000000123456"  # ha la forma giusta ma il controllo dei numeri non torna
        self.assertEqual(scansiona({"d.txt": f"{sbagliato}\n{sbagliato}\n".encode()}), [])
        self.assertFalse(scanner.iban_valido("IT6" + "0X"))

    def test_ammessi_e_personali(self):
        trovati = scansiona({"a.txt": b"parolasegreta qui"}, personali={"ParolaSegreta": "dato-tuo"})
        self.assertEqual([(t[0], t[3]) for t in trovati], [("dato-tuo", "Par…(nascosto)")])
        self.assertEqual(scansiona({"a.txt": b"parolasegreta qui"}, ammessi=[trovati[0][4]],
                                   personali={"ParolaSegreta": "dato-tuo"}), [])

    def test_parola_privata_scritta_in_un_altro_modo(self):
        """K89: accento staccato, accento mancante, segno invisibile o spazio speciale non nascondono la parola."""
        forme = {
            "accento staccato": "zorbe\u0300llo", "accento mancante": "Zorbello", "accento diverso": "zorb\u00e9llo",
            "spazio di larghezza zero": "zor\u200bb\u00e8llo", "trattino invisibile": "zorb\u00e8l\u00adlo",
            "direzione del testo": "zor\u202eb\u00e8llo", "selettore di forma": "zor\ufe0fb\u00e8llo",
            "invisibile tra lettera e accento": "zorbe\u200b\u0300llo", "invisibile e senza accento": "zor\u2060bello",
            "lettere larghe": "\uff3a\uff4f\uff52\uff42\u00e8llo",
            "riempitivo": "zor\u3164b\u00e8llo", "selettore del secondo gruppo": "zor\U000e0100b\u00e8llo",
            "segno riservato": "zor\u2065b\u00e8llo", "braille vuoto": "zor\u2800b\u00e8llo",
            "posto riservato": "zor\ufff0b\u00e8llo", "posto riservato in fondo": "zor\U000e0fffb\u00e8llo",
            "cerchio attorno alla lettera": "zor\u20ddb\u00e8llo",
            "spazio non separabile": "borgo\u00a0fint\u00e8llo", "spazio stretto": "borgo\u202ffint\u00e8llo",
        }
        for nome, forma in forme.items():
            with self.subTest(forma=nome):
                trovati = scansiona({"n.md": f"uno\ndue\nqui {forma} e poi\nfine\n".encode()}, personali=PRIVATE)
                self.assertEqual([(t[0], t[1], t[2]) for t in trovati], [("dato-tuo", "n.md", 3)])
                self.assertNotIn(forma, trovati[0][3])
                self.assertEqual(categorie(scansiona({f"c/{forma}.md": b"pulito\n"}, personali=PRIVATE)), ["dato-tuo"])

    def test_un_nome_che_il_disco_del_mac_rifiuta_e_giudicato_lo_stesso(self):
        """L350: si giudicano il nome dichiarato e il contenuto, anche se il file sul disco si chiama altro."""
        for segno in ("\u2065", "\ufff0", "\U000e0fff"):
            sporco, pulito = f"c/zor{segno}b\u00e8llo.md", f"c/ciao{segno}.md"
            with self.subTest(segno=ascii(segno)), disco_del_mac() as rifiutati:
                trovati = scansiona({sporco: b"pulito\n", pulito: b"pulito\n"}, personali=PRIVATE)
                self.assertEqual([(t[0], t[1], t[2]) for t in trovati], [("dato-tuo", sporco, 0)])
                trovati = scansiona({pulito: f"uno\n{CHIAVE}\n".encode()})
                self.assertEqual([(t[0], t[1], t[2]) for t in trovati], [("token-github", pulito, 2)])
                self.assertEqual(rifiutati, [Path(n).name for n in (sporco, pulito, pulito)])

    def test_le_forme_della_parola_privata_passano_anche_sul_disco_del_mac(self):
        with disco_del_mac() as rifiutati:
            self.test_parola_privata_scritta_in_un_altro_modo()
        self.assertEqual(len(rifiutati), 3)  # segno riservato, posto riservato, posto riservato in fondo

    def test_segno_di_controllo_in_mezzo_alla_parola(self):
        """K89b: tutti i segni di controllo, tranne l'a capo e il tab."""
        for codice in (*range(9), *range(11, 32), *range(127, 160)):
            with self.subTest(codice=hex(codice)):
                testo = f"uno\ndue\nqui zor{chr(codice)}b\u00e8llo\n"
                trovati = scansiona({"n.md": testo.encode()}, personali=PRIVATE)
                self.assertEqual([(t[0], t[2]) for t in trovati], [("dato-tuo", 3)])
        for separa in ("\n", "\t", " "):
            self.assertEqual(scansiona({"n.md": f"zor{separa}b\u00e8llo\n".encode()}, personali=PRIVATE), [])

    def test_ogni_segno_invisibile_in_mezzo_alla_parola_o_al_posto_dello_spazio(self):
        """K89b: tutti i gruppi di segni, uno per uno. Fra due parole valgono i segni di controllo e i riempitivi."""
        controllo = (*range(9), *range(11, 32), *range(127, 160))
        riempitivi = (0x115F, 0x1160, 0x3164, 0xFFA0)
        altri = (0x034F, 0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180F, 0x2065, 0x2800, 0x20DD, 0x0488, 0xFE00, 0xFE0F,
                 0xFFF0, 0xFFF8, 0xE0000, 0xE0080, 0xE0100, 0xE01EF, 0xE01F0, 0xE0FFF)
        for codice in (*controllo, *riempitivi, *altri):
            with self.subTest(codice=hex(codice)):
                dentro = f"zor{chr(codice)}b\u00e8llo"
                self.assertEqual([v for _, _, v in scanner.casi_nel_testo(dentro, "n.md", PRIVATE)], ["Zorb\u00e8llo"])
        for codice in (*controllo, *riempitivi):
            with self.subTest(fra_due_parole=hex(codice)):
                fra = f"borgo{chr(codice)}fint\u00e8llo"
                self.assertEqual([v for _, _, v in scanner.casi_nel_testo(fra, "n.md", PRIVATE)], ["Borgo Fint\u00e8llo"])
        corta = {"A B\u00e0": "dato-tuo"}  # tre lettere: l'accento deve esserci, anche nella rilettura
        self.assertEqual(categorie(scansiona({"n.md": "A\x0cB\u00c0\n".encode()}, personali=corta)), ["dato-tuo"])
        self.assertEqual(scansiona({"n.md": b"a\x0cba\n"}, personali=corta), [])

    def test_la_parola_fissa_resta_staccata_da_quella_vicina(self):
        """K89b: togliere un segno non deve incollare il nome della rete alla parola accanto, e così nasconderlo."""
        rete = "tail" + "0a1b2c"
        spezzata = rete[:6] + "\u200b" + rete[6:]
        for codice in (0x0D, 0x00, 0x0C, 0x7F, 0x20DD, 0x2800, 0x2065, 0xFFF0, 0xE0FFF):
            segno = chr(codice)
            for forma in (f"{spezzata}{segno}ciao", f"ciao{segno}{spezzata}", f"\u3164{rete}{segno}ciao",
                          f"{rete[:6]}\u3164{rete[6:]}{segno}ciao"):
                with self.subTest(forma=ascii(forma)):
                    trovati = scansiona({"n.md": f"uno\n{forma}\n".encode()})
                    self.assertEqual([(t[0], t[2], t[3]) for t in trovati], [("parola-vietata", 2, rete)])

    def test_lo_stesso_segno_vale_tolto_e_spazio_nella_parola_fissa(self):
        """K89c: un segno spezza la parola fissa e uno uguale la stacca da quella vicina."""
        rete = "tail" + "0a1b2c"
        for codice in (0x200B, 0xAD, 0xFE0F, 0xE0100, 0x3164, 0x0D, 0x00, 0x20DD, 0x2800, 0x2065):
            segno = chr(codice)
            spezzata = rete[:6] + segno + rete[6:]
            for forma in (f"{spezzata}{segno}ciao", f"ciao{segno}{spezzata}",
                          f"ciao{segno}{segno.join(rete)}{segno}ciao"):
                with self.subTest(forma=ascii(forma)):
                    trovati = scansiona({"n.md": f"uno\n{forma}\n".encode()})
                    self.assertEqual([(t[0], t[2], t[3]) for t in trovati], [("parola-vietata", 2, rete)])
        accentata = f"ciao\0{rete[:6]}\u200b{rete[6:]}\u0300ciao"  # la stacca un accento, che la seconda lettura toglie
        self.assertEqual(categorie(scansiona({"n.md": accentata.encode()})), ["parola-vietata"])
        for attaccata in (f"{rete[:6]}\u200b{rete[6:]}3", f"ciao{rete[:6]}\u200b{rete[6:]}"):  # nessun segno la stacca
            self.assertEqual(scansiona({"n.md": attaccata.encode()}), [], ascii(attaccata))

    def test_ogni_parola_fissa_spezzata_in_ogni_punto(self):
        """K89c: la regola che tollera i segni si ricava da PAROLE: qui si vede che nessun pezzo resta indietro."""
        parole = ["Gian" + "luca", "private" + "relay", "Desktop/" + "Progetti", "tail" + "0a1b2c",
                  ".".join(("192", "168", "1", "77"))]
        for parola in parole:
            with self.subTest(parola=parola):
                testo = "uno\nciao\u200b" + "\u200b\0".join(parola) + "\u200bciao\n"
                casi = list(scanner.casi_nel_testo(testo, "n.md", {}))
                self.assertIn(("parola-vietata", 4, parola), casi)
                self.assertEqual({c for c, _, _ in casi}, {"parola-vietata"})

    def test_indirizzo_di_casa_seguito_da_un_segno_e_da_altre_cifre(self):
        """K89c: si segnala anche il numero che finisce al segno: se quello lungo è fra gli ammessi, il file si ferma."""
        def casa(numero):
            return ".".join(("192", "168", "1", numero))

        def spezzato(numero, segno="\u200b"):
            return casa(numero).replace(".", f".{segno}", 1)

        casi = {f"{spezzato('7')}\0003": ("7", "73"), f"{spezzato('7', chr(0))}\0003": ("7", "73"),
                f"{spezzato('7')}\u200b7\0008": ("7", "77", "778"),
                f"{spezzato('7')}\U000e01007\0008": ("7", "77", "778"),  # un selettore spezza, non separa
                f"{spezzato('7')}\0{spezzato('8')}": ("7", "7192", "8")}
        for forma, numeri in casi.items():
            with self.subTest(forma=ascii(forma)):
                trovati = scansiona({"n.md": f"uno\n{forma}\n".encode()})
                self.assertEqual(sorted((t[0], t[2], t[3]) for t in trovati),
                                 [("parola-vietata", 2, casa(n)) for n in numeri])
                lungo = scanner.impronta("parola-vietata", "n.md", casa(max(numeri, key=len)))
                rimasti = scansiona({"n.md": f"uno\n{forma}\n".encode()}, ammessi=[lungo])
                self.assertIn(casa("7"), [t[3] for t in rimasti])

    def test_selettore_di_forma_in_mezzo_e_segno_di_controllo_dopo(self):
        """K89c: i selettori da U+E0100 a U+E01EF spezzano la parola, e non per questo la nascondono."""
        rete = "tail" + "0a1b2c"
        for codice in (0xE0100, 0xE01EF):
            for dopo in ("\0", "\r", "\x0c"):
                with self.subTest(codice=hex(codice), dopo=ascii(dopo)):
                    testo = f"uno\n{rete[:6]}{chr(codice)}{rete[6:]}{dopo}ciao\n"
                    trovati = scansiona({"n.md": testo.encode()})
                    self.assertEqual([(t[0], t[2], t[3]) for t in trovati], [("parola-vietata", 2, rete)])

    def test_due_segni_nella_stessa_parola_privata(self):
        """K89c: un segno dentro una parola e uno al posto dello spazio, uguali o di tipo diverso."""
        segni = [chr(c) for c in (0x3164, 0x00, 0x0C, 0x20DD, 0x2800, 0x200B, 0xAD, 0xFE0F)]
        for dentro in segni:
            for fra in segni:
                for forma in (f"bor{dentro}go{fra}fint\u00e8llo", f"borgo{fra}fin{dentro}tello",
                              f"b{dentro}{fra}orgo{fra}{dentro} {fra}finte{dentro}\u0300llo"):
                    with self.subTest(forma=ascii(forma)):
                        trovati = scansiona({"n.md": f"uno\nqui {forma}\n".encode()}, personali=PRIVATE)
                        self.assertEqual([(t[0], t[2]) for t in trovati], [("dato-tuo", 2)])
        tre = {"Li M\u00f2 (T.)": "dato-tuo"}  # segni in fila, spazi e segni insieme, punti
        for forma in ("l\0\0i\0\0mo (t.)", "li mo\u200b(\u200bt.)", "li\0 mo\0(t.)"):
            with self.subTest(forma=ascii(forma)):
                self.assertEqual(categorie(scansiona({"n.md": forma.encode()}, personali=tre)), ["dato-tuo"])
        self.assertEqual(scansiona({"n.md": b"li\0mo (to) (t.)\n"}, personali=tre), [])
        divise = "bor\0go e fin\0tello; bor\0gofintello; bor\0go\u3164x\u3164fintello\n"
        self.assertEqual(scansiona({"n.md": divise.encode()}, personali=PRIVATE), [])

    def test_parola_di_tre_lettere_e_accento_staccato_da_un_segno(self):
        """K89c: per le parole corte l'accento conta, ma un segno in mezzo può valere uno spazio."""
        senza, con = {"Aba": "dato-tuo"}, {"A B\u00e0": "dato-tuo"}
        for forma in ("ab\u3164a\0\u0300", "ab\0a\0\u0300", "ab\u200ba\u200b\u0300"):
            with self.subTest(forma=ascii(forma)):
                self.assertEqual(categorie(scansiona({"n.md": forma.encode()}, personali=senza)), ["dato-tuo"])
        for forma in ("a\0ba\0\u0300", "a\u200bb\u200b\u00e0"):
            with self.subTest(forma=ascii(forma)):
                self.assertEqual(categorie(scansiona({"n.md": forma.encode()}, personali=con)), ["dato-tuo"])
        for forma, elenco in (("ab\0a\u0300", senza), ("a\0b\0a", con), ("a\0b\u200ba e b\u00e0", con)):
            with self.subTest(innocua=ascii(forma)):  # l'accento è attaccato alla lettera, oppure manca
                self.assertEqual(scansiona({"n.md": forma.encode()}, personali=elenco), [])

    def test_parola_privata_di_piu_parole_con_qualunque_spazio_in_mezzo(self):
        """K89b: vale qualunque fila di spazi, tab e a capo; la riga segnalata è quella dove la parola comincia."""
        spazi = {"a capo": "\n", "a capo di Windows": "\r\n", "a capo e rientro": "\n    ", "due spazi": "  ",
                 "tab": "\t", "riga vuota": " \n\n\t", "a capo del vecchio Mac": "\r", "salto di pagina": "\x0c",
                 "separatore di riga": "\u2028", "a capo e segno invisibile": "\n\u200b", "NUL e a capo": "\0\n",
                 "riempitivo al posto dello spazio": "\u3164", "braille vuoto al posto dello spazio": "\u2800"}
        for nome, spazio in spazi.items():
            for forma in (f"Borgo{spazio}Fint\u00e8llo", f"borgo{spazio}fintello", f"borgo{spazio}fint\u00e9llo"):
                with self.subTest(spazio=nome, forma=ascii(forma)):
                    testo = f"borgo\nuno\nqui {forma} e poi\nfine\n"
                    trovati = scansiona({"n.md": testo.encode()}, personali=PRIVATE)
                    self.assertEqual([(t[0], t[2]) for t in trovati], [("dato-tuo", 3)])
        for scritta in ("Borgo  Fint\u00e8llo", "Borgo\nFint\u00e8llo"):  # anche nell'elenco vale qualunque spazio
            trovati = scansiona({"n.md": "qui borgo fint\u00e8llo\n".encode()}, personali={scritta: "dato-tuo"})
            self.assertEqual(categorie(trovati), ["dato-tuo"])

    def test_punti_e_parentesi_in_una_parola_di_piu_parole_valgono_come_scritti(self):
        parola = {"Borgo (F.)": "dato-tuo"}
        self.assertEqual(categorie(scansiona({"n.md": b"qui borgo\n(f.) e poi\n"}, personali=parola)), ["dato-tuo"])
        self.assertEqual(scansiona({"n.md": b"qui borgo\nfo e poi\n"}, personali=parola), [])

    def test_anche_la_parola_dell_elenco_puo_essere_scritta_in_un_altro_modo(self):
        for scritta in ("Zorbe\u0300llo", "Zorbello", "Zor\u200bb\u00e8llo"):
            with self.subTest(scritta=ascii(scritta)):
                trovati = scansiona({"n.md": "qui zorb\u00e8llo\n".encode()}, personali={scritta: "dato-tuo"})
                self.assertEqual(categorie(trovati), ["dato-tuo"])

    def test_la_riga_segnalata_e_quella_del_testo_vero(self):
        prima = "e\u0300\u200b\u200b\u200b caffe\u0300 \ufb01ne\r\n" * 5  # righe che, ripulite, cambiano lunghezza
        for forma in ("zorbe\u0300llo", "zorbello"):
            testo = f"{prima}\n{forma}\n{prima}"
            self.assertEqual([t[2] for t in scansiona({"n.md": testo.encode()}, personali=PRIVATE)], [7])
            dove = [d for _, d, _ in scanner.casi_nel_testo(testo, "n.md", PRIVATE)]
            self.assertEqual(dove, [testo.index(forma)])  # l'inizio della riga 7 del testo vero

    def test_parole_simili_ma_diverse_non_sono_segnalate(self):
        frase = "Zorbollo, zorbell e orbello; borgofintello, borgo e fintello; perche\u0301 no\u200b?\n"
        self.assertEqual(scansiona({"n.md": frase.encode()}, personali=PRIVATE), [])

    def test_parola_corta_senza_la_passata_senza_accenti(self):
        """Sotto le quattro lettere, togliere gli accenti farebbe scattare parole comuni."""
        corta, lunga = {"Ab\u00e0": "dato-tuo"}, {"Abb\u00e0": "dato-tuo"}
        self.assertEqual(scansiona({"n.md": b"aba e abaco\n"}, personali=corta), [])
        self.assertEqual(categorie(scansiona({"n.md": "aba\u0300\n".encode()}, personali=corta)), ["dato-tuo"])
        self.assertEqual(categorie(scansiona({"n.md": "ABA\u0300\n".encode()}, personali=corta)), ["dato-tuo"])
        self.assertEqual(categorie(scansiona({"n.md": b"abba\n"}, personali=lunga)), ["dato-tuo"])
        con_un_segno = {"Ab-\u00e0": "dato-tuo"}  # quattro caratteri ma tre lettere: contano solo le lettere
        self.assertEqual(scansiona({"n.md": b"qui ab-a\n"}, personali=con_un_segno), [])
        self.assertEqual(categorie(scansiona({"n.md": "ab-a\u0300\n".encode()}, personali=con_un_segno)), ["dato-tuo"])

    def test_parola_fatta_di_segni_invisibili_non_ferma_tutto(self):
        for vuota in ("\u200b\u200b\u200b", "a\u200b\u200bb"):
            self.assertEqual(scansiona({"n.md": b"abaco e ab\n"}, personali={vuota: "dato-tuo"}), [])

    def test_parole_della_regola_fissa_spezzate_o_con_accento(self):
        nome = "Gian" + "luca"
        for forma in (nome[:4] + "\u200b" + nome[4:], nome[:-1] + "\u00e0", nome[:-1] + "a\u0300"):
            with self.subTest(forma=ascii(forma)):
                testo = "\u200b" * 30 + f"uno\nda {forma} qui\n"  # segni prima della parola: la riga resta quella vera
                trovati = scansiona({"n.md": testo.encode()})
                self.assertEqual([(t[0], t[2]) for t in trovati], [("parola-vietata", 2)])
        # la forma nascosta si vede anche se nello stesso file ce n'è una normale, e quella normale non si conta due volte
        testo = f"{nome}\n{nome[:4].upper()}\u200b{nome[4:].upper()}\n".encode()
        self.assertEqual([(t[0], t[2], t[3]) for t in scansiona({"n.md": testo})],
                         [("parola-vietata", 1, nome), ("parola-vietata", 2, nome.upper())])

    def secondi_per_leggere(self, righe, volte=1):
        """Il tempo di processore che il portiere spende per leggere `volte` volte un file di `righe` righe."""
        riga = "da " + "Gian" + "luc\u00e0 a tutti, con un saluto " + "\u00e8" * 80 + "\n"
        dati = (riga * righe).encode()
        inizio = time.process_time()
        letture = [scansiona({"n.md": dati}) for _ in range(volte)]
        secondi = time.process_time() - inizio
        for trovati in letture:
            self.assertEqual([(t[0], t[2]) for t in trovati], [("parola-vietata", 1)])
        return secondi

    def test_ventimila_righe_con_la_parola_fissa_non_rallentano_il_portiere(self):
        """K89b: prima ogni caso ricontava le righe dall'inizio del testo, e dieci volte più righe costavano molto di più.

        K89d: niente limite stretto in secondi, perché dipende da quanto è veloce o occupato il computer. Si leggono
        ventimila righe in due modi, uno subito dopo l'altro: dieci file da duemila e un file solo. Un portiere sano ci
        mette lo stesso tempo (1 volta); uno che riconta dall'inizio ce ne mette da 4 a 7 volte tanto. Vale il tempo
        migliore di più giri, e appena basta ci si ferma. Il tetto in secondi serve solo per un blocco vero.
        """
        volte_in_piu, tetto, giri = 2.2, 60, 3
        a_pezzi = intero = float("inf")
        for _ in range(giri):
            a_pezzi = min(a_pezzi, self.secondi_per_leggere(2000, volte=10))
            intero = min(intero, self.secondi_per_leggere(20000))
            if intero < a_pezzi * volte_in_piu:
                break
        misura = f"file solo {intero:.2f} secondi, dieci pezzi {a_pezzi:.2f}: {intero / a_pezzi:.1f} volte"
        self.assertLess(intero, a_pezzi * volte_in_piu, misura)
        self.assertLess(intero, tetto, misura)

    def test_ogni_caso_della_parola_fissa_ha_la_sua_riga(self):
        nome = "gian" + "luc\u00e0"
        testo = f"\u200buno\n{nome} e {nome}\n\n\u200b\u200bqui {nome}\nfine\n{nome}"
        righe = [testo.count("\n", 0, dove) + 1 for _, dove, _ in scanner.casi_nel_testo(testo, "n.md", {})]
        self.assertEqual(righe, [2, 2, 4, 6])

    def test_nome_del_file_e_tipi_opachi(self):
        self.assertEqual(categorie(scansiona({".env": b"", "dati.db": b"", "x/" + EMAIL + ".txt": b""})),
                         ["email", "nome-file", "non-ispezionabile"])

    def test_utf16(self):
        dati = b"\xff\xfe" + EMAIL.encode("utf-16-le")
        self.assertEqual(categorie(scansiona({"u.txt": dati})), ["email"])

    def test_collegamento_letto_come_testo(self):
        with tempfile.TemporaryDirectory() as d:
            os.symlink(CASA_VERA, Path(d) / "l")
            trovati = scanner.scansiona([(str(Path(d) / "l"), "l")], set(), {})
        self.assertEqual(categorie(trovati), ["cartella-utente"])

    def test_impronta_stabile(self):
        atteso = hashlib.sha256(b"a|b|c").hexdigest()[:12]
        self.assertEqual(scanner.impronta("a", "b", "c"), atteso)
        self.assertEqual(scanner.mascherato("email", EMAIL), EMAIL)


class ArchiviTest(unittest.TestCase):
    def test_zip_con_dentro_una_chiave(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("dentro/", "")
            z.writestr("dentro/k.txt", CHIAVE)
        trovati = scansiona({"a.zip": buf.getvalue()})
        self.assertIn(("token-github", "a.zip!dentro/k.txt"), [(t[0], t[1]) for t in trovati])

    def test_zip_troppo_grande_o_rotto(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("k.txt", "abcdef")
        with mock.patch.object(scanner, "LIMITE", 2):
            self.assertEqual(categorie(scansiona({"a.zip": buf.getvalue()})), ["non-ispezionabile"])
        self.assertEqual(categorie(scansiona({"b.zip": b"PK\x03\x04rotto"})), ["non-ispezionabile"])

    def test_gzip_e_tar(self):
        tar = io.BytesIO()
        with tarfile.open(fileobj=tar, mode="w") as t:
            cartella = tarfile.TarInfo("dentro")
            cartella.type = tarfile.DIRTYPE
            t.addfile(cartella)  # una cartella nell'archivio non è un file: si salta e si va avanti
            dati = CHIAVE.encode()
            info = tarfile.TarInfo("k.txt")
            info.size = len(dati)
            t.addfile(info, io.BytesIO(dati))
        compresso = gzip.compress(tar.getvalue())
        trovati = scansiona({"a.tar.gz": compresso})
        self.assertIn("a.tar.gz!contenuto!k.txt", [t[1] for t in trovati])
        with mock.patch.object(scanner, "LIMITE", 5):
            self.assertEqual(categorie(scansiona({"b.gz": compresso})), ["non-ispezionabile"])
            self.assertIn("non-ispezionabile", categorie(scansiona({"c.tar": tar.getvalue()})))

    def test_pdf_protetto_e_flussi(self):
        flusso = zlib.compress(EMAIL.encode())
        pdf = b"%PDF-1.4 /Encrypt\nstream\n" + flusso + b"endstream\nstream\nrotto endstream"
        trovati = scansiona({"a.pdf": pdf})
        self.assertEqual(categorie(trovati), ["email", "non-ispezionabile"])
        self.assertIn("a.pdf!flusso0", [t[1] for t in trovati])
        self.assertEqual(categorie(scansiona({"b.pdf": b"%PDF-1.4\nstream\n" + flusso + b"endstream"})), ["email"])


class FotoTest(unittest.TestCase):
    def test_posizione_gps_trovata(self):
        exif = b"II*\x00" + struct.pack("<I", 8) + struct.pack("<H", 1) + struct.pack("<H", 0x8825) + b"\0" * 10
        self.assertTrue(scanner.ha_posizione(b"\xff\xd8" + exif))
        self.assertEqual(categorie(scansiona({"f.jpg": b"\xff\xd8" + exif})), ["foto-con-posizione"])

    def test_senza_posizione_o_tronca(self):
        senza = b"MM\x00*" + struct.pack(">I", 8) + struct.pack(">H", 1) + struct.pack(">H", 0x0100) + b"\0" * 10
        self.assertFalse(scanner.ha_posizione(senza))
        self.assertFalse(scanner.ha_posizione(b"II*\x00\x08"))


class ValoriDelMacTest(unittest.TestCase):
    @serve_fuori_dal_recinto("chiavi")
    def test_valori_sensibili_dei_file_env(self):
        with tempfile.TemporaryDirectory() as d:
            privato, casa = Path(d) / "p", Path(d) / "casa"
            (casa / "house-config").mkdir(parents=True)
            privato.mkdir()
            (privato / ".env").write_text("export API_TOKEN" + "='valore-lungo-1'\nNOME=valore-lungo-2\n"
                                          "HOST=http://localhost:8000\nPASS=corto\nriga strana\n", encoding="utf-8")
            (privato / ".env.example").write_text("API_TOKEN=valore-esempio\n", encoding="utf-8")
            (privato / "altro.txt").write_text("API_TOKEN=valore-altro\n", encoding="utf-8")
            (casa / "house-config" / "x.env").write_text("SECRET_KEY=valore-lungo-3\n", encoding="utf-8")
            risposte = iter([OSError(), mock.Mock(stdout="computer-di-prova\n"),
                             mock.Mock(stdout=scanner.PROPRIO_NOREPLY + "\n")])

            def finto(*_a, **_k):
                r = next(risposte)
                if isinstance(r, Exception):
                    raise r
                return r

            with mock.patch.dict(os.environ, {"HOME": str(casa)}), \
                    mock.patch.object(scanner.subprocess, "run", side_effect=finto):
                valori = scanner.valori_del_mac(str(privato))
        self.assertEqual(valori, {"valore-lungo-1": "valore-del-env", "valore-lungo-3": "valore-del-env",
                                  "computer-di-prova": "dato-del-mac"})

    def test_quali_righe_di_un_foglio_env_sono_valori_sensibili(self):
        """La stessa lettura con fogli solo in memoria: così gira anche nel recinto, dove un .env non si apre."""
        fogli = {".env": "export API_TOKEN" + "='valore-lungo-1'\nNOME=valore-lungo-2\nHOST=http://localhost:8000\n"
                         "PASS=corto\nAPI_KEY" + "=http://localhost:8000\nriga strana\n",
                 ".env.locale": "SECRET_KEY=valore-lungo-3\n"}
        aperti = []

        def apri(percorso, **_opzioni):
            aperti.append(os.path.basename(percorso))
            return io.StringIO(fogli[aperti[-1]])

        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"HOME": d}), \
                mock.patch.object(scanner.os, "listdir", return_value=[*fogli, ".env.example", "altro.txt"]), \
                mock.patch.object(scanner.subprocess, "run", side_effect=[OSError(), mock.Mock(stdout="computer-finto\n"),
                                                                          mock.Mock(stdout="corto\n")]), \
                mock.patch("builtins.open", apri):
            valori = scanner.valori_del_mac(d)
        self.assertEqual(aperti, [".env", ".env.locale"])
        self.assertEqual(valori, {"valore-lungo-1": "valore-del-env", "valore-lungo-3": "valore-del-env",
                                  "computer-finto": "dato-del-mac"})

    def test_cartelle_che_mancano(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"HOME": d}), \
                mock.patch.object(scanner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "MacBook")):
            self.assertEqual(scanner.valori_del_mac(str(Path(d) / "manca")), {})


class SuSeStessoTest(unittest.TestCase):
    def test_lo_scanner_non_trova_niente_nei_suoi_file(self):
        """Il codice del portiere va nella copia pubblica: non deve far bloccare la pubblicazione da solo."""
        radice = Path(__file__).resolve().parent.parent
        nomi = ["tools/pubblico_scanner.py", "tools/pubblico_giro.py", "tools/sentinella_sviluppo.py",
                "tests/test_pubblico_scanner.py", "tests/test_pubblico_giro.py", "tests/test_sentinella_sviluppo.py"]
        from tools import pubblico_giro

        with tempfile.TemporaryDirectory() as d:
            coppie = []
            for nome in [n for n in nomi if (radice / n).exists()]:
                testo = pubblico_giro.sostituisci(nome, (radice / nome).read_text(encoding="utf-8"))
                (Path(d) / nome).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / nome).write_text(testo, encoding="utf-8")
                coppie.append((str(Path(d) / nome), nome))
            self.assertEqual(scanner.scansiona(coppie, set(), {}), [])


if __name__ == "__main__":
    unittest.main()
