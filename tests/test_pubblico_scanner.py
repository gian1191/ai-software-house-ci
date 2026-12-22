"""Scanner della copia pubblica (tools/pubblico_scanner.py): chiavi, dati privati, archivi, foto con posizione.

I valori finti sono composti a pezzi: questo file va anche nella copia pubblica e lo scanner non deve trovarli qui.
"""
import gzip
import hashlib
import io
import os
import struct
import subprocess
import tarfile
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from tools import pubblico_scanner as scanner

CHIAVE = "gh" + "p_" + "A" * 36
EMAIL = "mario.rossi" + "@" + "posta.it"
IP = ".".join(("10", "1", "2", "3"))
CASA_VERA = "/Us" + "ers/mario/x"
PRIVATE = {"Zorb\u00e8llo": "dato-tuo", "Borgo Fint\u00e8llo": "dato-tuo"}  # parole inventate, mai quelle vere


def scansiona(file: dict[str, bytes], ammessi=(), personali=None):
    with tempfile.TemporaryDirectory() as d:
        coppie = []
        for nome, dati in file.items():
            intero = Path(d) / nome
            intero.parent.mkdir(parents=True, exist_ok=True)
            intero.write_bytes(dati)
            coppie.append((str(intero), nome))
        return scanner.scansiona(coppie, set(ammessi), personali or {})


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
            "spazio non separabile": "borgo\u00a0fint\u00e8llo", "spazio stretto": "borgo\u202ffint\u00e8llo",
        }
        for nome, forma in forme.items():
            with self.subTest(forma=nome):
                trovati = scansiona({"n.md": f"uno\ndue\nqui {forma} e poi\nfine\n".encode()}, personali=PRIVATE)
                self.assertEqual([(t[0], t[1], t[2]) for t in trovati], [("dato-tuo", "n.md", 3)])
                self.assertNotIn(forma, trovati[0][3])
                self.assertEqual(categorie(scansiona({f"c/{forma}.md": b"pulito\n"}, personali=PRIVATE)), ["dato-tuo"])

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
        self.assertEqual(categorie(scansiona({"n.md": b"abba\n"}, personali=lunga)), ["dato-tuo"])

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
