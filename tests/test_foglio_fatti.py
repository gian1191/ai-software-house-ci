"""O28: su ogni richiesta un commento solo, «fatti: …», senza giudizi, senza controlli rifatti e muto sui lavori riservati."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import ALTRO, COMMIT, INIZIO, SHA, GitHubFinto
from tools import foglio_fatti, giri_da_soli, semaforo_richiesta
from tools.controlli_pubblici import ATTESA, Esito
from tools.verde_per_unire import PRIVATO


class GitHubConFogli(GitHubFinto):
    """In più: la distanza da sviluppo, e i commenti con numero e autore, che si possono correggere."""

    def __init__(self):
        super().__init__()
        self.indietro = 0
        self.fogli: dict[int, dict] = {}
        self.scritture: list[str] = []
        self.rotto: Exception | None = None

    def __call__(self, comando, input=None, **scelte):
        metodo = comando[comando.index("-X") + 1] if "-X" in comando else "GET"
        percorso = comando[4] if metodo != "GET" else ""
        if not percorso or any(guasto in percorso for guasto in self.guasti):
            return super().__call__(comando, input, **scelte)
        if self.rotto:
            raise self.rotto
        self.scritture.append(metodo)
        testo = json.loads(input)["body"]
        if metodo == "PATCH":
            self.fogli[int(percorso.rsplit("/", 1)[1])]["body"] = testo
        else:
            self.commenta(int(percorso.split("/")[4]), testo, "Bot")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    def commenta(self, numero, testo, chi):
        self.fogli[len(self.fogli) + 1] = {"id": len(self.fogli) + 1, "su": numero, "body": testo, "user": {"type": chi}}

    def risposta(self, percorso):
        if trovato := re.match(rf"repos/{PRIVATO}/issues/(\d+)/comments", percorso):
            return [voce for voce in self.fogli.values() if voce["su"] == int(trovato[1])]
        if percorso.startswith(f"repos/{PRIVATO}/compare/sviluppo..."):
            return {"behind_by": self.indietro}
        return super().risposta(percorso)


class Foglio(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registro = Path(temporanea.name) / "giri.json"
        self.github = GitHubConFogli()
        self.github.richiesta(title="Per: provare")

    def gira(self, **voci):
        giro = giri_da_soli.Giro(self.github, self.registro, INIZIO + 60, lambda *_: Esito(ATTESA, "", 0), lambda: None)
        giro.voci.update({numero.removeprefix("n"): voce for numero, voce in voci.items()})
        foglio_fatti.aggiorna(giro, giri_da_soli.aperte(self.github))
        return giro

    def leggi(self, numero=1, **voci):
        self.gira(**voci)
        foglio, = (voce["body"] for voce in self.github.fogli.values() if voce["su"] == numero)
        self.assertNotIn("pronta", foglio.lower())
        return foglio

    def test_i_quattro_fatti(self):
        self.github.file[1] = [{"filename": "tools/x.py"}, {"filename": "tools/workspace.py"}, {"filename": ".github/workflows/ci.yml"}]
        self.github.indietro = 3
        self.github.giro()
        foglio = self.leggi()
        self.assertIn(f"\nfatti: salvataggio {SHA[:8]}\n", foglio)
        self.assertIn("- file protetti toccati: 2: `.github/workflows/ci.yml`, `tools/workspace.py`\n", foglio)
        self.assertIn("- cambia `.github/workflows`: sì\n", foglio)
        self.assertIn("- indietro rispetto a sviluppo: sì, di 3 salvataggi\n", foglio)
        self.assertRegex(foglio, r"- giro pubblico: verde \(https://github\.com/\S+/actions/runs/100\)\n")

    def test_niente_da_segnalare(self):
        foglio = self.leggi()
        for riga in ("toccati: nessuno\n", "workflows`: no\n", "sviluppo: no, ha dentro tutto\n", "pubblico: non ancora partito\n"):
            self.assertIn(riga, foglio)

    def test_un_salvataggio_solo_e_i_file_rinominati(self):
        self.github.indietro = 1
        self.github.file[1] = [{"filename": "docs/x.yml", "previous_filename": ".github/workflows/x.yml"}]
        foglio = self.leggi()
        self.assertIn("di 1 salvataggio\n", foglio)
        self.assertIn("workflows`: sì\n", foglio)
        self.assertIn("1: `.github/workflows/x.yml`\n", foglio)

    def test_tanti_file_protetti(self):
        self.github.file[1] = [{"filename": f"skills/s{numero:03}.md"} for numero in range(130)]
        foglio = self.leggi()
        self.assertIn("toccati: 130: `skills/s000.md`", foglio)
        self.assertIn("`skills/s019.md` e altri 110\n", foglio)

    def test_se_github_non_elenca_tutti_i_file_lo_dice(self):
        self.github.file[1] = [{"filename": f"docs/{numero}.md"} for numero in range(100)]
        self.assertNotIn("attenzione", self.leggi())
        with mock.patch.object(giri_da_soli, "PAGINE", 1):
            self.assertIn("i file sono troppi", self.leggi())

    def test_di_un_lavoro_riservato_non_dice_niente(self):
        self.github.richieste.clear()
        self.github.file[1] = [{"filename": "tools/hooks/segreto.py"}]
        for titolo in ({"title": "Per (riservato): il buco del guardiano"}, {}):  # senza titolo vale come riservata
            with self.subTest(titolo=titolo):
                self.github.richieste.clear()
                self.github.richiesta(ramo="ai/l1-buco", **titolo)
                foglio = self.leggi()
                self.assertIn("- file protetti toccati: 1\n", foglio)
                for parola in ("segreto", "buco", "guardiano", "hooks"):
                    self.assertNotIn(parola, foglio)

    def test_di_un_rosso_solo_l_esito(self):
        self.github.giro(fine="failure")
        foglio = self.leggi()
        self.assertIn("- giro pubblico: rosso (https://", foglio)
        self.assertNotIn("test_due", foglio)

    def test_un_giro_di_altri_non_finito(self):
        self.github.giro(stato="in_progress")
        self.assertIn("pubblico: in corso (https://", self.leggi())

    def test_l_esito_gia_nel_registro_non_si_rilegge(self):
        voce = {"sha": SHA, "commit": COMMIT, "esito": "verde", "link": "https://giro"}
        self.assertIn("pubblico: verde (https://giro)\n", self.leggi(n1=voce))
        self.assertIn("pubblico: in corso\n", self.leggi(n1={"sha": SHA, "commit": COMMIT}))
        self.assertIn("pubblico: non partito\n", self.leggi(n1={"sha": SHA, "esito": "non partito"}))
        self.assertFalse([strada for strada in self.github.chieste if "/actions/" in strada])

    def test_l_esito_di_un_salvataggio_vecchio_non_vale(self):
        self.assertIn("pubblico: non ancora partito\n", self.leggi(n1={"sha": ALTRO, "commit": COMMIT, "esito": "verde"}))

    def test_un_commento_solo_che_si_corregge(self):
        self.leggi()
        self.leggi()
        self.assertEqual(self.github.scritture, ["POST"])  # uguale: non si riscrive
        self.github.indietro = 2
        self.assertIn("di 2 salvataggi", self.leggi())
        self.assertEqual(self.github.scritture, ["POST", "PATCH"])

    def test_il_testo_di_una_persona_non_si_tocca(self):
        suo = foglio_fatti.SEGNO + " copiato a mano"
        self.github.commenta(1, suo, "User")
        self.gira()
        self.assertEqual((self.github.scritture, self.github.fogli[1]["body"]), (["POST"], suo))

    def test_un_guaio_su_una_non_ferma_le_altre(self):
        self.github.richiesta(2, "ai/l2-tema", ALTRO, title="Per: due")
        self.github.guasti = {"/pulls/1/files"}
        giro = self.gira()
        self.assertTrue(giro.guai)
        self.assertEqual([voce["su"] for voce in self.github.fogli.values()], [2])
        self.assertIn("1: foglio dei fatti non scritto", giro.dette[0])

    def test_quando_github_non_prende_il_foglio(self):
        self.github.rotto = subprocess.TimeoutExpired("gh", 1)
        self.assertIn("gh non ha risposto (TimeoutExpired)", self.gira().dette[0])
        self.github.rotto, self.github.guasti = None, {"/comments"}
        self.assertIn("foglio dei fatti non scritto", self.gira().dette[0])
        with mock.patch.object(foglio_fatti, "_gia_scritto", return_value=None):
            self.assertIn("GitHub non ha preso il foglio dei fatti", self.gira().dette[0])

    def test_una_distanza_che_non_si_capisce(self):
        self.github.indietro = None
        self.assertIn("non dice di quanto", self.gira().dette[0])
        self.assertEqual(self.github.fogli, {})

    def test_lo_scrive_il_servizio_anche_senza_il_giudizio(self):
        giro = giri_da_soli.Giro(self.github, self.registro, INIZIO + 60, self.fail, lambda: None)
        with mock.patch.object(semaforo_richiesta, "aggiorna"):  # ha le sue prove
            giri_da_soli.un_giro(giro)
        foglio, = self.github.fogli.values()
        self.assertIn("fatti: ", foglio["body"])
        self.assertIn("1: foglio dei fatti aggiornato.", giro.dette)


if __name__ == "__main__":
    unittest.main()
