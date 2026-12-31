"""O31: un ramo indietro si aggiorna da solo prima del giro, con un'unione normale; con uno scontro si chiama Claude.

`fonte` è un GitHub finto con git vero: il suo «aggiorna il ramo» fa un'unione vera, come quello di GitHub."""
import json
import subprocess
from types import SimpleNamespace
from unittest import mock

from tests.github_dei_giri import INIZIO, SHA
from tests.test_giri_da_soli import ConGit, GitHubPronto, pronta
from tools import controlli_pubblici, giri_da_soli, rami_alla_pari
from tools.controlli_pubblici import ATTESA, Esito
from tools.verde_per_unire import PRIVATO, NonLetto

RAMO = "ai/l1-tema"
ORA = rami_alla_pari.QUIETE


class GitHubCheUnisce(GitHubPronto):
    def __init__(self, prova):
        super().__init__()
        self.prova, self.aggiornati, self.scritte = prova, [], []
        self.lento = self.muto = False
        self.rifiuta = {}  # pezzo di percorso → motivo
        self.in_piu = None  # che cosa si infila nel ramo mentre GitHub unisce

    def __call__(self, comando, input=None, **scelte):
        percorso = next((parola for parola in comando if parola.startswith("repos/")), "")
        if "-X" in comando and not percorso.endswith("/comments"):
            self.scritte.append((comando[comando.index("-X") + 1], percorso))
            motivo = next((testo for pezzo, testo in self.rifiuta.items() if pezzo in percorso), None)
            if motivo is not None:
                return SimpleNamespace(returncode=1, stdout="", stderr=motivo)
            if percorso.endswith("/labels"):
                self.richieste[0]["labels"] += [{"name": nome} for nome in json.loads(input)["labels"]]
            else:
                self.aggiornati.append(json.loads(input))
                if self.muto:
                    raise subprocess.TimeoutExpired("gh", 1)
                if not self.lento:
                    self.unisci()
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")
        return super().__call__(comando, input=input, **scelte)

    def unisci(self):
        git, fonte = self.prova.git, self.prova.fonte
        if self.in_piu:
            self.prova.salva(self.in_piu)
        git(fonte, "merge", "-q", "--no-ff", "-m", "aggiorna", "sviluppo")
        self.spinto()

    def spinto(self):
        punta = self.prova.git(self.prova.fonte, "rev-parse", RAMO)
        self.richieste[0]["head"]["sha"] = punta
        self.arrivi[punta] = self.prova.adesso


class AllaPari(ConGit):
    def setUp(self):
        super().setUp()
        self.addCleanup(mock.patch.stopall)
        self.sonno = mock.patch.object(rami_alla_pari, "_aspetta").start()
        self.github = GitHubCheUnisce(self)
        self.prima = self.salva("mio")
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.sviluppo = self.salva("altri")
        self.git(self.fonte, "checkout", "-q", RAMO)
        self.github.richiesta(sha=self.prima)
        self.adesso = INIZIO + ORA + 60

    def per_ramo(self, ramo, base, attesa):
        controlli_pubblici._PROVATI[ramo] = self.punta()
        return super().per_ramo(ramo, base, attesa)

    def gira(self, solo=None, dopo=0):
        self.adesso += dopo
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, self.per_ramo, self.allarme, casa=self.casa)
        giri_da_soli.un_giro(giro, solo)
        return giro

    def punta(self):
        return self.git(self.fonte, "rev-parse", RAMO)

    def etichette(self):
        return {voce["name"] for voce in self.github.richieste[0]["labels"]}

    def intatto(self, giro, frase, lanciati=1):
        """Il ramo non è stato toccato e GitHub non ha ricevuto scritture, a parte i commenti."""
        self.assertEqual((self.punta(), self.github.scritte), (self.prima, []))
        self.assertIn(frase, " ".join(giro.dette))
        self.assertEqual(len(self.lanciati), lanciati)

    def scontro(self):
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.sviluppo = self.salva("mio", "altro testo")
        self.git(self.fonte, "checkout", "-q", RAMO)


class SiAggiorna(AllaPari):
    def test_unione_normale_stessi_file_di_merge_tree_e_poi_il_giro(self):
        giro = self.gira()
        punta = self.punta()
        self.assertEqual(self.git(self.fonte, "rev-parse", f"{RAMO}^1", f"{RAMO}^2").split(), [self.prima, self.sviluppo])
        self.assertEqual(self.git(self.fonte, "rev-parse", f"{RAMO}^{{tree}}"),
                         self.git(self.fonte, "merge-tree", "--write-tree", self.prima, self.sviluppo))
        self.assertEqual(self.github.aggiornati, [{"expected_head_sha": self.prima}])
        self.assertIn(f"pronta-{punta[:8]}", self.etichette())
        self.assertEqual((len(self.lanciati), giro.voci["1"]["sha"], giro.guai), (1, punta, False))
        testo, = self.github.commenti[1]
        self.assertIn("alla pari", testo)
        self.assertIn("La «pronta» vale ancora", testo)

    def test_una_volta_sola(self):
        for _ in range(3):
            self.gira(dopo=60)
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati)), (1, 1))

    def test_dopo_il_giro_sviluppo_che_va_avanti_non_fa_rifare_niente(self):
        self.gira()
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.salva("ancora")
        self.gira(dopo=2 * ORA)
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati)), (1, 1))

    def test_scritture_permesse_due_sole_mai_main_ne_sviluppo(self):
        rami = self.git(self.fonte, "rev-parse", "sviluppo")
        self.gira()
        self.assertEqual(self.github.scritte, [("PUT", f"repos/{PRIVATO}/pulls/1/update-branch"), ("POST", f"repos/{PRIVATO}/issues/1/labels")])
        self.assertEqual(self.git(self.fonte, "rev-parse", "sviluppo"), rami)
        self.assertEqual(self.git(self.fonte, "merge-base", RAMO, self.prima), self.prima)  # la storia di prima c'è ancora tutta


class NonSiTocca(AllaPari):
    def test_gia_alla_pari(self):
        self.git(self.fonte, "merge", "-q", "sviluppo", "-m", "a mano")
        self.prima = self.punta()
        self.github.salvataggio(self.prima)
        self.github.arrivi[self.prima] = INIZIO
        self.intatto(self.gira(), "giro lanciato")

    def test_scontro_non_toccato_e_c_e_scritto_che_serve_claude(self):
        self.scontro()
        self.intatto(self.gira(), "serve Claude", lanciati=0)
        self.gira(dopo=600)
        testo, = self.github.commenti[1]
        self.assertIn("Serve Claude", testo)
        self.assertEqual((self.punta(), self.lanciati), (self.prima, []))

    def test_scontro_si_dice_anche_se_il_salvataggio_e_fresco(self):
        self.scontro()
        self.adesso = INIZIO + 60
        self.gira()
        self.assertIn("Serve Claude", self.github.commenti[1][0])

    def test_salvataggio_nell_ultima_ora(self):
        self.adesso = INIZIO + ORA - 1
        self.intatto(self.gira(), "un salvataggio nell'ultima ora")

    def test_etichetta_in_lavorazione(self):
        self.github.richieste[0]["labels"].append({"name": "In lavorazione"})
        self.intatto(self.gira(), "«in lavorazione»")

    def test_senza_pronta_o_se_il_giro_non_parte(self):
        self.github.richieste[0]["labels"] = [pronta(SHA)]
        self.intatto(self.gira(), "aspetto la «pronta»", lanciati=0)
        self.github.richieste[0]["labels"] = [pronta(self.prima)]
        self.allarme = lambda: "una scrittura estranea"
        self.intatto(self.gira(), "allarme", lanciati=0)

    def test_mai_un_ramo_che_non_e_di_una_sessione(self):
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, casa=self.casa)
        for ramo in ("sviluppo", "main", "ai-house/x"):
            self.assertEqual(rami_alla_pari._perche_non_si_tocca(giro, 1, {"ramo": ramo, "etichette": set()}), "non è il ramo di una sessione")

    def test_se_non_si_sa_quando_e_arrivato_il_giro_parte_com_e(self):
        self.github.guasti.add("activity?")
        self.intatto(self.gira(), "è indietro ma non lo aggiorno: GitHub ha dato errore")

    def test_il_mac_non_aggiorna_niente(self):
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, casa=self.casa, mac=True)
        self.assertIsNone(rami_alla_pari.prima_del_giro(giro, 1, {"ramo": RAMO, "sha": self.prima, "etichette": set()}))
        self.assertEqual((self.punta(), self.github.scritte), (self.prima, []))

    def test_se_la_punta_e_gia_un_altra(self):
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, casa=self.casa)
        self.assertIsNone(rami_alla_pari.prima_del_giro(giro, 1, {"ramo": RAMO, "sha": SHA, "etichette": set()}))
        self.assertEqual(self.github.scritte, [])

    def test_git_che_non_risponde_non_e_uno_scontro(self):
        with self.assertRaisesRegex(NonLetto, "merge-tree non riuscito"):
            rami_alla_pari._unione(self.casa, SHA, SHA)
        with self.assertRaisesRegex(NonLetto, "è indietro"):
            rami_alla_pari._dentro(self.casa, SHA, SHA)


class QuandoGitHubNonCollabora(AllaPari):
    def test_rifiuta_e_il_giro_parte_com_e(self):
        for motivo in ("HTTP 422: merge conflict", ""):
            with self.subTest(motivo):
                self.github.rifiuta = {"update-branch": motivo}
                self.lanciati.clear()
                (self.registri / "giri.json").unlink(missing_ok=True)
                giro = self.gira()
                self.assertIn(f"GitHub non aggiorna il ramo ({motivo or 'nessun motivo'})", " ".join(giro.dette))
                self.assertEqual((self.punta(), len(self.lanciati)), (self.prima, 1))

    def test_lento_si_finisce_al_giro_dopo(self):
        self.github.lento = True
        self.assertIn("non ha ancora finito", " ".join(self.gira().dette))
        self.assertEqual((self.lanciati, self.sonno.call_count), ([], rami_alla_pari.PROVE))
        self.github.unisci()
        self.gira(solo=2)  # guarda un'altra richiesta: questa non si perde
        self.gira(dopo=600)
        self.assertIn(f"pronta-{self.punta()[:8]}", self.etichette())
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati)), (1, 1))

    def test_senza_risposta_non_si_lancia_e_dopo_si_riprova(self):
        self.github.muto = True
        self.assertIn("gh non ha risposto", " ".join(self.gira().dette))
        self.assertEqual(self.lanciati, [])
        self.github.muto = False
        self.gira(dopo=600)
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati)), (2, 1))

    def test_etichetta_rifiutata_si_riprova_con_un_commento_solo(self):
        self.github.rifiuta = {"/labels": "HTTP 403"}
        for _ in range(2):
            giro = self.gira(dopo=60)
            self.assertIn("non ha preso l'etichetta", " ".join(giro.dette))
            self.assertTrue(giro.guai)
        self.assertEqual(self.lanciati, [])
        self.github.rifiuta = {}
        self.gira(dopo=60)
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati), len(self.github.commenti[1])), (1, 1, 1))

    def test_altro_lavoro_infilato_nel_mezzo_toglie_la_pronta(self):
        self.github.in_piu = "di nascosto"
        self.assertIn("serve di nuovo il controllore", " ".join(self.gira().dette))
        self.gira(dopo=600)
        self.assertEqual((self.lanciati, self.etichette()), ([], {pronta(self.prima)["name"]}))
        testo, = self.github.commenti[1]
        self.assertIn("La «pronta» non vale più", testo)

    def test_un_unione_con_file_diversi_da_merge_tree_non_vale(self):
        self.git(self.fonte, "merge", "-q", "--no-commit", "--no-ff", "sviluppo")
        (self.fonte / "mio").write_text("cambiato dentro l'unione")
        self.git(self.fonte, "add", "mio")
        self.git(self.fonte, "commit", "-q", "-m", "aggiorna")
        giri_da_soli._aggiorna(self.casa, RAMO)
        self.assertFalse(rami_alla_pari._solo_sviluppo_in_piu(self.casa, self.prima, self.punta(), self.sviluppo))


class ProntaTolta(AllaPari):
    """Il controllore toglie la «pronta» mentre il ramo si aggiorna: non deve rinascere da sola."""

    def togli(self):
        self.github.richieste[0]["labels"] = []

    def non_rinasce(self):
        giro = self.gira(dopo=600)
        self.assertIn("la «pronta» è stata tolta: non la rimetto", " ".join(giro.dette))
        self.gira(dopo=600)
        self.assertEqual((self.etichette(), self.lanciati), (set(), []))
        self.assertNotEqual(self.punta(), self.prima)  # il ramo è alla pari, ma aspetta il controllore

    def test_mentre_github_unisce(self):
        vero = self.github.unisci
        self.github.unisci = lambda: (self.togli(), vero())
        self.non_rinasce()

    def test_mentre_si_aspetta_github_lento(self):
        self.github.lento = True
        self.gira()
        self.togli()
        self.github.unisci()
        self.non_rinasce()

    def test_dopo_un_etichetta_rifiutata(self):
        self.github.rifiuta = {"/labels": "HTTP 403"}
        self.gira()
        self.togli()
        self.github.rifiuta = {}
        self.non_rinasce()

    def test_se_le_etichette_non_si_leggono_non_si_mette_e_si_riprova(self):
        vera = self.github.risposta
        for strana in ({}, {"labels": None}, {"labels": [{}]}):
            with self.subTest(strana):
                self.github.risposta = lambda p, strana=strana: (
                    {"head": {"ref": RAMO, "sha": self.punta()}, "base": {"ref": "sviluppo"}} | strana if p.endswith("pulls/1") else vera(p))
                self.assertIn("sulle etichette in un modo che non capisco", " ".join(self.gira(dopo=60).dette))
                self.assertEqual((self.etichette(), self.lanciati), ({pronta(self.prima)["name"]}, []))
        self.github.risposta = vera
        self.gira(dopo=60)
        self.assertEqual((len(self.lanciati), len(self.github.aggiornati)), (1, 1))


class Esiti(AllaPari):
    def test_la_risposta_dell_invio_resta_quella_di_sempre(self):
        self.esito = Esito(ATTESA, "un'altra pubblicazione in corso")
        self.assertIn("un'altra pubblicazione in corso", " ".join(self.gira().dette))
        self.gira(dopo=600)
        self.assertEqual((len(self.github.aggiornati), len(self.lanciati)), (1, 2))
