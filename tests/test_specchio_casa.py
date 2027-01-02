"""O20: lo specchio dal Mac a Oracle con due cartelle finte. SSH, docker e avvisi sono finti; le chiavi sono composte qui."""
import contextlib
import io
import json
import os
import runpy
import sys
import tarfile
import tempfile
import time
import unittest
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import allinea_copia, cerca_chiavi
from tools import specchio_casa as sc

ORA = 1_800_000_000.0
FINTA = "ghp" + "_" + "a1B2" * 9
VERA = "parola-lunga-del-mac"
SENZA_FORMA = "Zq7m" + "W2xK9" + "pLr4T"  # nessuna regola la conosce e non sta in nessun foglio
DEBOLE = "pass" + 'word = "esempio-qualunque"'
PRIVATO = ".".join(("100", "100", "1", "2"))
PRIVATO_LUNGO = ":".join(("fd7a", "115c", "a1e0", "", "1"))
PUBBLICO = ".".join(("8", "8", "8", "8"))


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        radice = Path(temporanea.name).resolve()
        for nome in ("mac", "utente_mac", "registri_mac", "oracle", "utente_oracle", "registri_oracle"):
            setattr(self, nome, radice / nome)
            (radice / nome).mkdir()
        self.scrivi(f"runs/{sc.INTERRUTTORE}", "casa@casa-oracle\n")
        self.mandati: list[str] = []
        self.parole: list[str] = []
        self.muta = False
        self.stato_oracle(giro=ORA, allineato=ORA, testa="abc")
        for cambio in (mock.patch.object(sc.sistema, "nome", return_value="mac"),
                       mock.patch.object(sc.load_guard, "busy_reason", return_value=None),
                       mock.patch.object(sc, "prendi_n8n", return_value=False)):
            cambio.start()
            self.addCleanup(cambio.stop)

    def scrivi(self, nome: str, testo: str, casa: Path | None = None) -> Path:
        file = (casa or self.mac) / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")
        return file

    def stato_oracle(self, **voci):
        allinea_copia.scrivi_json(self.registri_oracle / allinea_copia.STATO, voci)

    def ssh(self, comando, input=b"", **_):
        """Un ssh finto: dall'altra parte c'è la porta vera, sulla cartella finta di Oracle."""
        if self.muta:
            return SimpleNamespace(returncode=255, stdout=b"")
        self.assertEqual(comando[0], "ssh")
        self.parole.append(comando[-1])
        uscita = io.StringIO()
        with mock.patch.object(sc.sistema, "nome", return_value="linux"), mock.patch.object(sc.time, "time", return_value=ORA):
            codice = sc.porta(comando[-1], io.BytesIO(input), self.oracle, self.utente_oracle, self.registri_oracle, uscita)
        return SimpleNamespace(returncode=codice, stdout=uscita.getvalue().encode())

    def passo(self, adesso: float = ORA, privata=lambda *_: True) -> list[str]:
        return sc.passo(self.mac, self.utente_mac, self.registri_mac, self.ssh, adesso,
                        lambda _t, testo: self.mandati.append(testo) or True, privata)

    def su_oracle(self, base: Path | None = None) -> list[str]:
        base = base or self.oracle
        return sorted(f.relative_to(base).as_posix() for f in base.rglob("*") if f.is_file())


class DalMacAOracle(Base):
    def test_un_lavoro_nuovo_arriva_e_poi_non_riparte(self):
        file = self.scrivi("runs/house-1/events.jsonl", "fatto\n")
        os.utime(file, (1_700_000_000, 1_700_000_000))
        self.assertEqual(self.passo(), ["Specchio verso Oracle: 1 file copiati, ne mancano 0."])
        copia = self.oracle / "runs/house-1/events.jsonl"
        self.assertEqual(copia.read_text(encoding="utf-8"), "fatto\n")
        self.assertEqual((int(copia.stat().st_mtime), copia.stat().st_mode & 0o777), (1_700_000_000, 0o600))
        self.assertEqual(self.passo(), [])
        self.assertEqual(self.parole, ["stato", "ricevi", "stato"])
        file.write_text("fatto e rifatto\n", encoding="utf-8")
        self.passo()
        self.assertEqual(copia.read_text(encoding="utf-8"), "fatto e rifatto\n")
        self.assertEqual(self.mandati, [])

    def test_un_file_tolto_sul_mac_resta_e_si_dice(self):
        file = self.scrivi("runs/house-1/events.jsonl", "fatto\n")
        self.passo()
        file.unlink()
        self.assertEqual(self.passo(), ["Specchio: 1 file tolti qui restano su Oracle: lo specchio non cancella."])
        self.assertTrue((self.oracle / "runs/house-1/events.jsonl").exists())
        self.assertEqual(self.passo(), [])

    def test_quello_che_non_viaggia(self):
        for nome in ("runs/.provvisorie/x", "runs/s/worktree/a.py", f"runs/{allinea_copia.TESTIMONE}", "runs/.DS_Store", "runs/s/.git/config", "runs/a.lock", "runs/chiave.pem",
                     "runs/.env", "runs/s/ambiente.env", "runs/id_ed25519"):
            self.scrivi(nome, "x")
        os.symlink(self.scrivi("fuori.txt", "x"), self.mac / "runs" / "rimando")
        self.scrivi("runs/buono.txt", "x")
        self.passo()
        self.assertEqual(self.su_oracle(), ["runs/buono.txt"])

    def test_skill_registri_e_n8n_vanno_al_loro_posto(self):
        self.scrivi(".claude/skills/mia/SKILL.md", "mia", self.utente_mac)
        script = self.scrivi(".claude/skills/mia/fai.sh", "echo", self.utente_mac)
        script.chmod(0o755)
        self.scrivi(".claude/skills/synced/altra/SKILL.md", "dal conto", self.utente_mac)
        self.scrivi(".claude/skills/casa/.casa-skill", "", self.utente_mac)
        self.scrivi(".claude/settings.json", "{}", self.utente_mac)
        os.symlink(self.scrivi("altrove/SKILL.md", "rimando", self.utente_mac).parent, self.utente_mac / ".claude/skills/seconda")
        self.scrivi("ai-software-house-office.log", "riga", self.registri_mac)
        self.scrivi("altro.log", "riga", self.registri_mac)
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", "{}")
        self.passo()
        self.assertEqual(self.su_oracle(self.utente_oracle), [f".claude/skills/{n}" for n in
                                                               ("mia/SKILL.md", "mia/fai.sh", "seconda/SKILL.md")])
        self.assertTrue(os.access(self.utente_oracle / ".claude/skills/mia/fai.sh", os.X_OK))
        self.assertEqual(self.su_oracle(), ["runs/.dal-mac/n8n/1.json", "runs/.dal-mac/registri/ai-software-house-office.log"])

    def test_i_viaggi_lunghi_si_dividono_e_il_resto_al_giro_dopo(self):
        for numero in range(3):
            self.scrivi(f"runs/{numero}.txt", "12345")
        with mock.patch.object(sc, "LOTTO", 10):
            self.passo()
        self.assertEqual(self.parole.count("ricevi"), 2)
        self.scrivi("runs/nuovo.txt", "x")
        with mock.patch.object(sc, "TEMPO_GIRO", -1):
            self.assertEqual(sc.manda(self.mac, self.utente_mac, self.registri_mac, self.fail, -1).mancano, 1)

    def test_un_file_che_sparisce_a_meta_o_troppo_grande(self):
        self.scrivi("runs/grande.txt", "x" * 20)
        with mock.patch.object(sc, "FILE_MASSIMO", 10):
            self.assertIn("1 file non copiati", self.passo()[0])
        self.assertEqual(self.su_oracle(), [])
        self.assertEqual(sc._nuovi({"runs/via": self.mac / "via"}, {}), [])
        esito = sc.Giro()
        self.assertEqual(list(sc._lotti([("runs/via", self.mac / "via", [1, 1])], set(), set(), esito, {}, time.monotonic() + 9)), [])


class Chiavi(Base):
    def test_una_chiave_ferma_lo_specchio_e_avvisa(self):
        self.scrivi("runs/s/registro.log", f"ecco {FINTA}\n")
        righe = self.passo()
        self.passo()
        self.assertEqual(self.su_oracle(), [])
        self.assertNotIn("ricevi", self.parole)
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("FERMO: in «runs/s/registro.log»", self.mandati[0])
        self.assertNotIn(FINTA, "".join(righe + self.mandati) + (self.mac / "runs" / sc.RICORDO).read_text(encoding="utf-8"))

    def test_il_valore_vero_di_una_chiave_del_mac_ferma_anche_se_non_somiglia_a_niente(self):
        with mock.patch.object(sc, "_chiavi_del_mac", return_value={VERA}):
            self.scrivi("runs/a.log", f"mi collego con {VERA}")
            self.assertIn("chiave-vera", self.passo()[0])
        self.assertEqual(self.su_oracle(), [])

    # I nomi veri dei fogli contano (sono quelli che lo specchio cerca), e nel recinto un nome da chiave non si legge (S35).
    @serve_fuori_dal_recinto("chiavi")
    def test_ogni_foglio_delle_chiavi_del_mac_entra_nel_confronto(self):
        self.scrivi("runs/a.log", f"mi collego con {VERA}")
        for base, nome in ((self.mac, ".env"), (self.mac, "databases/.env"), (self.mac, "databases/freellmapi.env"),
                           (self.utente_mac, ".house-notify/telegram.env")):
            for riga in (f"MIA_TOKEN={VERA}", f"MIA_TOKEN={VERA} # presa ieri", f"MIA_TOKEN='{VERA}'  # presa ieri"):
                with self.subTest(nome=nome, riga=riga):
                    foglio = self.scrivi(nome, riga + "\n", base)
                    self.assertIn("chiave-vera", self.passo()[0])
                    foglio.unlink()
        self.assertEqual(self.su_oracle(), [])

    @serve_fuori_dal_recinto("chiavi")
    def test_se_un_foglio_delle_chiavi_non_si_legge_non_parte_niente(self):
        self.scrivi("runs/a.log", "niente")
        (self.mac / ".env").mkdir()  # c'è, ma non è un foglio che si legge
        self.assertIn("non riesco a leggere «.env»", self.passo()[0])
        self.assertEqual((self.su_oracle(), len(self.mandati)), ([], 1))
        uscita = io.StringIO()
        self.assertEqual(sc._prova(self.mac, self.utente_mac, self.registri_mac, uscita), 1)
        self.assertIn("non partirebbe", uscita.getvalue())
        with contextlib.chdir(self.mac):
            self.assertEqual(sc._visto(self.mac, "runs/a.log", uscita), 1)

    def test_quello_che_non_si_sa_leggere_resta_qui(self):
        chiuso = io.BytesIO()
        with tarfile.open(fileobj=chiuso, mode="w:xz") as archivio:
            voce = tarfile.TarInfo(".env")
            voce.size = len(FINTA)
            archivio.addfile(voce, io.BytesIO(FINTA.encode()))
        (self.mac / "runs/a.tar.xz").write_bytes(chiuso.getvalue())
        self.scrivi("runs/buono.txt", "x")
        self.assertIn("runs/a.tar.xz", "".join(self.passo()))
        self.assertEqual(self.su_oracle(), ["runs/buono.txt"])

    def test_uno_schema_di_n8n_con_una_chiave_scritta_a_mano_resta_qui(self):
        nodo = {"parameters": {"parameters": [{"name": "Authorization", "value": f"Bearer {VERA}"}]}}
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", json.dumps({"nodes": [nodo], "connections": {}}))
        self.scrivi("runs/.provvisorie/specchio-n8n/2.json", json.dumps({"nodes": [], "connections": {}}))
        self.assertIn("n8n/1.json", "".join(self.passo()))
        self.assertEqual(self.su_oracle(), ["runs/.dal-mac/n8n/2.json"])

    def test_una_password_scritta_resta_qui_ma_il_resto_va(self):
        self.scrivi("runs/a.log", DEBOLE)
        self.scrivi("runs/b.log", "niente")
        self.assertIn("runs/a.log", "".join(self.passo()))
        self.assertEqual(self.su_oracle(), ["runs/b.log"])
        self.assertEqual(self.passo(), [])  # si dice una volta, e resta contato nello stato
        self.assertIn("1 file lasciati qui", "".join(sc.racconto(self.mac, self.registri_mac, ORA, "mac")[1]))

    def test_visto_da_titolare_poi_viaggia(self):
        file = self.scrivi("runs/a.log", f"{FINTA} {DEBOLE}")
        self.passo()
        uscita = io.StringIO()
        with contextlib.chdir(self.mac):
            self.assertEqual(sc._visto(self.mac, "runs/a.log", uscita), 0)
            self.assertEqual(sc._visto(self.mac, "runs/manca.log", uscita), 1)
        self.assertNotIn(FINTA, (self.mac / "runs" / allinea_copia.VISTI).read_text(encoding="utf-8") + uscita.getvalue())
        self.passo()
        self.assertEqual((self.oracle / "runs/a.log").read_text(encoding="utf-8"), file.read_text(encoding="utf-8"))

    def test_un_file_lasciato_qui_parte_quando_e_stato_visto(self):
        self.scrivi("runs/a.log", DEBOLE)
        self.passo()
        self.assertEqual(self.su_oracle(), [])
        with contextlib.chdir(self.mac):
            sc._visto(self.mac, "runs/a.log", io.StringIO())
        self.passo()
        self.assertIn("runs/a.log", self.su_oracle())

    def test_visto_accetta_il_nome_scritto_nell_avviso(self):
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", json.dumps({"nodes": [{"apiKey": "un-" + "esempio-lungo"}], "connections": {}}))
        self.scrivi(".claude/skills/mia/SKILL.md", DEBOLE, self.utente_mac)
        self.scrivi("ai-software-house-office.log", FINTA, self.registri_mac)
        avviso = "".join(self.passo())
        self.assertIn("«registri/ai-software-house-office.log»", avviso)
        with mock.patch.object(Path, "home", return_value=self.utente_mac), \
                mock.patch.object(sc.sistema, "cartella_registri", return_value=self.registri_mac):
            for nome in ("n8n/1.json", "skill/mia/SKILL.md", "registri/ai-software-house-office.log"):
                uscita = io.StringIO()
                self.assertEqual(sc._visto(self.mac, nome, uscita), 0, nome)
                self.assertIn(" chiavi finte", uscita.getvalue(), nome)
            for nome in ("n8n/2.json", "n8n/../../../fuori.json"):
                self.assertEqual(sc._visto(self.mac, nome, io.StringIO()), 1, nome)
        self.passo()
        self.assertEqual(self.su_oracle(), ["runs/.dal-mac/n8n/1.json", "runs/.dal-mac/registri/ai-software-house-office.log",
                                            f"runs/{allinea_copia.VISTI}"])
        self.assertEqual(self.su_oracle(self.utente_oracle), [".claude/skills/mia/SKILL.md"])

    def test_una_chiave_vera_non_si_puo_segnare_come_vista(self):
        self.scrivi("runs/a.log", VERA)
        uscita = io.StringIO()
        with contextlib.chdir(self.mac), mock.patch.object(sc, "_chiavi_del_mac", return_value={VERA}):
            self.assertEqual(sc._visto(self.mac, "runs/a.log", uscita), 1)
        self.assertFalse((self.mac / "runs" / allinea_copia.VISTI).exists())
        self.assertEqual(cerca_chiavi.nei_dati("a", VERA.encode(), {VERA}, {cerca_chiavi.impronta(VERA)})[0],
                         {cerca_chiavi.Caso("chiave-vera", cerca_chiavi.impronta(VERA))})

    def test_dentro_un_archivio_e_in_altre_forme(self):
        cassa = io.BytesIO()
        with zipfile.ZipFile(cassa, "w") as archivio:
            archivio.writestr("dentro.txt", FINTA)
        self.assertTrue(cerca_chiavi.nei_dati("a.zip", cassa.getvalue())[0])
        self.assertTrue(cerca_chiavi.nei_dati("a.txt", FINTA.encode("utf-16"))[0])
        self.assertEqual(cerca_chiavi.nei_dati("a.gz", b"\x1f\x8brotto"), (set(), False))

    def test_che_cosa_si_sa_leggere(self):
        zip_con_env = io.BytesIO()
        with zipfile.ZipFile(zip_con_env, "w") as archivio:
            archivio.writestr("dentro/.env", "x")
        tar = sc.pacco([("dentro.txt", [1, 1], b"x", False)])
        for nome, dati, atteso in (
                ("a.txt", "perché".encode(), True), ("a.txt", "perché".encode("utf-16"), True), ("a.log", b"riga \xe8 tagliata " * 3, True),
                ("a.png", b"\x89PNG\r\n\x1a\n\0\0", True), ("a.mp4", b"\0\0\0\x18ftypmp42", True), ("a.zip", zip_con_env.getvalue(), False), ("a.tar", tar, True),
                ("a.pdf", b"%PDF-1.4 stream\n" + zlib.compress(b"\0\1\2") + b"endstream", True), ("vuoto", b"", True),
                ("a.7z", b"7z\xbc\xaf'\x1c", False), ("a.db", b"SQLite", False), ("a.txt", b"SQLite format 3\0", False),
                ("a.txt", b"BZh91AY&SY" + bytes(range(128, 255)), False)):
            with self.subTest(nome=nome, dati=dati[:12]):
                self.assertEqual(cerca_chiavi.nei_dati(nome, dati)[1], atteso)

    def test_i_nomi_dei_file_di_chiavi(self):
        for nome in (".env", ".env-backup", ".env_old", ".env~", ".env.local", "prod.env.bak", "ambiente.env", "a.pem.bak", "a.jks",
                     ".git-credentials", "s/.ssh/config", "id_ed25519.vecchia", ".aws/config"):
            self.assertTrue(cerca_chiavi.nome_da_chiave(nome), nome)
        for nome in (".env.example", "prod.env.example", "ambiente.py", "a.keynote.txt", "chiave.md", "environment.txt"):
            self.assertFalse(cerca_chiavi.nome_da_chiave(nome), nome)

    def test_le_chiavi_dentro_uno_schema(self):
        def casi(**nodo):
            return cerca_chiavi.nei_dati("n8n/1.json", json.dumps({"nodes": [nodo], "connections": {}}).encode())
        for nodo in ({"name": "X-Api-Key", "value": VERA}, {"key": "authorization", "value": f"token {VERA}"}, {"apiKey": VERA},
                     {"url": f"https://esempio.it/a?api_key={VERA}"}, {"testo": f"Bearer {VERA}"}, {"testo": "Basic dXRlbnRlOnBhc3M="},
                     {"jsonHeaders": json.dumps({"X-Api-Key": VERA})}, {"name": "token", "value": f"={VERA}{{{{ $json.a }}}}"}):
            with self.subTest(nodo=nodo):
                trovati, leggibile = casi(**nodo)
                self.assertTrue(trovati and leggibile)
                self.assertFalse(any(caso.forte for caso in trovati))
        for nodo in ({"name": "Authorization", "value": "=Bearer {{ $json.token_lungo }}"}, {"name": "titolo", "value": "una frase lunga"},
                     {"authentication": "genericCredentialType"}, {"credentials": {"api": {"id": "abcdefgh", "name": "Il mio conto"}}},
                     {"testo": "Basic information"}, {"numero": 3}):
            with self.subTest(nodo=nodo):
                self.assertEqual(casi(**nodo), (set(), True))
        self.assertEqual(cerca_chiavi.nei_dati("n8n/1.json", b"{rotto"), (set(), False))

    def nel_nodo(self, **parametri):
        nodo = {"name": "Codice", "type": "n8n-nodes-base.code", "parameters": parametri}
        casi, leggibile = cerca_chiavi.nei_dati("n8n/1.json", json.dumps({"nodes": [nodo], "connections": {}}).encode())
        self.assertTrue(leggibile)
        self.assertFalse(any(caso.forte for caso in casi))
        return casi

    def test_una_chiave_scritta_nel_codice_di_un_nodo(self):
        k = SENZA_FORMA
        for codice in (f"const k = '{k}';", f'const k = "{k}";', f"const k = `{k}`;", f"// l'ho presa ieri: {k}\nreturn items;",
                       f"s.replace(/'/g, ''); const k = '{k}'", f"const t = `Ciao ${{nome}} {k}`;", f"chiama('{k}', 3)",
                       "const k = '" + "a1b2" * 5 + "';", "const k = '3f9c" + "1d27-88ab-4c1e-9f02-5b7d0e6a4c31';",
                       "const k = 'deadbeef" + "cafe1234';", "const k = 'x7Kp" + "2Qz9';", "const k = 'casetta1" + "montagna2fiumelungo3mare';",
                       "const k = '" + "-".join(("Ab1x", "KdEf", "QwZr", "Tyu7")) + "';",
                       "const k = '" + "-".join(("Ab1x", "9KdE", "QwZr", "7Tyu")) + "';", "const k = 'Estate" + "2026b!';",
                       "const k = 'kQwErTyUi" + "OpAsDfGh';", "const k = 'zxcvbnmsdf" + "ghjklqwrtp';",
                       "const k = 'xK9m" + "Pq2w';", "const k = 'qhaevkiqbu" + "azokawtifo';",
                       f"headers['X-Api-Key'] = '{VERA}'", f"const h = {{Authorization: 'Bearer {VERA}'}}", f"let chiaveSegreta = `{VERA}`"):
            with self.subTest(codice=codice):
                self.assertTrue(self.nel_nodo(jsCode=codice))
        for campo in ("functionCode", "pythonCode", "code"):
            self.assertTrue(self.nel_nodo(**{campo: f"k = '{k}'"}), campo)
        self.assertTrue(self.nel_nodo(url=f"=https://esempio.it/{{{{ $json.id + '{k}' }}}}"))  # anche nei pezzi calcolati

    def test_uno_schema_con_codice_ma_senza_chiavi_viaggia(self):
        for codice in ("const nome = $('HTTP Request1').item.json['item1Name'];", "Buffer.from(dati, 'base64').toString('utf8')",
                       "const base64AudioData = x; const priceChange7d = 1;", "fetch('https://api.esempio.it/v1/clienti?pagina=2')",
                       "const m = 'gpt-4o-mini-2024-07-18'; const c = 'claude-haiku-4-5-20251001';", "$now.format('ddMMyyyyhhmmss')",
                       "h['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'", "'2026-12-28T03:05:00.000Z'",
                       "const s = '<td style=\"background:#f4f7fa;color:#0b7a4b\">';", "t.replace(/[\\u0000-\\u001F\\u007F]/g, '')",
                       "'a%20b%3A00%3A00%2B02'", "const esa = '0123456789abcdef';", "const token = $json.access_token;", "scrivi('mario2.rossi" + "@" + "esempio1.it')",
                       "const f = 'data:image/png;base64,iVBORw0KGgo" + "a1B2" * 9 + "';", "XMLHttpRequest; genericCredentialType", "const f = 'utf8ToBase64';",
                       "const r = dati.isUserReelFeedURL;", "const a = 'abcdefghijklmnopqrstuvwxyz';", "const s = 'KOSTENVORANSCHLAG';",
                       "const t = 'MongoDB3';"):
            with self.subTest(codice=codice):
                self.assertEqual(self.nel_nodo(jsCode=codice), set())
        self.assertEqual(self.nel_nodo(documento=SENZA_FORMA), set())  # fuori dal codice un identificativo resta quello che è

    def test_uno_schema_con_una_chiave_nel_codice_resta_qui(self):
        for nome, codice in (("1", f"const k = '{SENZA_FORMA}';"), ("2", "return items;")):
            self.scrivi(f"runs/.provvisorie/specchio-n8n/{nome}.json", json.dumps({"nodes": [{"parameters": {"jsCode": codice}}], "connections": {}}))
        self.assertIn("n8n/1.json", "".join(self.passo()))
        self.assertEqual(self.su_oracle(), ["runs/.dal-mac/n8n/2.json"])

    def test_la_password_da_sola_dentro_un_indirizzo(self):
        def valori(riga):
            return cerca_chiavi.valori_veri([self.scrivi("chiavi.txt", riga + "\n")])
        inizio, fine = "postgresql://casa:", "@localhost:5432/dati"
        self.assertEqual(valori(f"DATABASE_URL={inizio}{VERA}{fine}"), {VERA, inizio + VERA + fine})
        for riga in (f"CODA=redis://:{VERA}@localhost", f"ARCHIVIO='{inizio}{VERA}{fine}' # nota", f"BASE=postgresql://localhost/dati?user=casa&password={VERA}"):
            self.assertEqual(valori(riga), {VERA}, riga)
        con_segni = valori(f"BASE={inizio}parola%21lunga@casa{fine}")
        self.assertEqual(con_segni, {"parola%21lunga@casa", "parola!lunga@casa"})
        # Uguale all'utente o al nome dei dati: è una parola qualunque, e starebbe in ogni registro. Corta: come le altre chiavi corte
        for password in ("langgraph", "archivio", "corta"):
            self.assertEqual(valori(f"BASE=postgresql://langgraph:{password}@localhost:5432/archivio"), set(), password)
        self.assertEqual(valori("PAGINA=https://esempio.it/una/pagina"), set())

    def test_la_password_da_sola_ferma_lo_specchio(self):
        foglio = self.scrivi("chiavi.txt", f"DATABASE_URL=postgresql://casa:{VERA}@localhost:5432/dati\n")
        self.scrivi("runs/a.log", f"accesso rifiutato per {VERA}")
        with mock.patch.object(sc, "_chiavi_del_mac", return_value=cerca_chiavi.valori_veri([foglio])):
            self.assertIn("chiave-vera", self.passo()[0])
        self.assertEqual((self.su_oracle(), len(self.mandati)), ([], 1))

    def test_i_valori_veri_si_leggono_dai_fogli_delle_chiavi(self):
        foglio = self.scrivi("chiavi.txt", f"# nota\nexport UNA_KEY='{VERA}'\nCORTA_KEY=abc\nINDIRIZZO=http://esempio.lungo\n")
        self.assertEqual(cerca_chiavi.valori_veri([foglio, self.mac / "manca"]), {VERA})
        self.assertEqual(sc._chiavi_del_mac(self.mac, self.utente_mac), set())


class FoglioCambiato(Base):
    """Si aggiunge una chiave al foglio quando i file sono già partiti."""

    def setUp(self):
        super().setUp()
        self.chiavi: set[str] = set()
        cambio = mock.patch.object(sc, "_chiavi_del_mac", side_effect=lambda *_: set(self.chiavi))
        cambio.start()
        self.addCleanup(cambio.stop)
        self.file = self.scrivi("runs/a.log", f"uso {VERA}")
        self.scrivi("runs/b.log", "niente")
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", json.dumps({"nodes": [{"note": VERA}], "connections": {}}))
        self.copia = self.oracle / "runs/a.log"

    def ricordo(self) -> dict:
        return allinea_copia.leggi_json(self.mac / "runs" / sc.RICORDO)

    def test_un_file_gia_partito_si_riguarda_si_dice_e_la_copia_si_svuota(self):
        self.passo()
        self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
        self.chiavi = {VERA}
        self.scrivi("runs/nuovo.log", "x")
        righe = self.passo() + self.passo(ORA + 600)
        self.assertEqual(len(self.mandati), 1)  # fermo a ogni giro, ma si dice una volta
        for pezzo in ("FERMO", "2 file già copiati", "«runs/a.log»", "le ho già svuotate"):
            self.assertIn(pezzo, self.mandati[0])
        self.assertNotIn(VERA, "".join(righe) + json.dumps(self.ricordo()))
        for nome in ("runs/a.log", "runs/.dal-mac/n8n/1.json"):
            self.assertEqual((self.oracle / nome).read_bytes(), sc.SVUOTATO)
        self.assertEqual((self.oracle / "runs/b.log").read_text(encoding="utf-8"), "niente")
        self.assertFalse((self.oracle / "runs/nuovo.log").exists())
        self.assertEqual(self.parole.count("ricevi"), 2)  # svuotata una volta sola
        # Tolta la chiave dai file, tutto riparte da solo
        self.file.write_text("uso un'altra cosa", encoding="utf-8")
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", "{}")
        self.passo(ORA + 1200)
        self.assertEqual(self.copia.read_text(encoding="utf-8"), "uso un'altra cosa")
        self.assertTrue((self.oracle / "runs/nuovo.log").exists())
        self.assertEqual(self.ricordo()["riguarda"], [])

    def test_se_la_chiave_esce_dal_foglio_il_file_uguale_a_prima_riparte(self):
        self.passo()
        self.chiavi = {VERA}
        self.passo()
        self.chiavi = {"un-altro-valore"}
        self.passo()
        self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))

    def test_se_oracle_non_prende_il_foglio_vuoto_si_dice_subito_e_si_riprova(self):
        self.passo()
        self.chiavi = {VERA}
        for guasto in (sc.Rifiuto("no"), sc.subprocess.TimeoutExpired("ssh", 1)):
            with mock.patch.object(sc, "ricevi", side_effect=guasto) if isinstance(guasto, sc.Rifiuto) else \
                    mock.patch.object(sc, "chiama", side_effect=lambda _n, parola, *_a, _g=guasto, **_k: self.cade(parola, _g)):
                self.assertIn("ancora da svuotare: 2", "".join(self.passo()))
        self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
        self.assertIn("ancora da svuotare: 1", "".join(self.con_il_posto_occupato()))
        self.passo()
        self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)

    def cade(self, parola, guasto):
        if parola == "stato":
            return {"giro": ORA, "allineato": ORA}
        raise guasto

    def con_il_posto_occupato(self) -> list[str]:
        vero = sc._scrivi

        def scrivi(posto, *resto):
            if posto.name == "a.log":
                raise OSError("occupato")
            vero(posto, *resto)
        with mock.patch.object(sc, "_scrivi", side_effect=scrivi):
            return self.passo()

    def test_se_il_foglio_non_cambia_non_si_riguarda_niente(self):
        self.passo()
        with mock.patch.object(sc, "_guarda", side_effect=self.fail):
            self.assertEqual(self.passo(), [])

    def test_il_primo_giro_dopo_questa_regola_riguarda_tutto(self):
        self.passo()
        senza = {voce: valore for voce, valore in self.ricordo().items() if voce not in ("chiavi", "riguarda")}
        allinea_copia.scrivi_json(self.mac / "runs" / sc.RICORDO, senza)
        with mock.patch.object(sc, "_guarda", return_value=True) as guarda:
            self.assertEqual(self.passo(), [])
        self.assertEqual(guarda.call_count, 3)

    def test_uno_che_somiglia_a_una_password_si_svuota_e_gli_altri_vanno(self):
        with mock.patch.object(sc, "_guarda", return_value=True):
            self.scrivi("runs/c.log", DEBOLE)
            self.scrivi("runs/grande.log", "x" * 90)
            self.passo()
        self.chiavi = {"un-altro-valore"}
        self.scrivi("runs/nuovo.log", "x")
        with mock.patch.object(sc, "FILE_MASSIMO", 80):
            righe = self.passo()
        self.assertIn("2 file non copiati", "".join(righe))
        self.assertEqual([(self.oracle / f"runs/{n}.log").read_bytes() for n in ("c", "grande", "nuovo")], [sc.SVUOTATO, sc.SVUOTATO, b"x"])
        self.assertEqual((self.ricordo()["riguarda"], self.mandati), ([], []))

    def test_se_oracle_non_risponde_un_dubbio_si_riprova(self):
        with mock.patch.object(sc, "_guarda", return_value=True):
            self.scrivi("runs/c.log", DEBOLE)
            self.passo()
        self.chiavi = {"un-altro-valore"}
        with mock.patch.object(sc, "ricevi", side_effect=sc.Rifiuto("no")):
            self.assertIn("non ha preso i file (no)", "".join(self.passo()))
        self.assertEqual(self.ricordo()["riguarda"], ["runs/c.log"])
        self.passo()
        self.assertEqual((self.oracle / "runs/c.log").read_bytes(), sc.SVUOTATO)

    def test_una_copia_vecchia_di_un_file_poi_lasciato_qui_si_riguarda(self):
        """Partito con la chiave dentro, poi cresciuto e lasciato qui: su Oracle c'è ancora la copia di prima."""
        for caso, testo, detto in (("la chiave c'è ancora", f"uso {VERA} {DEBOLE}", "«runs/a.log»"),
                                   ("la chiave era solo nella copia", DEBOLE, "1 file non copiati")):
            for visto in (False, True):
                with self.subTest(caso=caso, visto=visto):
                    self.chiavi = set()
                    self.scrivi("runs/.provvisorie/specchio-n8n/1.json", "{}")
                    self.file.write_text(f"uso {VERA}", encoding="utf-8")
                    self.passo()
                    self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
                    self.file.write_text(testo, encoding="utf-8")
                    self.passo()
                    self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
                    if visto:
                        with contextlib.chdir(self.mac):
                            sc._visto(self.mac, "runs/b.log", io.StringIO())
                    self.chiavi = {VERA}
                    self.assertIn(detto, "".join(self.passo()))
                    self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)

    def una_copia_vecchia_mentre_un_altro_ferma(self) -> Path:
        """Su Oracle due file con la chiave. Sul Mac il primo è stato pulito, il secondo no: lo specchio sta fermo."""
        altro = self.scrivi("runs/z.log", VERA)
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", "{}")
        self.passo()
        self.file.write_text("pulito ora", encoding="utf-8")
        self.chiavi = {VERA}
        avviso = "".join(self.passo())
        self.assertIn("in un file già copiato c'è una chiave: «runs/z.log»", avviso)
        self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
        self.assertIn("ci sono ancora altre copie vecchie", avviso)  # e l'avviso non dice che è tutto a posto
        self.assertEqual(self.ricordo()["riguarda"], ["runs/a.log", "runs/z.log"])
        return altro

    def test_una_copia_vecchia_si_svuota_anche_se_il_file_pulito_diventa_dubbio(self):
        altro = self.una_copia_vecchia_mentre_un_altro_ferma()
        self.file.write_text(DEBOLE, encoding="utf-8")
        altro.write_text("a posto", encoding="utf-8")
        self.assertIn("1 file non copiati", "".join(self.passo(ORA + 600)))
        self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)
        self.assertEqual(self.ricordo()["riguarda"], [])

    def test_una_copia_vecchia_si_svuota_anche_se_lo_specchio_e_ancora_fermo(self):
        self.una_copia_vecchia_mentre_un_altro_ferma()
        self.file.write_text(DEBOLE, encoding="utf-8")
        self.assertNotIn("altre copie vecchie", "".join(self.passo(ORA + 600)))
        self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)

    def test_una_copia_vecchia_si_cambia_appena_lo_specchio_riparte(self):
        altro = self.una_copia_vecchia_mentre_un_altro_ferma()
        altro.write_text("a posto", encoding="utf-8")
        self.assertIn("2 file copiati, ne mancano 0", "".join(self.passo(ORA + 600)))
        self.assertEqual(self.copia.read_text(encoding="utf-8"), "pulito ora")
        self.assertEqual(self.ricordo()["riguarda"], [])

    def test_una_copia_vecchia_che_oracle_non_cambia_resta_da_riguardare(self):
        altro = self.una_copia_vecchia_mentre_un_altro_ferma()
        altro.write_text("a posto", encoding="utf-8")
        self.assertIn("Oracle non riesce a scrivere 1 file", "".join(self.con_il_posto_occupato()))
        self.assertEqual(self.ricordo()["riguarda"], ["runs/a.log"])
        self.file.write_text(DEBOLE, encoding="utf-8")
        self.passo(ORA + 600)
        self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)

    def test_un_file_lasciato_qui_e_poi_pulito_senza_cambiare_riparte(self):
        """La copia di prima ha la chiave, e il file non cambia: cambia solo quello che lo specchio sa riconoscere."""
        self.passo()
        self.file.write_text(DEBOLE, encoding="utf-8")
        self.passo()
        self.assertIn(VERA, self.copia.read_text(encoding="utf-8"))
        self.scrivi("runs/.provvisorie/specchio-n8n/1.json", "{}")
        self.chiavi = {VERA}
        with mock.patch.object(sc, "_guarda", return_value=True), mock.patch.object(sc, "ricevi", return_value={}):
            self.passo()
        self.assertEqual((self.ricordo()["riguarda"], len(self.ricordo()["file"]["runs/a.log"])), ([], 2))

    def test_un_file_che_non_puo_essere_partito_non_ferma_gli_altri(self):
        self.scrivi("runs/dati.db", "x")  # con quel nome non parte mai, e Oracle non prenderebbe nemmeno il foglio vuoto
        self.passo()
        self.chiavi = {VERA}
        self.assertIn("le ho già svuotate", "".join(self.passo()))
        self.assertEqual(self.copia.read_bytes(), sc.SVUOTATO)
        self.assertNotIn("runs/dati.db", self.su_oracle())

    def test_riguardare_prende_al_massimo_meta_del_tempo(self):
        with mock.patch.object(sc, "_riguarda") as riguarda, mock.patch.object(sc.time, "monotonic", return_value=100):
            sc.manda(self.mac, self.utente_mac, self.registri_mac, lambda _: {}, 60)
        self.assertEqual(riguarda.call_args.args[-1], 130)

    def test_senza_piu_la_chiave_ma_con_un_dubbio_resta_qui_e_basta(self):
        with mock.patch.object(sc, "_guarda", return_value=True):
            self.scrivi("runs/c.log", VERA + DEBOLE)
            self.passo()
        self.chiavi = {VERA}
        self.passo()
        self.chiavi = {"un-altro-valore"}
        righe = "".join(self.passo())
        self.assertIn("1 file non copiati", righe)
        self.assertIn("ne mancano 0", righe)
        self.assertEqual((self.oracle / "runs/c.log").read_bytes(), sc.SVUOTATO)
        self.assertEqual(self.ricordo()["riguarda"], [])

    def test_file_tolti_illeggibili_o_senza_tempo(self):
        self.passo()
        self.chiavi = {VERA}
        self.assertEqual(sc.manda(self.mac, self.utente_mac, self.registri_mac, self.fail, -1).mancano, 3)
        self.assertEqual(len(self.ricordo()["riguarda"]), 3)
        self.file.unlink()
        with mock.patch.object(sc, "_come_sta", side_effect=OSError):
            self.assertIn("ne mancano 2", "".join(self.passo()))
        self.assertEqual(self.ricordo()["riguarda"], ["n8n/1.json", "runs/b.log"])


class MaiAlContrario(Base):
    def test_chi_dorme_non_manda(self):
        self.scrivi("runs/a.txt", "a")
        self.scrivi(f"runs/{allinea_copia.TESTIMONE}", "linux")
        self.assertIn("chi dorme non manda", self.passo()[0])
        self.assertEqual(self.parole, [])
        # e dalla macchina, finché lavora il Mac, non parte niente nemmeno con l'interruttore scritto
        self.scrivi(f"runs/{sc.INTERRUTTORE}", "mac", self.oracle)
        with mock.patch.object(sc.sistema, "nome", return_value="linux"):
            self.assertIn("chi dorme", sc.passo(self.oracle, esegui=self.fail)[0])

    def test_chi_lavora_non_riceve(self):
        with self.assertRaises(sc.Rifiuto):
            sc.ricevi(io.BytesIO(), self.mac, self.utente_mac, "mac")

    def test_spento_finche_non_c_e_l_interruttore(self):
        for scritto in ("", "-oProxyCommand=x", "due parole"):
            self.scrivi(f"runs/{sc.INTERRUTTORE}", scritto)
            self.assertEqual(self.passo(), [])
        (self.mac / "runs" / sc.INTERRUTTORE).unlink()
        self.assertEqual(self.passo(), [])
        self.assertEqual(self.parole, [])


class LaPorta(Base):
    def pacco(self, *nomi, tipo=tarfile.REGTYPE, testo=b"x"):
        cassa = io.BytesIO()
        with tarfile.open(fileobj=cassa, mode="w") as archivio:
            for nome in nomi:
                voce = tarfile.TarInfo(nome)
                voce.type, voce.linkname = tipo, "/etc/passwd" if tipo == tarfile.SYMTYPE else ""
                voce.size = len(testo) if tipo == tarfile.REGTYPE else 0
                archivio.addfile(voce, io.BytesIO(testo))
        return cassa.getvalue()

    def ricevi(self, dati):
        return sc.ricevi(io.BytesIO(dati), self.oracle, self.utente_oracle, "linux")

    def test_i_nomi_che_escono_o_non_dovevano_viaggiare(self):
        for nome in (f"runs/{allinea_copia.TESTIMONE}", "../fuori", "runs/../../fuori", "/runs/a", "./runs/a", "tools/a.py", "runs", "runs/.env", "runs/.git/config",
                     f"runs/{sc.INTERRUTTORE}", "skill/SKILL.md", "skill/synced/a", "skill/../settings.json"):
            with self.subTest(nome=nome), self.assertRaises(sc.Rifiuto):
                self.ricevi(self.pacco("runs/buono", nome))
        self.assertEqual(self.su_oracle(), [])  # se uno non va bene non se ne scrive nessuno

    def test_un_rimando_sulla_macchina_non_porta_fuori(self):
        fuori = self.oracle.parent / "fuori"
        fuori.mkdir()
        (self.oracle / "runs").mkdir()
        os.symlink(fuori, self.oracle / "runs" / "giro")
        self.assertEqual(self.ricevi(self.pacco("runs/giro/a", "runs/b")), {"arrivati": 1, "rifiutati": ["runs/giro/a"]})
        self.assertEqual((list(fuori.iterdir()), (self.oracle / "runs/b").read_bytes()), ([], b"x"))

    def test_rimandi_pacchi_rotti_troppo_grandi_e_chiavi(self):
        with self.assertRaises(sc.Rifiuto):
            self.ricevi(self.pacco("runs/a", tipo=tarfile.SYMTYPE))
        with self.assertRaises(sc.Rifiuto):
            self.ricevi(b"non sono un pacco" * 100)
        with mock.patch.object(sc, "VIAGGIO_MASSIMO", 0), self.assertRaises(sc.Rifiuto):
            self.ricevi(self.pacco("runs/a"))
        with self.assertRaises(sc.Rifiuto):
            self.ricevi(self.pacco("runs/a", testo=FINTA.encode()))
        with self.assertRaises(sc.Rifiuto):
            self.ricevi(self.pacco("runs/a", testo=b"BZh\0"))
        self.assertEqual(self.su_oracle(), [])

    def test_sa_fare_solo_due_cose(self):
        for parola in ("", "rm -rf x", "stato; ls"):
            uscita = io.StringIO()
            self.assertEqual(sc.porta(parola, io.BytesIO(), self.oracle, self.utente_oracle, self.registri_oracle, uscita), 1)
            self.assertIn("solo", json.loads(uscita.getvalue())["errore"])
        uscita = io.StringIO()
        with mock.patch.object(sc, "ricevi", side_effect=OSError("percorso segreto")):
            self.assertEqual(sc.porta("ricevi", None, self.oracle, self.utente_oracle, self.registri_oracle, uscita), 1)
        self.assertNotIn("segreto", uscita.getvalue())


class Avvisi(Base):
    def test_la_casa_accesa_in_due_posti_e_rossa(self):
        self.stato_oracle(giro=ORA, allineato=ORA, accesi=["ai-software-house-office.service"], chiavi=["runs/a"], programmi=["gh è vecchio"])
        self.passo()
        self.assertEqual([m.split()[0] for m in self.mandati], ["ROSSO:", "ROSSO:", "Su"])
        self.assertIn("accesa in due posti", self.mandati[0])
        self.assertFalse(sc.racconto(self.mac, self.registri_mac, ORA, "mac")[0])

    def test_codice_fermo_subito_ma_la_rete_solo_dopo_un_ora(self):
        self.stato_oracle(giro=ORA, problema="non leggo GitHub", tipo="rete", dal=ORA - 600)
        self.passo()
        self.assertEqual(self.mandati, [])
        self.stato_oracle(giro=ORA, problema="non leggo GitHub", tipo="rete", dal=ORA - 3601)
        self.passo()
        self.stato_oracle(giro=ORA, problema="la copia ha modifiche non salvate", tipo="sporca", dal=ORA)
        self.passo()
        self.stato_oracle(giro=ORA - 4000)
        self.passo()
        self.assertEqual(len(self.mandati), 3)
        self.assertIn("non gira più", self.mandati[2])

    def test_oracle_muta_si_dice_dopo_un_ora(self):
        self.muta = True
        self.assertIn("Riprovo", self.passo()[0])
        self.assertEqual(self.mandati, [])
        self.passo(ORA + 3601)
        self.passo(ORA + 4200)
        self.assertEqual(len(self.mandati), 1)
        self.muta = False
        self.passo(ORA + 4300)
        self.assertIsNone(allinea_copia.leggi_json(self.mac / "runs" / sc.RICORDO)["muta_dal"])

    def test_un_file_senza_posto_si_dice_e_non_ferma_gli_altri(self):
        self.scrivi("runs/s", "x")
        self.passo()
        (self.mac / "runs/s").unlink()
        self.scrivi("runs/s/a", "x")  # sul Mac è diventato una cartella, su Oracle è ancora un file
        self.scrivi("runs/b", "x")
        (self.oracle / "runs/c").mkdir()
        self.scrivi("runs/c", "x")
        righe = self.passo()
        self.assertIn("Oracle non riesce a scrivere 2 file", righe[0])
        self.assertEqual(self.su_oracle(), ["runs/b", "runs/s"])
        self.assertEqual(len(self.mandati), 1)
        self.passo()
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("non riesce a scrivere", "".join(sc.racconto(self.mac, self.registri_mac, ORA, "mac")[1]))
        self.stato_oracle(giro=ORA + 86400, allineato=ORA)
        self.passo(ORA + 86400)
        self.assertEqual(len(self.mandati), 2)  # il giorno dopo si ridice
        (self.oracle / "runs/s").unlink()
        (self.oracle / "runs/c").rmdir()
        self.passo(ORA + 86401)
        self.assertEqual(self.su_oracle(), ["runs/b", "runs/c", "runs/s/a"])
        self.assertNotIn("non riesce a scrivere", "".join(sc.racconto(self.mac, self.registri_mac, ORA, "mac")[1]))

    def test_risponde_ma_non_prende_i_file_si_dice_dopo_un_ora(self):
        self.stato_oracle(giro=ORA, allineato=ORA, accesi=["n8n"])
        self.scrivi("runs/a", "x")
        with mock.patch.object(sc, "ricevi", side_effect=sc.Rifiuto("no")):
            self.assertIn("ROSSO", self.passo()[0])  # il rosso della macchina non si perde
            self.passo(ORA + 1800)
            self.assertEqual(len(self.mandati), 1)
            self.passo(ORA + 3601)
            self.passo(ORA + 4200)
        self.assertEqual(len(self.mandati), 2)
        self.assertIn("risponde ma non prende i file (no)", self.mandati[1])
        self.passo(ORA + 4300)
        self.assertIsNone(allinea_copia.leggi_json(self.mac / "runs" / sc.RICORDO)["ferma_dal"])

    def test_la_strada_di_ssh_resta_stretta(self):
        esegui = mock.Mock(return_value=SimpleNamespace(stdout=b"{}", returncode=0))
        sc.chiama("oracle", "stato", esegui=esegui)
        comando = esegui.call_args.args[0]
        scelte = {comando[n + 1] for n, pezzo in enumerate(comando) if pezzo == "-o"}
        self.assertLessEqual({"BatchMode=yes", "StrictHostKeyChecking=yes", "ForwardAgent=no", "ClearAllForwardings=yes"}, scelte)
        self.assertEqual(comando[-2:], ["oracle", "stato"])

    def test_fuori_dalla_rete_privata_non_parte(self):
        self.assertIn("rete privata", self.passo(privata=lambda *_: False)[0])
        self.assertEqual(self.parole, [])
        for indirizzi, atteso in (([PRIVATO], True), ([PRIVATO, PUBBLICO], False), ([], False), ([PRIVATO_LUNGO], True)):
            esegui = mock.Mock(return_value=SimpleNamespace(stdout="user casa\nhostname oracle\n"))
            trova = mock.Mock(return_value=[(0, 0, 0, "", (ip, 0)) for ip in indirizzi])
            self.assertEqual(sc._nella_rete_privata("oracle", esegui, trova), atteso)
        self.assertFalse(sc._nella_rete_privata("oracle", esegui, mock.Mock(side_effect=OSError)))

    def test_computer_occupato_o_dati_vecchi(self):
        self.passo()
        with mock.patch.object(sc.load_guard, "busy_reason", return_value="carico alto"):
            self.assertIn("carico alto", self.passo(ORA + 60)[0])
            self.passo(ORA + 3700)
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("fermi alle", self.mandati[0])

    def test_una_risposta_che_non_si_capisce(self):
        for stdout, codice in ((b"boh", 0), (b"[1]", 0), (b'{"errore": "no"}', 1)):
            with self.assertRaises(OSError):
                sc.chiama("oracle", "stato", esegui=mock.Mock(return_value=SimpleNamespace(stdout=stdout, returncode=codice)))


class N8n(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.casa = Path(temporanea.name)
        self.comandi: list[list[str]] = []

    def docker(self, comando, **_):
        self.comandi.append(comando)
        if comando[1] == "cp":
            Path(comando[-1]).mkdir()
            (Path(comando[-1]) / "1.json").write_text("{}", encoding="utf-8")
        return SimpleNamespace(returncode=0)

    def test_prende_gli_schemi_e_mai_le_password(self):
        for _ in range(2):
            self.assertTrue(sc.prendi_n8n(self.casa, self.docker, "docker"))
        self.assertEqual([f.name for f in sc._scorta_n8n(self.casa).iterdir()], ["1.json"])
        tutto = " ".join(" ".join(c) for c in self.comandi)
        self.assertIn("export:workflow --backup", tutto)
        self.assertNotIn("credentials", tutto)
        self.assertTrue(sc.DENTRO_N8N.startswith("/home/"))  # è di tutti: gli schemi passano dalla cartella dell'utente del contenitore
        self.assertEqual([c[-1] for c in self.comandi[:2]], [sc.DENTRO_N8N] * 2)
        self.assertEqual(self.comandi[4][-3:], ["rm", "-rf", sc.DENTRO_N8N])  # alla fine nel contenitore non resta niente

    def test_se_n8n_non_risponde_resta_la_copia_di_prima(self):
        sc.prendi_n8n(self.casa, self.docker, "docker")
        self.assertFalse(sc.prendi_n8n(self.casa, mock.Mock(return_value=SimpleNamespace(returncode=1)), "docker"))
        self.assertFalse(sc.prendi_n8n(self.casa, mock.Mock(side_effect=OSError)))
        self.assertTrue((sc._scorta_n8n(self.casa) / "1.json").exists())

    def test_una_volta_ogni_mezz_ora(self):
        with mock.patch.object(sc, "prendi_n8n", return_value=True) as prendi:
            for adesso in (ORA, ORA + 600, ORA + 1800):
                sc._n8n_se_e_ora(self.casa, adesso, None)
        self.assertEqual(prendi.call_count, 2)


class Stato(Base):
    def lancia(self, *argomenti) -> tuple[int, str]:
        uscita = io.StringIO()
        with mock.patch.object(sc, "RADICE", self.mac), mock.patch.object(sc.sistema, "cartella_registri", return_value=self.registri_mac), \
                mock.patch.object(Path, "home", return_value=self.utente_mac), mock.patch.object(sc.programmi_voluti, "vecchi", return_value=[]), \
                mock.patch.object(sc.allinea_copia, "testa_di_main", return_value="abc"), \
                contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
            return sc.main(list(argomenti)), uscita.getvalue()

    def test_aggiornato_poi_indietro(self):
        self.stato_oracle(giro=time.time(), allineato=time.time(), testa="abc")
        with mock.patch.object(self, "stato_oracle"):
            self.passo(time.time())
        ricordo = allinea_copia.leggi_json(self.mac / "runs" / sc.RICORDO)
        sc._ricorda(self.mac, macchina=ricordo["macchina"] | {"adesso": time.time(), "giro": time.time()})
        codice, testo = self.lancia("stato")
        self.assertEqual(codice, 0, testo)
        self.assertIn("Clone aggiornato alle", testo)
        self.assertIn("lavora sul Mac", testo)
        sc._ricorda(self.mac, macchina={"testa": "vecchia"}, sentita=1, dati=1)
        codice, testo = self.lancia("stato")
        self.assertEqual(codice, 1)
        for pezzo in ("è indietro", "non gira più", "non è ancora quello di main", "non risponde", "più di un'ora"):
            self.assertIn(pezzo, testo)

    def test_spento_e_sulla_macchina(self):
        (self.mac / "runs" / sc.INTERRUTTORE).unlink()
        self.assertIn("spento", self.lancia("stato")[1])
        with mock.patch.object(sc.sistema, "nome", return_value="linux"):
            self.assertIn("Codice: allineato a main alle mai", self.lancia("stato")[1])

    def test_la_prova_conta_senza_mandare(self):
        self.scrivi("runs/a.txt", "a")
        self.scrivi("runs/b.txt", DEBOLE)
        self.assertEqual(self.lancia("prova")[0], 0)
        self.scrivi("runs/c.txt", FINTA)
        codice, testo = self.lancia("prova")
        self.assertEqual(codice, 1)
        self.assertIn("1 file pronti, 1 da lasciare qui, 1 che fermerebbero", testo)
        self.assertNotIn(FINTA, testo)
        self.assertEqual(self.su_oracle(), [])
        self.assertFalse((self.mac / "runs" / sc.RICORDO).exists())
        with mock.patch.object(Path, "read_bytes", side_effect=OSError):
            self.assertIn("0 file pronti", self.lancia("prova")[1])

    def test_le_altre_parole(self):
        self.assertEqual(self.lancia("boh")[0], 2)
        with mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": "ls"}), \
                mock.patch.object(sc.sys, "stdin", SimpleNamespace(buffer=io.BytesIO())):
            self.assertEqual(self.lancia("porta")[0], 1)
        with mock.patch.object(sc, "_visto", return_value=0) as visto:
            self.assertEqual(self.lancia("visto", "x")[0], 0)
        visto.assert_called_once()

    def test_avvio_come_programma(self):
        errori = io.StringIO()
        with mock.patch.object(sc.sys, "argv", ["specchio_casa"]), mock.patch.dict(sys.modules), \
                mock.patch.object(sc.sistema, "cartella_registri", return_value=self.registri_mac), \
                contextlib.redirect_stderr(errori), self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.specchio_casa")
            runpy.run_module("tools.specchio_casa", run_name="__main__")
        self.assertEqual(fine.exception.code, 2)
        self.assertIn("Uso:", errori.getvalue())

    def test_e_nel_giro_della_casa(self):
        from tools import pulizia_tutta
        fase = dict(pulizia_tutta.FASI)["specchio verso Oracle"]
        with mock.patch.object(sc, "passo", return_value=["r"]) as passo, mock.patch.object(pulizia_tutta.pulizia_automatica, "registra") as scrive:
            self.assertEqual((fase(self.mac, "", False, None), fase(self.mac, "", True, None)), ([], ["r"]))
        passo.assert_called_once_with(self.mac)
        scrive.assert_called_once()


if __name__ == "__main__":
    unittest.main()
