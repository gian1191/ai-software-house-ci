"""C112: prima di main le prove di questo computer partono insieme ai controlli della copia pubblica.
C113: l'attesa della copia dura quanto un suo giro, e un rosso uguale non si rifà all'infinito.

Qui `promuovi`, `promozione_pubblica` e git sono veri, su un deposito piccolo; di finto ci sono solo lo script della copia
(che risponde quello che decide la prova), Sonar e le prove lunghe."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_giro, promozione_pubblica, promuovi

IN_CORSO, VERDE, ROSSO, SCANNER, OCCUPATO = "in corso", "verde", "rosso", "scanner", "occupato"
RISPOSTE = {IN_CORSO: (3, f"candidata: {'c' * 40}\nCI della copia IN CORSO: url\n"),
            VERDE: (0, f"candidata: {'c' * 40}\nCI della copia VERDE: url\n"),
            ROSSO: (1, f"candidata: {'c' * 40}\nCI della copia ROSSO: url\n"),
            SCANNER: (2, "NON inviato: lo scanner ha trovato 1 casi\n"),
            OCCUPATO: (3, promozione_pubblica.pubblico_giro.OCCUPATO + "\n")}


class Deposito(unittest.TestCase):
    """Il deposito piccolo e la copia finta, con un orologio che va avanti solo quando il programma dorme."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa, lontano = Path(d.name) / "casa", Path(d.name) / "lontano.git"
        subprocess.run(["git", "init", "-q", "--bare", str(lontano)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.casa)], check=True)
        for chiave, valore in (("user.name", "p"), ("user.email", "p@example.com"), ("commit.gpgsign", "false")):
            self.git("config", chiave, valore)
        self.git("remote", "add", "origin", str(lontano))
        (self.casa / ".git" / "info" / "exclude").write_text("runs/\n", encoding="utf-8")
        self.salva("a.txt", "1", "main")
        self.git("switch", "-q", "-c", "sviluppo")
        self.salva("a.txt", "2", "sviluppo")
        self.script = Path(d.name) / "sync.sh"
        self.script.write_text("", encoding="utf-8")
        self.copia: list[str] = []  # le risposte della copia, in fila; l'ultima si ripete
        self.prove: list[tuple] = []
        self.esito_prove = None
        self.durante = lambda: None
        self.avvisi: list[str] = []
        self.ora = 0.0
        vero = promozione_pubblica.motivo_ci
        self.mock(promozione_pubblica, "SCRIPT", self.script)
        self.mock(promozione_pubblica, "ATTESA_OCCUPATO", 0)
        self.mock(promozione_pubblica, "motivo_sonar", lambda commit: self.sonar)
        self.mock(promozione_pubblica, "motivo_ci", lambda commit, attesa, esegui: vero(
            commit, attesa=attesa, esegui=esegui, dormi=self.dormi, orologio=lambda: self.ora))
        self.mock(promuovi, "avvisa", lambda esito, titoli: self.avvisi.append(esito))
        self.mock(promuovi, "_git", lambda args, env=None, input_=None: self.git(*args, env=env, input=input_))
        self.sonar = None

    def dormi(self, secondi):
        self.ora += secondi

    def mock(self, dove, nome, valore):
        pezza = mock.patch.object(dove, nome, valore)
        pezza.start()
        self.addCleanup(pezza.stop)

    def git(self, *args, **k):
        r = subprocess.run(["git", *args], cwd=self.casa, capture_output=True, text=True, **k)
        if r.returncode:
            raise RuntimeError(r.stderr)
        return r.stdout

    def salva(self, nome, testo, ramo):
        (self.casa / "tools").mkdir(exist_ok=True)
        (self.casa / promuovi.MANIFESTO).write_text("*.txt\ntools/\n", encoding="utf-8")
        (self.casa / nome).write_text(testo, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", testo)
        self.git("push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
        self.git("fetch", "-q", "origin")

    def finte_prove(self, albero, cartella=None, esegui=None, main="origin/main"):
        self.prove.append((albero, main))
        self.durante()
        return self.esito_prove

    def esegui(self, comando, **k):
        if comando[0] != str(self.script):
            return subprocess.run(comando, **k)
        risposta = self.copia(self.ora) if callable(self.copia) else self.copia.pop(0) if len(self.copia) > 1 else self.copia[0]
        codice, testo = RISPOSTE[risposta]
        return subprocess.CompletedProcess(comando, codice, stdout=testo, stderr="")

    def giro(self, *copia):
        self.copia = copia[0] if callable(copia[0]) else list(copia)
        vera = promozione_giro.ProveInsieme
        with mock.patch.object(promozione_giro, "ProveInsieme", lambda cartella: vera(cartella, self.esegui)):
            return promozione_giro._promuovi(self.casa, True)

    def main_di_adesso(self):
        return self.git("ls-remote", "origin", "refs/heads/main").split()[0]

    def fermo(self, prima):
        self.assertEqual(self.main_di_adesso(), prima)


class ProveInsiemeTest(Deposito):
    def setUp(self):
        super().setUp()
        self.mock(promozione_giro.promozione_verifica, "verifica", self.finte_prove)

    def test_copia_verde_dodici_minuti_dopo_le_prove_si_pubblica_senza_rifarle(self):
        esito = self.giro(lambda ora: VERDE if ora >= 12 * 60 else IN_CORSO)
        self.assertTrue(esito.startswith("promosso in main"), esito)
        self.assertEqual((len(self.prove), self.ora), (1, 12 * 60))

    def test_copia_rossa_durante_l_attesa_si_smette_subito(self):
        prima = self.main_di_adesso()
        self.assertIn("non superati", self.giro(lambda ora: ROSSO if ora >= 5 * 60 else IN_CORSO))
        self.assertEqual(self.ora, 5 * 60)
        self.fermo(prima)

    def test_l_attesa_ha_un_tetto_di_trenta_minuti(self):
        prima = self.main_di_adesso()
        self.assertIn("non sono ancora finiti", self.giro(IN_CORSO))
        self.assertEqual(self.ora, 30 * 60)
        self.fermo(prima)

    def test_copia_in_corso_e_prove_verdi_main_resta_fermo(self):
        prima = self.main_di_adesso()
        esito = self.giro(IN_CORSO)
        self.assertEqual(len(self.prove), 1)
        self.assertIn("non sono ancora finiti", esito)
        self.fermo(prima)

    def test_tutti_e_due_verdi_le_prove_si_fanno_una_volta_e_si_pubblica(self):
        prima = self.main_di_adesso()
        esito = self.giro(IN_CORSO, IN_CORSO, VERDE)
        self.assertTrue(esito.startswith("promosso in main"), esito)
        self.assertEqual(self.prove, [(promuovi.albero_filtrato("origin/sviluppo"), prima)])
        self.assertNotEqual(self.main_di_adesso(), prima)

    def test_copia_gia_verde_si_prova_come_sempre(self):
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(self.prove, [(promuovi.albero_filtrato("origin/sviluppo"), "origin/main")])

    def test_prove_rosse_fermano_e_il_rosso_non_si_ricorda(self):
        prima, self.esito_prove = self.main_di_adesso(), "le prove falliscono"
        self.assertIn("le prove falliscono", self.giro(IN_CORSO, VERDE))
        self.fermo(prima)
        self.esito_prove = None
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(len(self.prove), 2)

    def test_copia_rossa_bloccata_o_occupata_le_prove_non_partono(self):
        prima = self.main_di_adesso()
        for risposta in (ROSSO, SCANNER, OCCUPATO):
            with self.subTest(risposta):
                self.assertIn("promozione NON fatta", self.giro(risposta))
                self.assertEqual(self.prove, [])
                self.fermo(prima)

    def test_copia_che_diventa_rossa_dopo_le_prove_verdi_ferma(self):
        prima = self.main_di_adesso()
        self.assertIn("non superati", self.giro(IN_CORSO, ROSSO))
        self.fermo(prima)

    def test_sonar_che_blocca_ferma_anche_con_le_prove_verdi(self):
        prima, self.sonar = self.main_di_adesso(), "la copertura scende"
        self.assertIn("la copertura scende", self.giro(IN_CORSO, VERDE))
        self.fermo(prima)

    def test_main_cambiato_durante_le_prove_si_rifanno_e_non_si_scrive(self):
        def cambia():
            self.durante = lambda: None
            self.git("switch", "-q", "-C", "altro", "origin/main")
            self.salva("b.txt", "nuovo", "main")
        self.durante = cambia
        with self.assertRaises(RuntimeError):  # il push non è più in avanti: rifiutato, come sempre
            self.giro(IN_CORSO, VERDE)
        self.assertEqual(len(self.prove), 2)

    def test_albero_diverso_si_rifanno(self):
        insieme = promozione_giro.ProveInsieme(self.casa, self.esegui)
        self.copia = [IN_CORSO, VERDE]
        self.assertIsNone(insieme.ci(self.git("rev-parse", "origin/sviluppo").strip()))
        insieme.verifica("d" * 40)
        self.assertEqual(len(self.prove), 2)

    def test_main_che_non_si_legge_si_rifanno(self):
        insieme = promozione_giro.ProveInsieme(self.casa, self.esegui)
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.copia = [IN_CORSO]
        self.assertIn("non sono ancora finiti", insieme.ci(self.git("rev-parse", "origin/sviluppo").strip()))
        self.assertEqual(self.prove, [])  # senza sapere main non si prova in anticipo
        insieme.verifica("d" * 40)
        self.assertEqual(len(self.prove), 1)

    def test_nessun_file_scritto_da_altri_fa_saltare_le_prove(self):
        foglio = self.casa / "runs" / promozione_giro.FILE_ANTICIPATA
        foglio.parent.mkdir()
        coppia = f"{promuovi.albero_filtrato('origin/sviluppo')} {self.main_di_adesso()}"
        for testo in (coppia, f"{coppia} verde", "rovinato"):
            with self.subTest(testo):
                self.prove.clear()
                foglio.write_text(testo, encoding="utf-8")
                self.esito_prove = "rosse"
                self.assertIn("rosse", self.giro(VERDE))
                self.assertEqual(len(self.prove), 1)

    def test_la_stessa_coppia_non_si_prova_in_anticipo_due_volte(self):
        self.giro(IN_CORSO)
        self.assertIn("non sono ancora finiti", self.giro(IN_CORSO))
        self.assertEqual(len(self.prove), 1)
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(len(self.prove), 2)  # il verde del giro di prima è perso: si rifà

    def test_foglio_che_non_si_scrive_si_fa_come_prima(self):
        (self.casa / "runs").write_text("non è una cartella", encoding="utf-8")
        self.assertIn("non sono ancora finiti", self.giro(IN_CORSO))
        self.assertEqual(self.prove, [])


class RossoUgualeTest(Deposito):
    """Qui è vera anche `promozione_verifica`: di finto resta solo il rapporto di unittest che esce dalla coda."""

    def setUp(self):
        super().setUp()
        (self.casa / "tests").mkdir()
        for nome in ("uno", "due", "tre"):
            (self.casa / "tests" / f"test_{nome}.py").write_text("# prova di a.txt\n", encoding="utf-8")
        self.salva("a.txt", "3", "sviluppo")
        self.lanci: list[list[str]] = []
        self.rossi: list[set[str]] = []  # i fogli rossi di ogni lancio, in fila; finiti quelli è tutto verde
        self.rapporto = "FAIL: test_x (tests.test_{0}.CasoTest.test_x)\nAssertionError\n"
        self.foglio = self.casa / "runs" / promozione_giro.FILE_ROSSA

    def salva(self, nome, testo, ramo):
        super().salva(nome, testo, ramo)
        manifesto = self.casa / promuovi.MANIFESTO
        if "tests/" not in manifesto.read_text(encoding="utf-8"):
            manifesto.write_text("*.txt\ntools/\ntests/\n", encoding="utf-8")
            self.git("commit", "-q", "-am", "manifesto")
            self.git("push", "-q", "origin", f"HEAD:refs/heads/{ramo}")
            self.git("fetch", "-q", "origin")

    def esegui(self, comando, *a, **k):
        if "tools.load_guard" not in comando:
            return super().esegui(comando, *a, **k)
        fogli = [p.removeprefix("tests.test_") for p in comando if p.startswith("tests.")]
        self.lanci.append(fogli)
        rossi = (self.rossi.pop(0) if self.rossi else set()) & set(fogli)
        testo = "".join(self.rapporto.format(nome) for nome in sorted(rossi))
        return subprocess.CompletedProcess(comando, 1 if rossi else 0, stdout="", stderr=testo)

    TUTTI = ["due", "tre", "uno"]

    def test_rosso_uguale_si_riprova_solo_quello_e_poi_ci_si_ferma(self):
        prima, self.rossi = self.main_di_adesso(), [{"uno"}, {"uno"}]
        self.assertIn("falliscono", self.giro(VERDE))
        self.assertIn("falliscono", self.giro(VERDE))
        self.assertEqual(self.lanci, [self.TUTTI, ["uno"]])
        for _ in range(2):
            fermo = self.giro(VERDE)
            self.assertIn("tests.test_uno", fermo)
            self.assertIn(promozione_giro.RIPROVA, fermo)
        self.assertEqual(len(self.lanci), 2)
        self.fermo(prima)

    def test_rosso_che_passa_si_rifanno_tutte_prima_di_main(self):
        self.rossi = [{"uno"}]
        self.giro(VERDE)
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(self.lanci, [self.TUTTI, ["uno"], self.TUTTI])

    def test_da_solo_passa_ma_con_le_altre_no_ci_si_ferma(self):
        prima, self.rossi = self.main_di_adesso(), [{"uno"}, set(), {"uno"}]
        self.giro(VERDE)
        self.assertIn("falliscono", self.giro(VERDE))
        self.assertIn("due volte", self.giro(VERDE))
        self.assertEqual(len(self.lanci), 3)
        self.fermo(prima)

    def test_un_rosso_diverso_non_ferma_ma_si_ricorda(self):
        self.rossi = [{"uno"}, set(), {"due"}]
        self.giro(VERDE)
        self.giro(VERDE)
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(self.lanci[3:], [["due", "uno"], self.TUTTI])

    def test_albero_o_main_cambiati_si_riparte_da_capo(self):
        for ramo in ("sviluppo", "main"):
            with self.subTest(ramo):
                self.lanci.clear()
                self.foglio.unlink(missing_ok=True)
                self.rossi = [{"uno"}, {"uno"}, {"uno"}]
                self.giro(VERDE)
                self.giro(VERDE)
                self.git("switch", "-q", "-C", "lavoro", f"origin/{ramo}")
                self.salva("b.txt", f"nuovo in {ramo}", ramo)
                self.assertIn("falliscono", self.giro(VERDE))
                self.assertEqual(self.lanci, [self.TUTTI, ["uno"], self.TUTTI])

    def test_a_mano_si_riprova_tutto_anche_da_fermi(self):
        self.rossi = [{"uno"}, {"uno"}]
        self.giro(VERDE)
        self.giro(VERDE)
        self.assertIn("due volte", self.giro(VERDE))
        self.copia = [VERDE]
        a_mano = promozione_giro.RIPROVA.split()
        self.assertEqual(a_mano[1:3], ["-m", "tools.promuovi"])
        qui, ci = mock.patch("os.getcwd", return_value=str(self.casa)), mock.Mock(return_value=None)
        with qui, mock.patch.dict("os.environ", {promozione_pubblica.VARIABILE: "1"}), \
                mock.patch.object(promozione_pubblica, "motivo_ci", ci), mock.patch("builtins.print") as detto, \
                mock.patch("tools.promozione_passi.esegui_con_avanzamento", lambda c, *a, **k: self.esegui(
                    c, *a, **{"cwd": self.casa, **{n: v for n, v in k.items() if v is not None}})):
            self.assertEqual(promuovi.main(a_mano[3:]), 0)
        self.assertIn("promosso in main", detto.mock_calls[-1].args[0])
        ci.assert_called_once()  # il controllo della copia resta
        self.assertEqual(self.lanci[2:], [self.TUTTI])

    def test_ricordo_falso_o_rovinato_nessuna_prova_saltata(self):
        coppia = f"{promuovi.albero_filtrato('origin/sviluppo')} {self.main_di_adesso()}"
        self.foglio.parent.mkdir()
        for testo in (f"{coppia} verde tests.test_uno", f"{coppia} riprova", f"{coppia} riprova tests.test_inventato",
                      f"{coppia} riprova -h", f"{coppia} riprova tests.test_uno\nverde", "x y ferma tests.test_uno", "", "\0"):
            with self.subTest(testo):
                self.lanci.clear()
                self.foglio.write_text(testo, encoding="utf-8")
                self.rossi = [{"due"}]
                self.assertIn("falliscono", self.giro(VERDE))
                self.assertEqual(self.lanci, [self.TUTTI])

    def test_ricordo_scritto_a_mano_non_porta_mai_in_main(self):
        prima = self.main_di_adesso()
        coppia = f"{promuovi.albero_filtrato('origin/sviluppo')} {prima}"
        self.foglio.parent.mkdir()
        self.foglio.write_text(f"{coppia} riprova tests.test_uno", encoding="utf-8")
        self.rossi = [set(), {"due"}]  # il foglio falso passa, ma il giro intero no
        self.assertIn("falliscono", self.giro(VERDE))
        self.assertEqual(self.lanci, [["uno"], self.TUTTI])
        self.foglio.write_text(f"{coppia} ferma tests.test_uno", encoding="utf-8")
        self.assertIn("promozione NON fatta", self.giro(VERDE))
        self.fermo(prima)

    def test_rosso_senza_nomi_non_si_ricorda(self):
        self.rapporto, self.rossi = "tempo finito\n", [{"uno"}, {"uno"}]
        self.giro(VERDE)
        self.giro(VERDE)
        self.assertEqual(self.lanci, [self.TUTTI, self.TUTTI])
        self.assertFalse(self.foglio.exists())

    def test_ricordo_che_non_si_scrive_o_non_si_legge_si_rifa_tutto(self):
        self.foglio.mkdir(parents=True)
        self.rossi = [{"uno"}]
        self.giro(VERDE)
        with mock.patch.object(Path, "is_file", side_effect=OSError):
            self.assertEqual(promozione_giro.RossoRicordato(self.casa)._leggi(("a", "b")), (False, set()))
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(self.lanci, [self.TUTTI, self.TUTTI])

    def test_i_nomi_si_leggono_da_un_rapporto_vero(self):
        casi = {"rotto": "import modulo_che_non_esiste\n",
                "avvio": "import unittest\ndef setUpModule(): 1 / 0\nclass C(unittest.TestCase):\n    def test_x(self): pass\n",
                "rosso": "import unittest\nclass C(unittest.TestCase):\n    def test_x(self): self.fail()\n",
                "verde": "import unittest\nclass C(unittest.TestCase):\n    def test_x(self): pass\n"}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tests").mkdir()
            for nome, testo in casi.items():
                (Path(d) / "tests" / f"test_{nome}.py").write_text(testo, encoding="utf-8")
            fatto = subprocess.run([sys.executable, "-m", "unittest", *(f"tests.test_{nome}" for nome in casi)],
                                   cwd=d, capture_output=True, text=True, check=False)
        self.assertEqual(promozione_giro._fogli_caduti(fatto), {"tests.test_rotto", "tests.test_avvio", "tests.test_rosso"})

    def test_rosso_mentre_la_copia_lavora_si_ricorda(self):
        self.rossi = [{"uno"}]
        self.giro(IN_CORSO)
        self.assertTrue(self.giro(VERDE).startswith("promosso in main"))
        self.assertEqual(self.lanci, [self.TUTTI, ["uno"], self.TUTTI])


if __name__ == "__main__":
    unittest.main()
