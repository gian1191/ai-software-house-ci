"""B76: il controllo dei pacchetti con difetti di sicurezza noti, con un pip-audit finto."""
import datetime
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import pacchetti_difetti as pd

RADICE = Path(__file__).resolve().parent.parent
OGGI = datetime.date(2026, 12, 21)


def _rapporto(*difetti):
    """Il JSON che pip-audit scrive: (pacchetto, versione, codice, alias) per ogni difetto."""
    dipendenze = [{"name": "requests", "version": "2.34.2", "vulns": []}]
    for nome, versione, codice, alias in difetti:
        dipendenze.append({"name": nome, "version": versione,
                           "vulns": [{"id": codice, "aliases": list(alias), "fix_versions": []}]})
    return json.dumps({"dependencies": dipendenze, "fixes": []})


class PipAuditFinto(unittest.TestCase):
    """Un programma `pip-audit` finto in una cartella messa in testa al PATH."""

    def setUp(self):
        self.cartella = Path(tempfile.mkdtemp())
        self.noti = self.cartella / "noti.txt"
        self.noti.write_text("", encoding="utf-8")
        self.requisiti = self.cartella / "requirements-ci.txt"
        self.requisiti.write_text("requests==2.34.2\n", encoding="utf-8")

    def tearDown(self):
        for f in sorted(self.cartella.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
        self.cartella.rmdir()

    def finto(self, uscita, testo):
        bin_dir = self.cartella / "bin"
        bin_dir.mkdir(exist_ok=True)
        (bin_dir / "uscita.json").write_text(testo, encoding="utf-8")
        programma = bin_dir / "pip-audit"
        # Il PATH della prova ha solo questa cartella: il finto è scritto in Python, senza `cat`.
        programma.write_text(f"#!{sys.executable}\nimport sys\n"
                             f"sys.stdout.write(open({str(bin_dir / 'uscita.json')!r}, encoding='utf-8').read())\n"
                             f"sys.exit({uscita})\n", encoding="utf-8")
        programma.chmod(programma.stat().st_mode | stat.S_IXUSR)
        return str(bin_dir)

    def lancia(self, percorso, oggi=OGGI):
        uscita = io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": percorso}), redirect_stdout(uscita):
            codice = pd.main(["--requisiti", str(self.requisiti), "--noti", str(self.noti)], oggi=oggi)
        return codice, uscita.getvalue()

    def test_nessun_difetto_esce_0(self):
        codice, testo = self.lancia(self.finto(0, _rapporto()))
        self.assertEqual(codice, 0)
        self.assertIn("nessun difetto nuovo", testo)

    def test_difetto_nel_foglio_dei_noti_esce_0(self):
        self.noti.write_text("# commento\n\nCVE-2026-45829 | chromadb | 2026-12-21 | nessuna versione riparata\n",
                             encoding="utf-8")
        codice, testo = self.lancia(self.finto(1, _rapporto(("chromadb", "1.5.9", "PYSEC-2026-311",
                                                              ("GHSA-f4j7-r4q5-qw2c", "CVE-2026-45829")))))
        self.assertEqual(codice, 0, testo)
        self.assertIn("1 noti e accettati", testo)

    def test_difetto_scritto_due_volte_conta_una(self):
        # pip-audit a volte ripete lo stesso difetto (succede con chromadb 1.5.9).
        self.noti.write_text("CVE-2026-45829 | chromadb | 2026-12-21 | nessuna versione riparata\n", encoding="utf-8")
        doppio = ("chromadb", "1.5.9", "PYSEC-2026-311", ("CVE-2026-45829",))
        codice, testo = self.lancia(self.finto(1, _rapporto(doppio, doppio)))
        self.assertEqual(codice, 0, testo)
        self.assertIn("(1 noti e accettati)", testo)

    def test_difetto_nuovo_esce_1_con_nome_e_codice(self):
        codice, testo = self.lancia(self.finto(1, _rapporto(("orjson", "3.13.0", "PYSEC-2026-4404",
                                                              ("CVE-2026-111186",)))))
        self.assertEqual(codice, 1)
        self.assertIn("orjson 3.13.0", testo)
        self.assertIn("PYSEC-2026-4404", testo)

    def test_noto_di_altro_pacchetto_non_copre(self):
        self.noti.write_text("CVE-2026-1 | chromadb | 2026-12-21 | prova\n", encoding="utf-8")
        codice, _ = self.lancia(self.finto(1, _rapporto(("orjson", "3.13.0", "CVE-2026-1", ()))))
        self.assertEqual(codice, 1)

    def test_noto_di_61_giorni_fa_esce_1(self):
        vecchio = (OGGI - datetime.timedelta(days=61)).isoformat()
        self.noti.write_text(f"CVE-2026-45829 | chromadb | {vecchio} | nessuna versione riparata\n", encoding="utf-8")
        codice, testo = self.lancia(self.finto(1, _rapporto(("chromadb", "1.5.9", "PYSEC-2026-311",
                                                              ("CVE-2026-45829",)))))
        self.assertEqual(codice, 1)
        self.assertIn("è ora di riguardarlo", testo)
        self.assertIn("CVE-2026-45829", testo)

    def test_noto_di_60_giorni_fa_esce_ancora_0(self):
        limite = (OGGI - datetime.timedelta(days=60)).isoformat()
        self.noti.write_text(f"CVE-2026-45829 | chromadb | {limite} | nessuna versione riparata\n", encoding="utf-8")
        codice, _ = self.lancia(self.finto(1, _rapporto(("chromadb", "1.5.9", "CVE-2026-45829", ()))))
        self.assertEqual(codice, 0)

    def test_noto_con_data_nel_futuro_esce_1(self):
        domani = (OGGI + datetime.timedelta(days=1)).isoformat()
        self.noti.write_text(f"CVE-2026-45829 | chromadb | {domani} | furbo\n", encoding="utf-8")
        codice, testo = self.lancia(self.finto(1, _rapporto(("chromadb", "1.5.9", "CVE-2026-45829", ()))))
        self.assertEqual(codice, 1)
        self.assertIn("nel futuro", testo)

    def test_percorso_che_sembra_un_opzione_esce_1_senza_lanciare(self):
        self.noti.write_text("", encoding="utf-8")
        for cattivo in ("--index-url=http://x", "a/../b.txt", "a b.txt"):
            with self.subTest(cattivo=cattivo), mock.patch.object(pd.subprocess, "run") as lancio, \
                    redirect_stdout(io.StringIO()) as uscita:
                codice = pd.main([f"--requisiti={cattivo}", "--noti", str(self.noti)], oggi=OGGI)
            self.assertEqual(codice, 1)
            self.assertIn("percorso", uscita.getvalue())
            lancio.assert_not_called()

    def test_noto_vecchio_ma_sparito_non_ferma(self):
        # Il difetto non c'è più (pacchetto aggiornato): la riga vecchia non fa più danni.
        self.noti.write_text("CVE-2026-45829 | chromadb | 2026-01-01 | vecchio\n", encoding="utf-8")
        codice, _ = self.lancia(self.finto(0, _rapporto()))
        self.assertEqual(codice, 0)

    def test_pip_audit_assente_esce_0_non_verificato(self):
        vuota = self.cartella / "vuota"
        vuota.mkdir()
        codice, testo = self.lancia(str(vuota))
        self.assertEqual(codice, 0)
        self.assertIn("non verificato", testo)

    def test_senza_rete_esce_0_non_verificato(self):
        # pip-audit senza rete si ferma con un errore e non scrive JSON.
        codice, testo = self.lancia(self.finto(1, ""))
        self.assertEqual(codice, 0)
        self.assertIn("non verificato", testo)

    def test_risposta_strana_esce_0_non_verificato(self):
        codice, testo = self.lancia(self.finto(0, json.dumps([1, 2])))
        self.assertEqual(codice, 0)
        self.assertIn("non verificato", testo)

    def test_pip_audit_che_non_finisce_esce_0_non_verificato(self):
        with mock.patch.object(pd.subprocess, "run", side_effect=pd.subprocess.TimeoutExpired("pip-audit", 1)), \
                mock.patch.object(pd.shutil, "which", return_value="/finto/pip-audit"), \
                redirect_stdout(io.StringIO()) as uscita:
            codice = pd.main(["--requisiti", str(self.requisiti), "--noti", str(self.noti)], oggi=OGGI)
        self.assertEqual(codice, 0)
        self.assertIn("non verificato", uscita.getvalue())

    def test_riga_sbagliata_nel_foglio_esce_1(self):
        self.noti.write_text("CVE-2026-45829 chromadb senza separatori\n", encoding="utf-8")
        codice, testo = self.lancia(self.finto(0, _rapporto()))
        self.assertEqual(codice, 1)
        self.assertIn("riga 1", testo)

    def test_data_sbagliata_nel_foglio_esce_1(self):
        self.noti.write_text("CVE-2026-45829 | chromadb | 21/12/2026 | data scritta male\n", encoding="utf-8")
        codice, testo = self.lancia(self.finto(0, _rapporto()))
        self.assertEqual(codice, 1)
        self.assertIn("riga 1", testo)

    def test_comando_usa_il_foglio_bloccato_senza_installare(self):
        argv = pd.comando("pip-audit", Path("requirements-ci.txt"))
        self.assertEqual(argv[:3], ["pip-audit", "-r", "requirements-ci.txt"])
        for opzione in ("--format", "json", "--disable-pip", "--require-hashes"):
            self.assertIn(opzione, argv)

    def test_oggi_di_default(self):
        with mock.patch.object(pd, "esegui_audit", return_value=None), redirect_stdout(io.StringIO()):
            self.assertEqual(pd.main(["--noti", str(self.noti)]), 0)


    def test_da_riga_di_comando(self):
        import runpy
        argv = ["pacchetti_difetti", "--requisiti", str(self.requisiti), "--noti", str(self.noti)]
        with mock.patch.dict(os.environ, {"PATH": self.finto(0, _rapporto())}), mock.patch("sys.argv", argv), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.pacchetti_difetti", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)


class FoglioDeiNotiVero(unittest.TestCase):
    def test_foglio_vero_si_legge_e_ha_chromadb(self):
        noti = pd.leggi_noti(pd.FOGLIO_NOTI.read_text(encoding="utf-8"))
        self.assertIn(("CVE-2026-45829", "chromadb"), noti)


# --- La memoria e gli altri servizi rispondono solo alla macchina stessa -------------------------

COMPOSE = RADICE / "databases" / "docker-compose.yml"


def porte_aperte_fuori(testo):
    """Le porte del foglio docker-compose pubblicate su un indirizzo diverso da 127.0.0.1."""
    problemi = []
    dentro_porte = False
    rientro_porte = 0
    for numero, riga in enumerate(testo.splitlines(), 1):
        pulita = riga.split("#", 1)[0].rstrip()
        if not pulita.strip():
            continue
        rientro = len(pulita) - len(pulita.lstrip())
        if pulita.strip() == "ports:":
            dentro_porte, rientro_porte = True, rientro
            continue
        if dentro_porte and rientro <= rientro_porte:
            dentro_porte = False
        if re.search(r"\bnetwork_mode:\s*['\"]?host", pulita):
            problemi.append(f"riga {numero}: network_mode host apre tutte le porte")
        if not dentro_porte:
            continue
        voce = pulita.strip()
        if not voce.startswith("- "):
            problemi.append(f"riga {numero}: scrivi la porta nella forma corta \"127.0.0.1:N:N\"")
            continue
        valore = voce[2:].strip().strip("'\"")
        if not valore.startswith("127.0.0.1:"):
            problemi.append(f"riga {numero}: la porta {valore} non è chiusa su 127.0.0.1")
    return problemi


class PorteSoloSullaMacchina(unittest.TestCase):
    def test_foglio_vero_ha_tutte_le_porte_su_127(self):
        testo = COMPOSE.read_text(encoding="utf-8")
        self.assertIn("127.0.0.1:8000:8000", testo)
        self.assertEqual(porte_aperte_fuori(testo), [])

    def test_copia_con_porta_aperta_a_tutti_e_rossa(self):
        copia = COMPOSE.read_text(encoding="utf-8").replace("127.0.0.1:8000:8000", "0.0.0.0:8000:8000")
        problemi = porte_aperte_fuori(copia)
        self.assertEqual(len(problemi), 1)
        self.assertIn("0.0.0.0:8000:8000", problemi[0])

    def test_copia_senza_indirizzo_e_rossa(self):
        copia = COMPOSE.read_text(encoding="utf-8").replace('"127.0.0.1:5432:5432"', '"5432:5432"')
        self.assertEqual(len(porte_aperte_fuori(copia)), 1)

    def test_forma_lunga_e_rete_host_sono_rosse(self):
        testo = ("services:\n  a:\n    ports:\n      - target: 80\n        published: 80\n"
                 "  b:\n    network_mode: host\n")
        self.assertEqual(len(porte_aperte_fuori(testo)), 3)


if __name__ == "__main__":
    unittest.main()
