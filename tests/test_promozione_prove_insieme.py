"""C112: prima di main le prove di questo computer partono insieme ai controlli della copia pubblica.

Qui `promuovi`, `promozione_pubblica` e git sono veri, su un deposito piccolo; di finto ci sono solo lo script della copia
(che risponde quello che decide la prova), Sonar e le prove lunghe."""
import subprocess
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


class ProveInsiemeTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa, lontano = Path(d.name) / "casa", Path(d.name) / "lontano.git"
        subprocess.run(["git", "init", "-q", "--bare", str(lontano)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.casa)], check=True)
        for chiave, valore in (("user.name", "p"), ("user.email", "p@example.com"), ("commit.gpgsign", "false")):
            self.git("config", chiave, valore)
        self.git("remote", "add", "origin", str(lontano))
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
        attese = iter(range(0, 10**6, 60))
        vero = promozione_pubblica.motivo_ci
        self.mock(promozione_pubblica, "SCRIPT", self.script)
        self.mock(promozione_pubblica, "ATTESA_OCCUPATO", 0)
        self.mock(promozione_pubblica, "motivo_sonar", lambda commit: self.sonar)
        self.mock(promozione_pubblica, "motivo_ci", lambda commit, attesa, esegui: vero(
            commit, attesa=attesa, esegui=esegui, dormi=lambda s: None, orologio=lambda: next(attese)))
        self.mock(promozione_giro.promozione_verifica, "verifica", self.finte_prove)
        self.mock(promuovi, "avvisa", lambda esito, titoli: self.avvisi.append(esito))
        self.mock(promuovi, "_git", lambda args, env=None, input_=None: self.git(*args, env=env, input=input_))
        self.sonar = None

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

    def finte_prove(self, albero, cartella=None, main="origin/main"):
        self.prove.append((albero, main))
        self.durante()
        return self.esito_prove

    def esegui(self, comando, **k):
        if comando[0] != str(self.script):
            return subprocess.run(comando, **k)
        codice, testo = RISPOSTE[self.copia.pop(0) if len(self.copia) > 1 else self.copia[0]]
        return subprocess.CompletedProcess(comando, codice, stdout=testo, stderr="")

    def giro(self, *copia):
        self.copia = list(copia)
        vera = promozione_giro.ProveInsieme
        with mock.patch.object(promozione_giro, "ProveInsieme", lambda cartella: vera(cartella, self.esegui)):
            return promozione_giro._promuovi(self.casa, True)

    def main_di_adesso(self):
        return self.git("ls-remote", "origin", "refs/heads/main").split()[0]

    def fermo(self, prima):
        self.assertEqual(self.main_di_adesso(), prima)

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


if __name__ == "__main__":
    unittest.main()
