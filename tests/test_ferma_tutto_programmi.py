"""O45: con «Ferma tutto» si ferma ogni programma che parte da solo, a un orario, sul Mac o sulla macchina Oracle.

Qui c'è l'elenco di quei programmi. Se ne nasce uno nuovo (nel foglio dei servizi, in un `.plist`, o in un programma che si
mette da solo un orario) la prova diventa rossa finché non legge l'interruttore, o finché non si scrive qui perché può farne a meno.
"""
import importlib
import io
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tools import ferma_tutto, pulizia_tutta, servizi_elenco, sonar_blocco_notte

RADICE = Path(__file__).resolve().parents[1]
MOTIVO = "casa ferma dalle 02:10 del 31/12: riparte quando la riaccendi"

# Si fermano: programma → le parole con cui parte da solo. `ProvaDiOgnuno` li lancia tutti con la casa ferma.
SI_FERMANO = {
    "tools/giri_da_soli.py": [], "tools/giri_del_mac.py": [], "tools/prova_da_sola.py": [], "tools/sentinella_sviluppo.py": [],
    "tools/suite_a_pezzi.py": [], "tools/mutazioni_critici.py": ["--forza"],
    "tools/oracle_posto.py": ["copia"], "tools/spezzatore_auto.py": [],
    "tools/hooks/copertura_notte.py": [],
}
# Si fermano anche questi, e hanno una prova tutta loro: qui si guarda solo che leggano l'interruttore.
CON_UNA_PROVA_LORO = {
    "tools/unioni_automatiche.sh": "tests/test_ferma_tutto.py",
    "tools/porta_issue.py": "tests/test_ferma_tutto.py",
    "tools/unisci_pronte.py": "tests/test_unisci_pronte.py",
    "tools/portiere_installa.py": "tests/test_portiere_installa.py",
    "tools/apri_sessioni.py": "tests/test_apri_sessioni.py",
    "tools/allinea_copia.py": "tests/test_allinea_copia.py",
    "tools/pulizia_tutta.py": "tests/test_ferma_tutto_programmi.py",
    "tools/sonar_blocco_notte.py": "tests/test_ferma_tutto_programmi.py",
}
# Restano accesi, e perché.
RESTANO_ACCESI = {
    "tools/visual_office.py": "è l'ufficio: lì c'è il pulsante per riaccendere, e quello che fa partire lo chiede a tools/rilancio.py, che si ferma",
    "tools/checklist_lavori.py": "guarda soltanto e manda un messaggio: non scrive nel progetto, non unisce, non lancia",
    "tools/guardia_unisci.py": "guarda soltanto se un altro servizio è vivo, e avvisa",
    "tools/siti_permessi.py": "è la porta d'uscita di Oracle, una protezione: ferma i siti fuori elenco e avvisa, non comincia nessun lavoro",
    "tools/avvio_servizi.py": "riaccende i contenitori dopo un riavvio del Mac: non comincia nessun lavoro",
    "tools/keep-awake/com.softwarehouse.ac-nosleep.plist": "tiene sveglio il Mac attaccato alla corrente: non comincia nessun lavoro",
}
# Parlano di orari ma non sono un servizio.
NON_SONO_SERVIZI = {
    "tools/servizi_elenco.py": "è il foglio dei servizi: ognuno si guarda qui sotto",
    "tools/unioni-automatiche-installa.sh": "mette l'orario a tools/unioni_automatiche.sh",
    "tools/hooks/main_protetto.py": "è un guardiano: «crontab» è una parola che cerca nei comandi",
}
# L'orario di questi sta in un foglio di docs/ che non viaggia nella copia pubblica: lì non si possono trovare.
ORARIO_SOLO_IN_DOCS = {"tools/avvio_servizi.py"}
_ORARIO = re.compile(r"StartInterval|StartCalendarInterval|OnCalendar|OnUnitActiveSec|crontab -e|lanciare da launchd|va lanciato ogni")
_LEGGE = re.compile(r"ferma_tutto\.(?:ferma|motivo)\(|\bcasa_ferma \S")


def _programma(parole: list[str]) -> str:
    """Il file del progetto che quel comando lancia; vuoto se lancia un programma messo fuori dal progetto."""
    if "-m" in parole:
        return parole[parole.index("-m") + 1].replace(".", "/") + ".py"
    return next(("tools/" + parola.partition("/tools/")[2] for parola in parole if "/tools/" in parola), "")


def con_un_orario(radice: Path, gruppi: dict) -> set[str]:
    """Tutti i programmi del progetto che partono da soli."""
    trovati = {_programma(list(servizio.comando)) for gruppo in gruppi.values() for servizio in gruppo}
    for foglio in [*radice.glob("tools/**/*.plist*"), *radice.glob("docs/*.plist*")]:
        comando = foglio.read_text(encoding="utf-8").partition("<key>ProgramArguments</key>")[2].partition("</array>")[0]
        trovati.add(_programma(re.findall(r"<string>([^<]*)</string>", comando)) or foglio.relative_to(radice).as_posix())
    for file in (file for forma in ("py", "sh") for file in radice.glob(f"tools/**/*.{forma}")):
        if _ORARIO.search(file.read_text(encoding="utf-8")):
            trovati.add(file.relative_to(radice).as_posix())
    return trovati - set(NON_SONO_SERVIZI)


def non_partono_piu(radice: Path, noti: set[str], trovati: set[str]) -> list[str]:
    """Le voci dell'elenco da togliere. Solo dove manca tutta docs/architettura (copia pubblica) i fogli di docs/ non si pretendono."""
    senza_foglio = set() if (radice / "docs" / "architettura").is_dir() else ORARIO_SOLO_IN_DOCS
    return sorted(noti - trovati - senza_foglio)


class Elenco(unittest.TestCase):
    def test_nessun_servizio_fuori_dall_elenco(self):
        noti = {*SI_FERMANO, *CON_UNA_PROVA_LORO, *RESTANO_ACCESI}
        trovati = con_un_orario(RADICE, servizi_elenco.GRUPPI)
        self.assertEqual(sorted(trovati - noti), [], "servizio nuovo: deve leggere tools/ferma_tutto.py prima di cominciare un lavoro")
        self.assertEqual(non_partono_piu(RADICE, noti, trovati), [], "non parte più da solo: va tolto da questo elenco")

    def test_senza_i_fogli_di_docs_si_perdona_solo_chi_sta_li(self):
        noti = {"tools/avvio_servizi.py", "tools/altro.py"}
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            self.assertEqual(non_partono_piu(radice, noti, set()), ["tools/altro.py"])
            (radice / "docs" / "architettura").mkdir(parents=True)
            self.assertEqual(non_partono_piu(radice, noti, set()), sorted(noti))

    def test_chi_si_ferma_legge_l_interruttore(self):
        for nome in (*SI_FERMANO, *CON_UNA_PROVA_LORO):
            with self.subTest(nome):
                self.assertRegex((RADICE / nome).read_text(encoding="utf-8"), _LEGGE)

    def test_chi_ha_una_prova_sua_ce_l_ha(self):
        for nome, prova in CON_UNA_PROVA_LORO.items():
            with self.subTest(nome):
                testo = (RADICE / prova).read_text(encoding="utf-8")
                self.assertIn(Path(nome).stem, testo)
                self.assertRegex(testo, r"ferma.tutto")

    def test_un_servizio_nuovo_si_vede(self):
        nuovo = servizi_elenco.Servizio("com.x.nuovo", "nuovo", ("{casa}/.venv/bin/python", "-m", "tools.nuovo"), "n.log", ogni_minuti=5)
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "tools" / "dentro").mkdir(parents=True)
            (radice / "tools" / "dentro" / "orario.py").write_text('{"StartCalendarInterval": 1}', encoding="utf-8")
            (radice / "tools" / "altro.py").write_text("niente orari", encoding="utf-8")
            (radice / "tools" / "x.plist.esempio").write_text(
                "<key>ProgramArguments</key><array><string>/bin/bash</string><string>__RADICE__/tools/da_plist.sh</string></array>"
                "<string>/tools/registro.log</string>", encoding="utf-8")
            self.assertEqual(con_un_orario(radice, {"nuovo": (nuovo,)}), {"tools/nuovo.py", "tools/dentro/orario.py", "tools/da_plist.sh"})


class ProvaDiOgnuno(unittest.TestCase):
    """Ogni programma, lanciato come lo lancia il suo orario, con la casa ferma: lo dice e non fa partire niente."""

    def test_con_la_casa_ferma_non_comincia_niente(self):
        vietato = mock.Mock(side_effect=AssertionError("è partito un programma"))
        with tempfile.TemporaryDirectory() as registri, mock.patch.object(ferma_tutto, "motivo", return_value=MOTIVO), \
                mock.patch.object(ferma_tutto, "ferma", return_value=True), mock.patch.object(subprocess, "run", vietato), \
                mock.patch.object(subprocess, "Popen", vietato):
            for nome, parole in SI_FERMANO.items():
                modulo = importlib.import_module(nome.removesuffix(".py").replace("/", "."))
                uscita = io.StringIO()
                with self.subTest(nome), redirect_stdout(uscita), redirect_stderr(uscita), \
                        mock.patch("tools.sistema.cartella_registri", return_value=Path(registri)):
                    if nome == "tools/spezzatore_auto.py":  # non ha un «main»: stampa quello che dice il giro
                        print(modulo.giro_auto())
                    else:
                        modulo.main(parole)
                    self.assertIn(MOTIVO, uscita.getvalue())
        vietato.assert_not_called()


class Pulizie(unittest.TestCase):
    def setUp(self):
        self.casa = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.casa / "runs").mkdir()
        self.foglio = self.casa / "runs" / ferma_tutto.FILE
        self.fatte = []

    def fasi(self, *nomi, durante=None):
        def fase(nome):
            def fai(*_):
                self.fatte.append(nome)
                if nome == durante:
                    self.foglio.write_text("spento\n", encoding="utf-8")
                return []
            return fai
        return [(nome, fase(nome)) for nome in nomi]

    def test_restano_solo_le_due_che_proteggono(self):
        self.foglio.write_text("spento\n", encoding="utf-8")
        tutte = [nome for nome, _ in pulizia_tutta.FASI]
        righe = pulizia_tutta.passo_tutto(self.casa, "20261231", applica=True, fasi=self.fasi(*tutte))
        self.assertEqual(self.fatte, ["allarme rami", "lucchetto dei rami"])
        self.assertEqual(len(righe), 1)
        self.assertIn("casa ferma", righe[0])

    def test_fermata_a_meta_del_giro(self):
        pulizia_tutta.passo_tutto(self.casa, "20261231", applica=True, fasi=self.fasi("a", "b", "c", durante="b"))
        self.assertEqual(self.fatte, ["a", "b"])

    def test_guardare_soltanto_si_puo(self):
        self.foglio.write_text("spento\n", encoding="utf-8")
        pulizia_tutta.passo_tutto(self.casa, "20261231", fasi=self.fasi("a"))
        self.assertEqual(self.fatte, ["a"])

    def test_il_blocco_di_sonar_resta_dov_e(self):
        blocco = self.casa / "runs" / "sonar-blocco.txt"
        blocco.write_text("x", encoding="utf-8")
        self.foglio.write_text("spento\n", encoding="utf-8")
        self.assertEqual(sonar_blocco_notte.esegui(self.casa, gate=True), "niente")
        self.assertTrue(blocco.exists())
        self.foglio.write_text("acceso\n", encoding="utf-8")
        self.assertEqual(sonar_blocco_notte.esegui(self.casa, gate=True), "togli")


class InterruttoreVeroNelleProve(unittest.TestCase):
    """Le prove non dipendono dal pulsante vero: con la casa ferma non diventano rosse e non restano ad aspettare."""

    def test_il_foglio_vero_non_si_legge_quelli_finti_si(self):
        with mock.patch.object(Path, "read_text", return_value="spento\n") as letto:
            self.assertFalse(ferma_tutto.ferma())
            self.assertFalse(ferma_tutto.ferma(str(ferma_tutto.RUNS)))
            self.assertEqual(ferma_tutto.motivo(), "")
            letto.assert_not_called()
            self.assertTrue(ferma_tutto.ferma(Path("una-casa-finta")))


if __name__ == "__main__":
    unittest.main()
