"""La porta d'uscita della macchina Oracle (ordine O52): ogni riparo ha la sua prova, con siti finti e niente internet."""
from __future__ import annotations

import asyncio
import contextlib
import http.server
import io
import ipaddress
import json
import os
import re
import runpy
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import siti_permessi as sp

ADESSO = 1_800_000_000.0
DNS = "169.254.169.254"
DENTRO = ".".join(DNS.split(".")[:2]) + ".0.0/16"
LADRO = ("198.51.100.66", 443)
BUONO, CATTIVO = "buono.esempio.test", "cattivo.esempio.test"
LISTA = f"{BUONO} # serve\nweb.esempio.test http # serve\nmodelli.esempio.test solo:contenitori # serve\nno muto.esempio.test # si sa\n*.sotto.esempio.test # serve\n"


def saluto(nome: str | None) -> bytes:
    """Il primo messaggio vero di un collegamento con il lucchetto."""
    entra, esce = ssl.MemoryBIO(), ssl.MemoryBIO()
    regole = ssl.create_default_context()
    regole.check_hostname = False
    with contextlib.suppress(ssl.SSLWantReadError):
        regole.wrap_bio(entra, esce, server_hostname=nome).do_handshake()
    return esce.read()


def saluto_a_mano(*pezzi: bytes) -> bytes:
    """Un primo messaggio con i pezzi in più scelti dalla prova."""
    extra = b"".join(pezzi)
    corpo = b"\x03\x03" + bytes(32) + b"\x00" + b"\x00\x02\x13\x01" + b"\x01\x00" + struct.pack("!H", len(extra)) + extra
    messaggio = b"\x01" + len(corpo).to_bytes(3) + corpo
    return b"\x16\x03\x01" + struct.pack("!H", len(messaggio)) + messaggio


def pezzo_nome(nome: bytes, specie: int = 0, bugia: int = 0) -> bytes:
    dentro = struct.pack("!HBH", len(nome) + 3 + bugia, specie, len(nome)) + nome
    return struct.pack("!HH", 0, len(dentro)) + dentro


class Comandi:
    """I comandi del sistema, finti: segna quali sono stati chiesti."""

    def __init__(self, esiti=(), uscite=()):
        self.visti: list[str] = []
        self.dati: list[str] = []
        self.esiti, self.uscite = dict(esiti), dict(uscite)

    def __call__(self, comando, **altro):
        riga = " ".join(comando)
        self.visti.append(riga)
        self.dati.append(altro.get("input") or "")
        codice = next((c for pezzo, c in self.esiti.items() if pezzo in riga), 0)
        if codice and altro.get("check"):
            raise subprocess.CalledProcessError(codice, comando)
        return types.SimpleNamespace(returncode=codice, stdout=next((u for pezzo, u in self.uscite.items() if pezzo in riga), ""))

    def regole(self) -> str:
        return next((d for d in reversed(self.dati) if d), "")


class Base(unittest.TestCase):
    def setUp(self):
        self.cartella = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cambia("PADRONE", os.getuid())
        self.cambia("ATTESA", 2)
        self.enterContext(mock.patch.object(sp, "_uid", lambda nome: {"siti-permessi": 991, "systemd-timesync": 996}.get(nome)))
        self.scrivi(LISTA)
        self.scrivi(f"{DNS}\n", sp.RETE)
        self.modo(sp.CHIUSO)
        self.righe: list[str] = []
        self.registro = sp.Registro(self.cartella / "fermati.json", lambda: ADESSO, self.righe.append)

    def cambia(self, nome, valore):
        self.enterContext(mock.patch.object(sp, nome, valore))

    def scrivi(self, testo, nome=sp.ELENCO):
        (self.cartella / nome).write_text(testo, encoding="utf-8")
        (self.cartella / nome).chmod(0o644)

    def modo(self, modo, **altro):
        self.scrivi(json.dumps({"modo": modo} | altro), sp.MODO)

    def letto(self):
        return json.loads((self.cartella / sp.MODO).read_text(encoding="utf-8"))



class Elenco(Base):
    def no(self, testo, pezzo):
        self.scrivi(testo)
        with self.assertRaisesRegex(sp.Rifiuto, pezzo):
            sp.leggi_elenco(self.cartella)

    def test_quello_di_partenza_e_sano_e_ogni_riga_ha_un_perche(self):
        voci = sp.leggi_testo(sp.DI_PARTENZA)
        self.assertTrue(all(v.perche for v in voci.values()))
        for sito in (*sp.PROVATI, "api.telegram.org", "pypi.org", "sonarcloud.io"):
            self.assertFalse(sp.trova(voci, sito).no)
        self.assertEqual(sp.trova(voci, "derp4g.tailscale.com").solo, {"root"})

    def test_i_modelli_li_chiama_solo_il_contenitore(self):
        voci = sp.leggi_testo(sp.DI_PARTENZA)
        for sito in ("openrouter.ai", "api.groq.com", "generativelanguage.googleapis.com", "integrate.api.nvidia.com", "api.cohere.com", "api.cloudflare.com"):
            self.assertEqual(sp.trova(voci, sito).solo, {sp.CONTENITORI}, sito)

    def test_i_magazzini_dove_chiunque_lascia_file_non_ci_sono(self):
        voci = sp.leggi_testo(sp.DI_PARTENZA)
        for sito in ("storage.googleapis.com", "upload.pypi.org", "uploads.github.com", "ladro.blob.core.windows.net", "s3.amazonaws.com"):
            self.assertIsNone(sp.trova(voci, sito), sito)

    def test_una_riga_sbagliata_rovina_tutto(self):
        for testo, pezzo in ((f"{BUONO}\n", "perché"), ("*.com # x\n", "scritto male"), ("192.0.2.4 # x\n", "scritto male"), ("Grande.test # x\n", "scritto male"),
                             ("no # x\n", "scritto male"), (f"{BUONO} solo: # x\n", "sconosciuta"), (f"{BUONO} tutti # x\n", "sconosciuta"),
                             (f"{BUONO} # x\n{BUONO} # y\n", "due volte"), ("# solo un commento\n", "vuoto"), ("", "vuoto")):
            with self.subTest(testo=testo):
                self.no(testo, pezzo)

    def test_manca_o_non_si_legge(self):
        (self.cartella / sp.ELENCO).write_bytes(b"\xff\xfe")
        with self.assertRaisesRegex(sp.Rifiuto, "UnicodeDecodeError"):
            sp.leggi_elenco(self.cartella)
        with self.assertRaisesRegex(sp.Rifiuto, "FileNotFoundError"):
            sp.leggi_elenco(self.cartella / "altrove")

    def test_lo_scrive_solo_l_amministratore(self):
        foglio = self.cartella / sp.ELENCO
        foglio.chmod(0o666)
        with self.assertRaisesRegex(sp.Rifiuto, "non è l'amministratore"):
            sp.leggi_elenco(self.cartella)
        foglio.chmod(0o644)
        with mock.patch.object(sp, "PADRONE", os.getuid() + 1), self.assertRaisesRegex(sp.Rifiuto, "non è l'amministratore"):
            sp.leggi_elenco(self.cartella)

    def test_un_tubo_o_un_rimando_non_valgono(self):
        foglio = self.cartella / sp.ELENCO
        foglio.rename(self.cartella / "vero.txt")
        foglio.symlink_to(self.cartella / "vero.txt")
        with self.assertRaises(sp.Rifiuto):
            sp.leggi_elenco(self.cartella)
        foglio.unlink()
        os.mkfifo(foglio)
        with self.assertRaisesRegex(sp.Rifiuto, "foglio normale"):
            sp.leggi_elenco(self.cartella)

    def test_l_asterisco_vale_solo_sotto(self):
        voci = sp.leggi_elenco(self.cartella)
        self.assertEqual(sp.trova(voci, "a.b.sotto.esempio.test").nome, "*.sotto.esempio.test")
        for nome in ("sotto.esempio.test", "altrosotto.esempio.test", f"{BUONO}.ladro.test", "esempio.test"):
            self.assertIsNone(sp.trova(voci, nome), nome)

    def test_il_modo_rovinato_vale_chiuso(self):
        self.modo(sp.AVVISO)
        self.assertEqual(sp.leggi_modo(self.cartella)["modo"], sp.AVVISO)
        for testo in ("", "[]", '{"modo": "aperto"}', '{"modo": "avviso", "prova": "x"}'):
            self.scrivi(testo, sp.MODO)
            self.assertEqual(sp.leggi_modo(self.cartella)["modo"], sp.CHIUSO, testo)
        self.assertEqual(sp.leggi_modo(self.cartella / "altrove")["modo"], sp.CHIUSO)

    def test_il_foglio_della_rete_vale_solo_se_e_sano_e_di_casa(self):
        foglio = self.cartella / sp.RETE
        self.assertEqual(sp.leggi_dns(self.cartella), DNS)
        for testo in ("", "nome.test", "8.8.8.8", "192.0.2.1", "127.0.0.1", f"{DNS} accept", f"{DNS}\n8.8.8.8", "fe80::1", " " * 200 + DNS):
            self.scrivi(testo, sp.RETE)
            self.assertEqual(sp.leggi_dns(self.cartella), "", testo)
        self.scrivi(DNS, sp.RETE)
        foglio.chmod(0o666)
        self.assertEqual(sp.leggi_dns(self.cartella), "")
        foglio.unlink()
        self.assertEqual(sp.leggi_dns(self.cartella), "")

    def test_l_indirizzo_di_chi_da_i_nomi_lo_dice_il_sistema(self):
        foglio = self.cartella / "resolv.conf"
        foglio.write_text(f"# x\nnameserver 8.8.8.8\nnameserver fe80::1\nnameserver {DNS}\nsearch {DNS}\n", encoding="utf-8")
        self.assertEqual(sp.dns_del_sistema(foglio), DNS)
        for testo in ("nameserver 8.8.8.8\n", f"nameserver {DNS}\nnameserver {ipaddress.ip_address(DNS) - 1}\n"):
            foglio.write_text(testo, encoding="utf-8")
            with self.assertRaisesRegex(sp.Rifiuto, "non cambio niente"):
                sp.dns_del_sistema(foglio)

    def test_mettere_e_togliere_un_sito(self):
        sp.cambia_elenco(["metti", "nuovo.esempio.test", "http", "solo:casa,root", "serve", "a  questo"], self.cartella)
        voce = sp.leggi_elenco(self.cartella)["nuovo.esempio.test"]
        self.assertEqual((voce.http, voce.solo, voce.perche), (True, {"casa", "root"}, "serve a questo"))
        sp.cambia_elenco(["togli", "nuovo.esempio.test"], self.cartella)
        self.assertEqual((self.cartella / sp.ELENCO).read_text(encoding="utf-8"), LISTA)
        for parole in (["togli", "mai.visto.test"], ["metti", "senza.perche.test"], ["metti", BUONO, "doppio"]):
            with self.assertRaises(sp.Rifiuto):
                sp.cambia_elenco(parole, self.cartella)
        self.assertEqual((self.cartella / sp.ELENCO).read_text(encoding="utf-8"), LISTA)


class Regole(unittest.TestCase):
    """Le regole vere si provano su una rete finta (foglio nella richiesta): qui si controlla che nessuna sparisca."""

    def setUp(self):
        self.chiuse, self.aperte = (sp.testo_regole(modo, 991, 996, DNS) for modo in (sp.CHIUSO, sp.AVVISO))

    def pezzo(self, testo, catena):
        return testo.partition(f" chain {catena} {{")[2].partition("\n }")[0]

    def test_tutto_passa_dal_portiere(self):
        for testo in (self.chiuse, self.aperte):
            devia = self.pezzo(testo, "devia")
            for riga in ("udp dport 53 redirect to :3184", "tcp dport 443 redirect to :3181", "tcp dport 80 redirect to :3182", "meta l4proto tcp redirect to :3183"):
                self.assertIn(riga, devia)
            self.assertLess(devia.index("udp dport 53"), devia.index("meta skuid 0"))  # nemmeno root chiede i nomi da un'altra parte
            for catena in ("nomi_uscita", "nomi_contenitori"):
                self.assertIn("jump devia", self.pezzo(testo, catena))
        self.assertIn("meta l4proto udp redirect to :3183", self.chiuse)
        self.assertNotIn("meta l4proto udp redirect", self.aperte)

    def test_chiuso_vuol_dire_chiuso(self):
        for catena in ("esce", "attraversa"):
            chiuse, aperte = self.pezzo(self.chiuse, catena), self.pezzo(self.aperte, catena)
            self.assertIn("policy drop", chiuse)
            self.assertTrue(chiuse.endswith("  reject"), chiuse)
            self.assertTrue(aperte.endswith(" accept"), aperte)
            self.assertIn("log prefix", chiuse)
            self.assertIn("log prefix", aperte)
        self.assertIn("meta skuid 991 tcp dport { 80, 443 }", self.chiuse)
        self.assertNotIn("\n  meta skuid 991 ct mark", self.chiuse)

    def test_da_chiuso_si_esce_solo_per_queste_strade(self):
        """Una strada in più, o una in meno, si deve vedere qui."""
        passa = " ct mark set ct mark and 0x00ffffff or 0x52000000 accept"
        strade = [r.strip().removesuffix(passa).removesuffix(" accept") for r in self.pezzo(self.chiuse, "esce").splitlines() if r.endswith(" accept")]
        comuni = ["ct direction reply", "meta l4proto { icmp, ipv6-icmp } ct state related", 'oifname "docker0"', 'oifname "br-*"', "ct mark and 0xff000000 == 0x52000000"]
        self.assertEqual(sorted(strade), sorted([
            *comuni, "fib daddr type local", "meta skuid 0 meta mark and 0xff0000 == 0x80000 counter name tailscale", 'meta skuid 0 oifname "tailscale0"',
            "meta skuid 991 tcp dport { 80, 443 }", "meta skuid 991 ip daddr 169.254.169.254 udp dport 53", f"meta skuid 0 ip daddr {DENTRO}",
            f"ip daddr {DENTRO} tcp dport 3260", "ip daddr 169.254.169.254 udp dport { 67, 123 }", "ip daddr 255.255.255.255 udp sport 68 udp dport 67",
            "meta skuid 996 udp dport 123",
            "icmpv6 type { nd-router-solicit, nd-neighbor-solicit, nd-neighbor-advert, mld-listener-report, mld2-listener-report }"]))
        attraversa = [r.strip().removesuffix(" accept") for r in self.pezzo(self.chiuse, "attraversa").splitlines() if r.endswith(" accept")]
        self.assertEqual(sorted(attraversa), sorted(comuni))

    def test_chi_entra_riceve_risposta_e_tailscale_passa(self):
        esce = self.pezzo(self.chiuse, "esce")
        self.assertIn("ct direction reply accept", esce)
        self.assertIn("meta skuid 0 meta mark and 0xff0000 == 0x80000 counter name tailscale", esce)
        self.assertIn(f"ip daddr {DENTRO} tcp dport 3260", esce)  # il disco della macchina
        self.assertNotIn("state established", self.chiuse)             # un collegamento aperto prima non resta aperto

    def test_quello_accettato_in_avviso_non_vale_da_chiuso(self):
        self.assertIn("== 0x52000000 accept", self.chiuse)
        self.assertNotIn("0x51000000", self.chiuse)
        self.assertNotIn("0x52000000", self.aperte)

    def test_dalla_rete_si_deviano_solo_i_contenitori(self):
        """Un vicino di rete che manda qui un pacchetto per altri non deve poter usare il portiere."""
        for testo in (self.chiuse, self.aperte):
            salti = [r.strip() for r in self.pezzo(testo, "nomi_contenitori").splitlines() if "jump" in r or "redirect" in r]
            self.assertEqual(salti, ['iifname "docker0" jump devia', 'iifname "br-*" jump devia'])

    def test_senza_il_foglio_della_rete_tutto_chiuso_tranne_l_ingresso(self):
        for modo in (sp.CHIUSO, sp.AVVISO):
            testo = sp.testo_regole(modo, 991, 996, "")
            esce = self.pezzo(testo, "esce")
            self.assertTrue(esce.endswith("  reject"))
            self.assertIn("ct direction reply accept", esce)
            self.assertIn("  meta skuid 0 tcp dport 3260 ct mark set", esce)  # il disco della macchina
            self.assertNotIn("0x51000000", testo)
            self.assertNotIn(DNS, testo)

    def test_al_portiere_non_si_bussa_da_fuori(self):
        entra = self.pezzo(self.chiuse, "entra")
        self.assertIn("tcp dport { 3181, 3182, 3183, 3184 } drop", entra)
        self.assertIn("udp dport { 3181, 3182, 3183, 3184 } drop", entra)

    def test_si_cambiano_tutte_insieme(self):
        self.assertTrue(self.chiuse.startswith("add table inet siti_permessi\ndelete table inet siti_permessi\ntable inet siti_permessi {"))
        self.assertEqual(self.chiuse.count("{"), self.chiuse.count("}"))

    def test_senza_orologio_di_sistema(self):
        self.assertNotIn("None", sp.testo_regole(sp.CHIUSO, 991, None, DNS))

    def test_i_passaggi_si_mettono_una_volta_sola(self):
        gia, mancano = Comandi(), Comandi({"-C INPUT": 1})
        for comandi in (gia, mancano):
            sp.metti_regole(Path("manca"), sp.CHIUSO, comandi, {"siti-permessi": 991}.get)
            self.assertIn("chain esce", comandi.regole())
        self.assertFalse([c for c in gia.visti if " -I " in c])
        messi = [c for c in mancano.visti if " -I " in c]
        self.assertEqual(len(messi), 2)
        self.assertTrue(all("--ctstate DNAT" in c and "--dports" in c for c in messi))

    def test_senza_l_utente_del_portiere_niente_regole(self):
        comandi = Comandi()
        with self.assertRaisesRegex(sp.Rifiuto, "installa"):
            sp.metti_regole(Path("manca"), sp.CHIUSO, comandi, lambda _nome: None)
        self.assertEqual(comandi.visti, [])

    def test_il_numero_di_un_utente(self):
        with mock.patch.object(sp.pwd, "getpwnam", side_effect=[types.SimpleNamespace(pw_uid=7), KeyError]):
            self.assertEqual(sp._uid("casa"), 7)
            self.assertIsNone(sp._uid("casa"))


class Nomi(unittest.TestCase):
    def test_il_nome_con_il_lucchetto(self):
        dati = saluto(BUONO)
        self.assertEqual(sp.nome_tls(dati), BUONO)
        self.assertEqual(sp.nome_tls(saluto(None)), "")
        for taglio in (0, 3, 5, 40, len(dati) - 1):
            self.assertIsNone(sp.nome_tls(dati[:taglio]), taglio)

    def test_il_nome_spezzato_in_piu_buste(self):
        dentro = saluto(BUONO)[5:]
        buste = b"".join(b"\x16\x03\x01" + struct.pack("!H", len(p)) + p for p in (dentro[:2], dentro[2:60], dentro[60:]))
        self.assertEqual(sp.nome_tls(buste), BUONO)

    def test_i_messaggi_strani_restano_senza_nome(self):
        nome = pezzo_nome(BUONO.encode())
        self.assertEqual(sp.nome_tls(saluto_a_mano(b"\x00\x17\x00\x00", nome)), BUONO)
        for dati in (b"SSH-2.0-x", b"\x16\x03\x01\x00\x00", b"\x16\x03\x01\x00\x04\x02\x00\x00\x00", b"\x16\x03\x01\x00\x04\x01\x00\x00\x00",
                     b"\x16\x03\x01\x00\x01\x02\x16\x03\x01", saluto_a_mano(nome, nome), saluto_a_mano(nome, pezzo_nome(CATTIVO.encode())),
                     saluto_a_mano(pezzo_nome(BUONO.encode(), specie=1)), saluto_a_mano(pezzo_nome(BUONO.encode(), bugia=1)),
                     saluto_a_mano(pezzo_nome(b"\xff\xfe.test")), saluto_a_mano(pezzo_nome(b"198.51.100.7")), saluto_a_mano(nome[:6])):
            with self.subTest(dati=dati[:60]):
                self.assertEqual(sp.nome_tls(dati), "")

    def test_il_nome_senza_lucchetto(self):
        self.assertEqual(sp.nome_web(f"GET / HTTP/1.1\r\nhost: {BUONO.upper()}:80\r\n\r\n".encode()), BUONO)
        self.assertIsNone(sp.nome_web(b"GET / HTTP/1.1\r\nHost: x"))
        for testo in ("GET / HTTP/1.0\r\n\r\n", f"GET / HTTP/1.1\r\nHost: {BUONO}\r\nHost: {CATTIVO}\r\n\r\n", "GET / HTTP/1.1\r\nHost: 198.51.100.7\r\n\r\n"):
            self.assertEqual(sp.nome_web(testo.encode()), "")

    def test_le_domande_scritte_male(self):
        buona = sp.scrivi_domanda(BUONO)
        self.assertEqual(sp.leggi_domanda(buona)[1:3], (BUONO, 1))
        for dati in (b"", buona[:20], buona[:2] + b"\x81" + buona[3:], buona[:12] + b"\xc0\x0c" + buona[14:], buona[:5] + b"\x02" + buona[6:]):
            with self.assertRaises(ValueError):
                sp.leggi_domanda(dati)

    def test_le_risposte(self):
        numero, _, _, domanda = sp.leggi_domanda(sp.scrivi_domanda(BUONO))
        risposta = sp.scrivi_risposta(numero, domanda, ["203.0.113.1", "203.0.113.2"])
        self.assertEqual(sp.leggi_indirizzi(risposta), ["203.0.113.1", "203.0.113.2"])
        rimando = b"\xc0\x0c\x00\x05\x00\x01\x00\x00\x00\x3c\x00\x04\x01a\xc0\x0c"  # un altro nome prima dell'indirizzo
        lungo = risposta[:6] + b"\x00\x03" + risposta[8:12] + domanda + b"\x01b\x00" + rimando[2:] + risposta[12 + len(domanda):]
        self.assertEqual(sp.leggi_indirizzi(lungo), ["203.0.113.1", "203.0.113.2"])
        for dati in (b"", risposta[:-3], b"\xff" * 30):
            self.assertEqual(sp.leggi_indirizzi(dati), [])


class ChiChiama(unittest.TestCase):
    DA, VERSO = ("192.0.2.2", 40000), ("198.51.100.66", 443)

    def setUp(self):
        # dentro il recinto l'elenco degli utenti del computer non c'è
        utenti = {0: types.SimpleNamespace(pw_name="root")}
        self.enterContext(mock.patch.object(sp.pwd, "getpwuid", lambda numero: utenti[numero]))

    def chi(self, *righe, di_qui=True):
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella, "tcp")
            foglio.write_text("testata\n" + "".join(f"{r}\n" for r in righe), encoding="ascii")
            return sp.chi_chiama(self.DA, self.VERSO, (str(foglio), str(foglio) + "6"), lambda _i: di_qui)

    def riga(self, uid, stato="01", verso="426433C6:01BB", davanti=""):
        return f"0: {davanti}020200C0:9C40 {davanti}{verso} {stato} 0:0 0:0 0 {uid} 0 1"

    def test_il_nome_dell_utente(self):
        self.assertEqual(self.chi(self.riga(0)), "root")
        self.assertEqual(self.chi(self.riga(0, davanti="0000000000000000FFFF0000")), "root")
        self.assertEqual(self.chi(self.riga(3999999)), "utente 3999999")

    def test_chi_ha_gia_chiuso_non_diventa_root(self):
        self.assertEqual(self.chi(self.riga(0, stato="06")), sp.SCONOSCIUTO)
        self.assertEqual(self.chi(self.riga(0, verso="426433C6:0050")), sp.SCONOSCIUTO)

    def test_un_contenitore(self):
        self.assertEqual(self.chi(self.riga(0), di_qui=False), sp.CONTENITORI)
        self.assertTrue(sp._di_qui("127.0.0.1"))
        self.assertFalse(sp._di_qui("198.51.100.66"))

    def test_dove_voleva_andare(self):
        linea = mock.Mock()
        linea.getsockopt.return_value = struct.pack("!HH4s8x", 2, 443, bytes([198, 51, 100, 66]))
        self.assertEqual(sp.destinazione_vera(linea), LADRO)


class Porta(Base):
    """Il portiere acceso davvero, con un sito finto su questo computer."""

    def setUp(self):
        super().setUp()
        self.aperti: list[tuple[str, int]] = []
        self.chi = "casa"
        self.dns: dict[str, list[str]] = {}

    def portiere(self, **altro):
        async def apri(indirizzo, porta):
            self.aperti.append((indirizzo, porta))
            if indirizzo == "192.0.2.1":
                raise ConnectionRefusedError
            return await asyncio.open_connection("127.0.0.1", self.sito)

        prova = self

        class Finto(sp.Portiere):
            async def indirizzi(self, nome):
                return prova.dns.get(nome, ["203.0.113.5"])

        return Finto(self.cartella, self.registro, chi=lambda da, verso: self.chi, verso=altro.pop("verso", lambda _l: LADRO), apri=apri, **altro)

    async def _giro(self, portiere, quale, dati, fine=True):
        async def sito(da, per):
            per.write(b"sito:" + await da.read(65536))
            await per.drain()
            per.close()

        finto = await asyncio.start_server(sito, "127.0.0.1", 0)
        self.sito = finto.sockets[0].getsockname()[1]
        porta = await asyncio.start_server(getattr(portiere, quale), "127.0.0.1", 0)
        da, per = await asyncio.open_connection("127.0.0.1", porta.sockets[0].getsockname()[1])
        try:
            per.write(dati)
            if fine:
                per.write_eof()
            with contextlib.suppress(ConnectionError):
                return await asyncio.wait_for(da.read(), 10)
            return b""
        finally:
            for cosa in (per, porta, finto):
                cosa.close()

    def chiama(self, quale="tls", dati=None, fine=True, **altro):
        return asyncio.run(self._giro(self.portiere(**altro), quale, saluto(BUONO) if dati is None else dati, fine))

    def test_dentro_l_elenco_passa_e_l_indirizzo_lo_sceglie_il_portiere(self):
        dati = saluto(BUONO)
        self.assertEqual(self.chiama(dati=dati), b"sito:" + dati)
        self.assertEqual(self.aperti, [("203.0.113.5", 443)])  # non quello del ladro
        self.assertEqual(self.registro.voci, {})

    def test_fuori_elenco_e_fermato_e_segnato(self):
        self.assertEqual(self.chiama(dati=saluto(CATTIVO)), b"")
        self.assertEqual(self.aperti, [])
        self.assertEqual(self.registro.voci[CATTIVO]["modo"], sp.CHIUSO)
        self.assertEqual(self.registro.voci[CATTIVO]["chi"], ["casa"])

    def test_un_indirizzo_senza_nome_e_fermato(self):
        for quale, dati in (("tls", saluto(None)), ("web", b"GET / HTTP/1.0\r\n\r\n"), ("altro", b"SSH-2.0-x\r\n")):
            self.assertEqual(self.chiama(quale, dati), b"", quale)
        self.assertEqual(self.aperti, [])
        self.assertEqual(list(self.registro.voci), ["indirizzo senza nome: 198.51.100.66 porta 443"])

    def test_chi_sta_zitto_resta_senza_nome(self):
        self.cambia("ATTESA", 0.1)
        self.assertEqual(self.chiama(dati=b"\x16", fine=False), b"")
        self.assertEqual(self.chiama(dati=b"\x16"), b"")
        self.assertEqual(self.aperti, [])

    def test_un_contenitore_e_fermato_come_gli_altri(self):
        self.chi = sp.CONTENITORI
        self.assertEqual(self.chiama(dati=saluto(CATTIVO)), b"")
        self.assertEqual(self.registro.voci[CATTIVO]["chi"], [sp.CONTENITORI])

    def test_un_sito_solo_per_qualcuno(self):
        dati = saluto("modelli.esempio.test")
        for chi, passa in (("casa", False), (sp.SCONOSCIUTO, False), ("root", False), (sp.CONTENITORI, True)):
            self.chi = chi
            self.assertEqual(bool(self.chiama(dati=dati)), passa, chi)

    def test_senza_lucchetto_solo_dove_e_scritto(self):
        web = "GET / HTTP/1.1\r\nHost: {}\r\n\r\n"
        self.assertTrue(self.chiama("web", web.format("web.esempio.test").encode()))
        self.assertEqual(self.aperti, [("203.0.113.5", 80)])
        self.assertEqual(self.chiama("web", web.format(BUONO).encode()), b"")
        self.assertEqual(list(self.registro.voci), [f"{BUONO} senza lucchetto"])

    def test_quello_che_si_sa_gia_e_fermato_in_silenzio(self):
        self.assertEqual(self.chiama(dati=saluto("muto.esempio.test")), b"")
        self.assertEqual(self.registro.voci, {})

    def test_elenco_mancante_o_rovinato_chiude_tutto_anche_in_solo_avviso(self):
        for modo in (sp.CHIUSO, sp.AVVISO):
            self.modo(modo)
            self.scrivi("rotto\n")
            self.assertEqual(self.chiama(), b"")
            (self.cartella / sp.ELENCO).unlink()
            self.assertEqual(self.chiama(), b"")
        self.assertEqual(self.aperti, [])

    def test_senza_il_foglio_della_rete_non_esce_niente(self):
        (self.cartella / sp.RETE).unlink()
        for modo in (sp.CHIUSO, sp.AVVISO):
            self.modo(modo)
            self.assertEqual(self.chiama(dati=saluto(CATTIVO)), b"")
            risposta, viste = self.nomi(BUONO)
            self.assertEqual((risposta[3] & 15, viste), (2, []))
        self.assertEqual(self.aperti, [])

    def test_solo_avviso_lascia_passare_ma_segna(self):
        self.modo(sp.AVVISO)
        self.assertTrue(self.chiama(dati=saluto(CATTIVO)))
        self.assertTrue(self.chiama("altro", b"SSH-2.0-x\r\n"))
        self.assertTrue(self.chiama())
        self.assertEqual(self.aperti, [LADRO, LADRO, ("203.0.113.5", 443)])
        self.assertEqual(self.registro.voci[CATTIVO]["modo"], sp.AVVISO)
        self.assertIn("lasciato passare", self.righe[0])

    def test_chi_bussa_direttamente_non_va_da_nessuna_parte(self):
        self.modo(sp.AVVISO)
        self.assertEqual(self.chiama(verso=lambda linea: linea.getsockname()), b"")
        self.assertEqual(self.chiama(verso=mock.Mock(side_effect=OSError)), b"")
        self.assertEqual(self.aperti, [])

    def test_se_un_indirizzo_non_risponde_prova_il_prossimo(self):
        self.dns[BUONO] = ["192.0.2.1", "203.0.113.5"]
        self.assertTrue(self.chiama())
        self.dns[BUONO] = ["192.0.2.1"]
        self.assertEqual(self.chiama(), b"")

    # -- le domande sui nomi

    async def _nomi(self, dati, risposta):
        """Il portiere vero, con chi sa i nomi finto accanto."""
        viste = []

        class Oracle(asyncio.DatagramProtocol):
            def connection_made(self, transport):
                self.canale = transport

            def datagram_received(self, data, addr):
                viste.append(data)
                if risposta is not None:
                    self.canale.sendto(risposta(data), addr)

        canale, _ = await asyncio.get_running_loop().create_datagram_endpoint(Oracle, local_addr=("127.0.0.1", 0))
        try:
            portiere = sp.Portiere(self.cartella, self.registro, porta_dns=canale.get_extra_info("sockname")[1])
            with mock.patch.object(sp, "leggi_dns", lambda c, vero=sp.leggi_dns: "127.0.0.1" if vero(c) else ""):
                return await portiere.nomi(dati), viste
        finally:
            canale.close()

    def nomi(self, nome, tipo=1, risposta=lambda d: sp.scrivi_risposta(d[:2], d[12:], ["8.8.8.8", "192.0.2.9", "127.0.0.1"]), dati=None):
        domanda = sp.scrivi_domanda(nome)[:-4] + struct.pack("!HH", tipo, 1)
        return asyncio.run(self._nomi(domanda if dati is None else dati, risposta))

    def test_un_nome_dell_elenco_ha_risposta_e_gli_indirizzi_di_casa_si_scartano(self):
        risposta, viste = self.nomi(BUONO)
        self.assertEqual(sp.leggi_indirizzi(risposta), ["8.8.8.8"])
        self.assertEqual(sp.leggi_domanda(viste[0])[1], BUONO)

    def test_un_nome_fuori_elenco_non_esce(self):
        """Il codice può uscire anche a pezzi dentro i nomi chiesti: la domanda non deve partire."""
        for nome in ("pezzo-di-codice.cattivo.esempio.test", "muto.esempio.test", "x.retecasa.oraclevcn.com", "localhost"):
            risposta, viste = self.nomi(nome)
            self.assertEqual((risposta[3] & 15, viste), (5, []), nome)
        self.assertEqual(list(self.registro.voci), ["pezzo-di-codice.cattivo.esempio.test"])

    def test_le_altre_domande_hanno_risposta_vuota(self):
        risposta, viste = self.nomi(BUONO, tipo=16)
        self.assertEqual((risposta[3] & 15, sp.leggi_indirizzi(risposta), viste), (0, [], []))

    def test_se_nessuno_risponde_lo_dice(self):
        self.cambia("ATTESA", 0.1)
        self.assertEqual(self.nomi(BUONO, risposta=None)[0][3] & 15, 2)
        self.assertEqual(self.nomi(BUONO, risposta=lambda d: sp.scrivi_risposta(bytes(b ^ 1 for b in d[:2]), d[12:], ["8.8.8.8"]))[0][3] & 15, 2)
        self.assertEqual(self.nomi(BUONO, dati=b"corta"), (b"", []))

    def test_elenco_rovinato_nessun_nome(self):
        self.modo(sp.AVVISO)
        self.scrivi("rotto\n")
        risposta, viste = self.nomi(BUONO)
        self.assertEqual((risposta[3] & 15, viste), (5, []))

    def test_in_solo_avviso_i_nomi_passano_ma_si_segnano(self):
        self.modo(sp.AVVISO)
        risposta, viste = self.nomi(CATTIVO)
        self.assertEqual((len(sp.leggi_indirizzi(risposta)), len(viste)), (3, 1))
        self.assertEqual(self.registro.voci[CATTIVO]["modo"], sp.AVVISO)

    def test_un_errore_della_rete_e_una_risposta_vuota(self):
        async def prova():
            domanda = sp._Domanda()
            domanda.error_received(OSError())
            domanda.datagram_received(b"tardi", None)
            return await domanda.risposta

        self.assertEqual(asyncio.run(prova()), b"")

    # -- tutto insieme

    def test_servi_con_le_prese_di_systemd(self):
        tipi = (socket.SOCK_STREAM,) * 3 + (socket.SOCK_DGRAM,) * 2
        prese = [socket.socket(socket.AF_INET, t) for t in tipi]
        for presa in prese:
            presa.bind(("127.0.0.1", 0))
            presa.setblocking(False)
        porte = [p.getsockname() for p in prese]

        async def prova():
            portiere = self.portiere()
            giro = asyncio.get_running_loop()
            lavoro = asyncio.ensure_future(sp.servi(portiere, prese, giri=6, pausa=0.1))
            await asyncio.sleep(0.05)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as linea:
                linea.setblocking(False)
                linea.sendto(b"via", porte[3])
                linea.sendto(b"corta", porte[4])
                linea.sendto(sp.scrivi_domanda(BUONO), porte[4])
                risposta = await asyncio.wait_for(giro.sock_recv(linea, 600), 5)
            await lavoro
            return risposta

        self.assertEqual(sp.leggi_indirizzi(asyncio.run(prova())), ["203.0.113.5"])
        scritto = json.loads((self.cartella / "fermati.json").read_text(encoding="utf-8"))
        self.assertEqual([k[:13] for k in scritto], ["messaggi UDP "])

    @unittest.skipUnless(sys.platform == "linux", "solo Linux risponde da tutti gli indirizzi 127.x; la porta gira lì")
    def test_la_risposta_parte_dall_indirizzo_a_cui_e_arrivata_la_domanda(self):
        """Come systemd-resolved: accetta la risposta solo da chi ha interrogato. Su Oracle questo aveva fermato tutto."""
        async def prova():
            giro = asyncio.get_running_loop()
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as nomi, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as linea:
                for presa, dove in ((nomi, ""), (linea, "127.0.0.1")):
                    presa.setblocking(False)
                    presa.bind((dove, 0))
                giro.add_reader(nomi, sp._SportelloNomi(self.portiere(), nomi).leggi)
                linea.connect(("127.0.0.2", nomi.getsockname()[1]))
                linea.send(sp.scrivi_domanda(BUONO))
                try:
                    return await asyncio.wait_for(giro.sock_recv(linea, 600), 2)
                finally:
                    giro.remove_reader(nomi)

        self.assertEqual(sp.leggi_indirizzi(asyncio.run(prova())), ["203.0.113.5"])

    def test_troppe_domande_insieme_si_buttano(self):
        portiere, presa = self.portiere(), mock.Mock()
        presa.recvmsg.return_value = (b"", [], 0, None)
        portiere.lavori = set(range(1000))
        sportello = sp._SportelloNomi(portiere, presa)
        sportello.leggi()
        self.assertEqual(len(portiere.lavori), 1000)
        presa.recvmsg.side_effect = BlockingIOError
        sportello.leggi()
        self.assertEqual(len(portiere.lavori), 1000)

    def test_le_prese_le_da_solo_systemd(self):
        with self.assertRaisesRegex(sp.Rifiuto, "systemd"):
            sp.prese_di_systemd({})
        with mock.patch.object(sp.socket, "socket") as presa:
            prese = sp.prese_di_systemd({"LISTEN_PID": str(os.getpid()), "LISTEN_FDS": "5"})
        self.assertEqual([c.kwargs["fileno"] for c in presa.call_args_list], [3, 4, 5, 6, 7])
        self.assertEqual(len(prese), 5)


class Avvisi(Base):
    def setUp(self):
        super().setUp()
        self.ora = ADESSO
        self.registro.orologio = lambda: self.ora
        self.mandati: list[str] = []
        self.va = True
        self.comandi = Comandi()

    def avvisa(self):
        self.registro.salva()

        def manda(testo):
            self.mandati.append(testo)
            return self.va

        return sp.avvisa(self.cartella, self.cartella / "fermati.json", self.cartella / "avvisati.json", manda, self.comandi, lambda: self.ora)

    def test_un_avviso_solo(self):
        self.assertFalse(self.avvisa())
        for _ in range(50):
            self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertEqual(len(self.righe), 1)
        self.assertTrue(self.avvisa())
        for passi in (60, sp.ORA, 5 * sp.ORA):
            self.ora = ADESSO + passi
            self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
            self.assertFalse(self.avvisa())
        self.assertEqual(len(self.mandati), 1)
        self.assertIn(f"{CATTIVO}: fermato, 50 volte, da casa", self.mandati[0])
        self.ora = ADESSO + sp.GIORNO + 60  # il giorno dopo ci prova ancora: si ridice
        self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertTrue(self.avvisa())

    def test_al_massimo_un_messaggio_all_ora(self):
        self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertTrue(self.avvisa())
        for n in range(20):
            self.registro.segna(f"n{n}.{CATTIVO}", "casa", sp.CHIUSO)
        self.ora += 600
        self.assertFalse(self.avvisa())
        self.ora += sp.ORA
        self.assertTrue(self.avvisa())
        self.assertIn("e altri 5", self.mandati[1])

    def test_lasciato_passare_e_poi_fermato_sono_due_notizie(self):
        self.registro.segna(CATTIVO, "casa", sp.AVVISO)
        self.assertTrue(self.avvisa())
        self.assertIn("per ora passa", self.mandati[0])
        self.ora += 2 * sp.ORA
        self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertTrue(self.avvisa())

    def test_se_non_parte_si_riprova(self):
        self.va = False
        self.registro.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertFalse(self.avvisa())
        self.va = True
        self.assertTrue(self.avvisa())

    def test_regole_sparite_si_rimettono_e_si_dice(self):
        self.comandi = Comandi({"list table": 1})
        self.assertTrue(self.avvisa())
        self.assertIn("reject", self.comandi.regole())
        self.assertIn("le ho rimesse", self.mandati[0])

    def test_il_ritorno_in_solo_avviso_si_dice_una_volta(self):
        self.modo(sp.AVVISO, motivo="prova")
        self.assertTrue(self.avvisa())
        self.ora += 2 * sp.ORA
        self.assertFalse(self.avvisa())
        self.assertIn("tornata in «solo avviso»: prova", self.mandati[0])

    def test_un_foglio_strano_non_ferma_e_non_scrive_cose_strane(self):
        foglio = self.cartella / "fermati.json"
        for testo in ("rotto", "[]", '{"a": 1, "b": {"ultima": "x"}}'):
            foglio.write_text(testo, encoding="utf-8")
            self.assertFalse(self.avvisa())
        foglio.unlink()
        os.mkfifo(foglio)
        self.assertFalse(self.avvisa())
        foglio.unlink()
        foglio.write_text(json.dumps({"a\n[clicca](http://x)": {"ultima": ADESSO, "volte": [1], "chi": "x\n"}}), encoding="utf-8")
        self.assertTrue(self.avvisa())
        self.assertNotIn("](", self.mandati[0])
        self.assertEqual(self.mandati[0].count("\n"), 2)

    def test_la_memoria_non_cresce_senza_fine(self):
        for n in range(sp.VOCI_MASSIME + 50):
            self.registro.segna(f"n{n}.test", "casa", sp.CHIUSO)
        self.assertEqual(len(self.registro.voci), sp.VOCI_MASSIME + 1)
        self.assertEqual(self.registro.voci[sp.TROPPI]["volte"], 50)
        self.registro.salva()
        nuovo = sp.Registro(self.cartella / "fermati.json", lambda: ADESSO + 2 * sp.GIORNO, self.righe.append)
        nuovo.segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertEqual(list(nuovo.voci), [CATTIVO])

    def test_senza_altro_il_registro_scrive_dove_legge_systemd(self):
        detto = io.StringIO()
        with contextlib.redirect_stdout(detto):
            sp.Registro(self.cartella / "altro.json").segna(CATTIVO, "casa", sp.CHIUSO)
        self.assertEqual(detto.getvalue(), f"FERMATO: {CATTIVO} (da casa)\n")

    def test_il_messaggio_passa_dal_portachiavi(self):
        visti = []

        class Sportello(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                visti.append((self.path, self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                """Zitto."""

        sito = http.server.HTTPServer(("127.0.0.1", 0), Sportello)
        self.addCleanup(sito.server_close)
        threading.Thread(target=sito.handle_request, daemon=True).start()
        posto = self.cartella / "p"
        porta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(porta.close)
        porta.bind(str(posto))
        porta.listen()

        def risponde():
            for dato in (b'{"ok": "biglietto-finto"}\n', b'{"no": "chiuso"}\n'):
                linea, _ = porta.accept()
                with linea:
                    visti.append(json.loads(linea.recv(4096)))
                    linea.sendall(dato)

        threading.Thread(target=risponde, daemon=True).start()
        self.assertTrue(sp.manda("ciao", posto, sito.server_port))
        self.assertEqual(visti[1], ("/avvisi/sendMessage", "Bearer biglietto-finto", {"text": "ciao"}))
        self.assertFalse(sp.manda("ciao", posto, sito.server_port))
        self.assertFalse(sp.manda("ciao", self.cartella / "manca"))


class Accendere(Base):
    TAILSCALE = {"list counter": "counter x { packets 12 bytes 3 }"}

    def setUp(self):
        super().setUp()
        self.modo(sp.AVVISO)
        self.comandi = Comandi(uscite=self.TAILSCALE)

    def chiudi(self, risponde=lambda _n: True):
        return sp.chiudi(self.cartella, self.comandi, risponde, lambda: ADESSO)

    def test_chiudere_prepara_prima_il_ritorno(self):
        self.assertIn("conferma", self.chiudi()[0])
        ritorno = next(n for n, c in enumerate(self.comandi.visti) if c.startswith("systemd-run --on-active=300") and c.endswith("torna"))
        regole = next(n for n, c in enumerate(self.comandi.visti) if c.startswith("/usr/sbin/nft -f"))
        self.assertLess(ritorno, regole)
        self.assertEqual(self.letto(), {"modo": sp.CHIUSO, "prova": ADESSO, "motivo": ""})
        self.assertIn("systemctl restart siti-permessi.service", self.comandi.visti)
        with self.assertRaisesRegex(sp.Rifiuto, "già chiusa"):
            self.chiudi()

    def test_se_qualcosa_non_va_non_si_chiude(self):
        def resta_aperta(pezzo, **altro):
            with self.assertRaisesRegex((sp.Rifiuto, subprocess.CalledProcessError), pezzo):
                self.chiudi(**altro)
            self.assertEqual(self.letto()["modo"], sp.AVVISO)

        resta_aperta("api.github.com", risponde=lambda nome: "github" not in nome)
        self.comandi = Comandi(uscite={"list counter": "packets 0 bytes 0"})
        resta_aperta("Tailscale")
        self.comandi = Comandi({"systemd-run": 1}, self.TAILSCALE)
        resta_aperta("systemd-run")
        self.scrivi("rotto\n")
        resta_aperta("perché|scritto male")

    def test_senza_conferma_torna_da_sola(self):
        self.chiudi()
        self.assertIn("Nessuna conferma", sp.torna(self.cartella, self.comandi)[0])
        self.assertEqual(self.letto()["modo"], sp.AVVISO)
        self.assertNotIn("  reject", self.comandi.regole())

    def test_con_la_conferma_resta_chiusa(self):
        self.chiudi()
        for entrato, risponde, pezzo in ((False, True, "collegamento nuovo"), (True, False, "non rispondono")):
            with self.assertRaisesRegex(sp.Rifiuto, pezzo):
                sp.conferma(self.cartella, self.comandi, lambda _n, r=risponde: r, lambda _q, e=entrato: e)
            self.assertEqual(self.letto()["prova"], ADESSO)
        sp.conferma(self.cartella, self.comandi, lambda _n: True, lambda quando: quando == ADESSO)
        self.assertEqual(self.letto(), {"modo": sp.CHIUSO, "prova": 0, "motivo": ""})
        self.assertIn("confermata", sp.torna(self.cartella, self.comandi)[0])
        self.assertEqual(self.letto()["modo"], sp.CHIUSO)
        with self.assertRaisesRegex(sp.Rifiuto, "niente da confermare"):
            sp.conferma(self.cartella, self.comandi)

    def test_un_riavvio_senza_conferma_torna_in_solo_avviso(self):
        self.chiudi()
        self.assertIn("avviso", sp.regole(self.cartella, self.comandi)[0])
        self.assertEqual(self.letto()["modo"], sp.AVVISO)
        self.modo(sp.CHIUSO)
        self.assertIn("chiuso", sp.regole(self.cartella, self.comandi)[0])
        self.assertIn("  reject", self.comandi.regole())

    def test_solo_un_collegamento_ssh_nuovo_conta(self):
        proc = self.cartella / "proc"
        battiti = os.sysconf("SC_CLK_TCK")
        for numero, nome, padre, partito in ((50, "python3", 40, 900), (40, "strano) (nome", 30, 900), (30, "sshd", 20, 500), (20, "sshd", 1, 5), (60, "python3", 1, 900)):
            (proc / str(numero)).mkdir(parents=True)
            (proc / str(numero) / "stat").write_text(f"{numero} ({nome}) S {padre} " + "0 " * 17 + f"{partito * battiti} 0\n", encoding="utf-8")
        (proc / "stat").write_text("cpu 1 2\nbtime 1000\n", encoding="ascii")
        self.assertTrue(sp.entrato_dopo(1400, proc, 50))
        self.assertFalse(sp.entrato_dopo(1600, proc, 50))  # la finestra era già aperta
        self.assertFalse(sp.entrato_dopo(0, proc, 60))     # non arriva da SSH

    def test_il_sito_risponde_davvero(self):
        with mock.patch.object(sp.socket, "create_connection") as linea, mock.patch.object(sp.ssl, "create_default_context") as lucchetto:
            self.assertTrue(sp.sito_risponde("a.test"))
            self.assertEqual(lucchetto.return_value.wrap_socket.call_args.kwargs, {"server_hostname": "a.test"})
            linea.side_effect = OSError
            self.assertFalse(sp.sito_risponde("a.test"))

    def installa(self, uid=None, **altro):
        return sp.installa(self.cartella / "radice", esegui=self.comandi, uid=uid or {"siti-permessi": 991}.get, **({"trova_dns": lambda: DNS} | altro))

    def test_installa_parte_in_solo_avviso(self):
        self.installa(uid={}.get)
        radice = self.cartella / "radice"
        etc = radice / "etc/siti-permessi"
        self.assertEqual(json.loads((etc / sp.MODO).read_text())["modo"], sp.AVVISO)
        self.assertEqual((etc / sp.ELENCO).read_text(encoding="utf-8"), sp.DI_PARTENZA)
        self.assertEqual(sp.leggi_dns(etc), DNS)
        self.assertEqual((radice / "opt/siti-permessi/siti_permessi.py").read_bytes(), Path(sp.__file__).read_bytes())
        self.assertTrue(any(c.startswith("useradd") for c in self.comandi.visti))
        riparte = [c.split()[-1] for c in self.comandi.visti if c.startswith("systemctl restart")]
        self.assertEqual(riparte[-1], "siti-permessi-regole.service")
        self.assertLess(riparte.index("siti-permessi.service"), riparte.index("siti-permessi-regole.service"))

    def test_installare_di_nuovo_non_tocca_le_scelte(self):
        self.installa()
        etc = self.cartella / "radice/etc/siti-permessi"
        self.assertNotIn("Nel progetto", " ".join(self.installa()))
        (etc / sp.ELENCO).write_text(LISTA, encoding="utf-8")
        (etc / sp.MODO).write_text(json.dumps({"modo": sp.CHIUSO}), encoding="utf-8")
        righe = " ".join(self.installa())
        self.assertIn("github.com", righe)
        self.assertEqual((etc / sp.ELENCO).read_text(encoding="utf-8"), LISTA)
        self.assertEqual(json.loads((etc / sp.MODO).read_text())["modo"], sp.CHIUSO)

    def test_non_si_installa_una_copia_che_la_casa_puo_riscrivere(self):
        with self.assertRaisesRegex(sp.Rifiuto, "copia nuova di main"):
            self.installa(uid={"casa": Path(sp.__file__).stat().st_uid}.get)
        self.assertEqual(self.comandi.visti, [])

    def test_se_non_si_sa_chi_da_i_nomi_non_si_installa(self):
        with self.assertRaises(sp.Rifiuto):
            self.installa(uid={}.get, trova_dns=mock.Mock(side_effect=sp.Rifiuto("boh")))
        self.assertEqual(self.comandi.visti, [])
        self.assertFalse((self.cartella / "radice").exists())

    def test_i_servizi(self):
        for nome, testo in sp.FOGLI.items():
            self.assertNotIn("{", testo, nome)
        prese = re.findall(r"^Listen(\w+)=\S+:(\d+)$", sp.FOGLI["siti-permessi.socket"], re.M)
        self.assertEqual(prese, [("Stream", "3181"), ("Stream", "3182"), ("Stream", "3183"), ("Datagram", "3183"), ("Datagram", "3184")])
        portiere = sp.FOGLI["siti-permessi.service"]
        for riga in ("User=siti-permessi", "CapabilityBoundingSet=\n", "NoNewPrivileges=yes", "Restart=always"):
            self.assertIn(riga, portiere)
        self.assertIn("Before=network-pre.target", sp.FOGLI["siti-permessi-regole.service"])

    def test_spegni_toglie_solo_le_sue_cose(self):
        sp.spegni(self.comandi)
        self.assertIn("/usr/sbin/nft delete table inet siti_permessi", self.comandi.visti)
        self.assertEqual(len([c for c in self.comandi.visti if " -D INPUT" in c]), 2)
        self.assertFalse(any("flush" in c for c in self.comandi.visti))

    def test_stato(self):
        self.cambia("time", types.SimpleNamespace(time=lambda: ADESSO))  # ora fissa: non dipende dall'orologio vero
        fermati = self.cartella / "fermati.json"
        self.assertIn("nessuno", sp.stato(self.cartella, fermati)[-1])
        self.assertIn("Siti nell'elenco: 4", sp.stato(self.cartella, fermati))
        fermati.write_text(json.dumps({CATTIVO: {"ultima": ADESSO, "volte": 2, "chi": ["casa"]}, "vecchio.esempio.test": {"ultima": ADESSO - sp.GIORNO}}), encoding="utf-8")
        self.modo(sp.CHIUSO, prova=5, motivo="prova")
        self.scrivi("rotto\n")
        self.scrivi("rotto\n", sp.RETE)
        testo = "\n".join(sp.stato(self.cartella, fermati))
        for pezzo in ("CHIUSA", "Aspetta una conferma", "perché prova", "ATTENZIONE: nome", "foglio della rete", f"- {CATTIVO}: 2 volte, da casa"):
            self.assertIn(pezzo, testo)
        self.assertNotIn("vecchio.esempio.test", testo)


class Parole(Base):
    def lancia(self, *parole, root=True):
        detto, errori = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(detto), contextlib.redirect_stderr(errori), mock.patch.object(sp.os, "geteuid", return_value=0 if root else 1002):
            return sp.main(list(parole)), detto.getvalue() + errori.getvalue()

    def test_la_casa_puo_solo_guardare(self):
        self.cambia("stato", lambda: ["ecco"])
        self.assertEqual(self.lancia("stato", root=False), (0, "ecco\n"))
        for parole in (["spegni"], ["avviso"], ["metti", "a.test", "x"], ["togli", "a.test"], ["installa"], ["chiudi"], ["conferma"], ["torna"], ["regole"]):
            self.assertEqual(self.lancia(*parole, root=False), (1, "No: serve sudo\n"), parole)

    def test_ogni_parola_fa_la_sua_cosa(self):
        for nome in ("installa", "chiudi", "conferma", "torna", "regole", "spegni"):
            with mock.patch.object(sp, nome, lambda n=nome: [n]):
                self.assertEqual(self.lancia(nome), (0, f"{nome}\n"))
        with mock.patch.object(sp, "cambia_modo") as cambia, mock.patch.object(sp, "cambia_elenco", side_effect=lambda p: p):
            self.assertEqual(self.lancia("avviso")[0], 0)
            cambia.assert_called_once_with(sp.CARTELLA, sp.AVVISO)
            self.assertEqual(self.lancia("togli", "a.test"), (0, "togli\na.test\n"))
            self.assertEqual(self.lancia("metti", "a.test", "serve")[0], 0)
        with mock.patch.object(sp, "avvisa", side_effect=[True, False]):
            self.assertEqual(self.lancia("avvisa"), (0, "avviso mandato\n"))
            self.assertEqual(self.lancia("avvisa"), (0, ""))
        with mock.patch.object(sp, "servi", new=mock.AsyncMock()) as servi, mock.patch.object(sp, "prese_di_systemd", return_value=[]):
            self.assertEqual(self.lancia("servi"), (0, ""))
            servi.assert_awaited_once()

    def test_le_parole_sbagliate(self):
        for parole in ((), ("boh",), ("metti", "a.test"), ("togli",)):
            codice, detto = self.lancia(*parole)
            self.assertEqual((codice, detto[:8]), (1, "No: uso:"))

    def test_lanciato_come_programma(self):
        with mock.patch.object(sys, "argv", ["siti_permessi.py", "boh"]), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_path(sp.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
