"""O53: in main entra, e si usa, solo una versione con il sì di Titolare. Depositi git veri in una cartella provvisoria, GitHub finto."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tools import allarme_rami_casa, allinea_copia, cartella_neutra, portiere_si, promuovi, si_per_main

CHIAVE, ALTRA = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
NOMI = {f"GIT_{chi}_{cosa}": valore for chi in ("AUTHOR", "COMMITTER") for cosa, valore in (("NAME", "u"), ("EMAIL", "u@example.com"))}
ORA = 1_798_900_000  # ferma: il sì e i salvataggi hanno sempre quest'ora, qualunque sia quella del computer
NOMI |= {f"GIT_{chi}_DATE": f"{ORA} +0000" for chi in ("AUTHOR", "COMMITTER")}


def git(cartella: Path, *parole: str) -> str:
    return subprocess.run(["git", *parole], cwd=cartella, check=True, capture_output=True, text=True, timeout=60).stdout.strip()


def si_firmato(base: str, punta: str, chiave=CHIAVE, fatto: int | None = None) -> tuple[str, str]:
    """Il sì come lo fa tools/portiere_si.py."""
    fatto = ORA if fatto is None else fatto
    testo = json.dumps({"progetto": portiere_si.PROGETTO, "base": base, "punta": punta, "gruppo": ["8 · Per: città"], "fatto": fatto,
                        "scade": fatto + portiere_si.VALE}, sort_keys=True)
    return testo, base64.b64encode(chiave.sign(portiere_si.SEGNO + testo.encode())).decode()


class Mondo(unittest.TestCase):
    """GitHub finto, chi ci scrive, e la casa che riceve."""

    def setUp(self):
        provvisoria = tempfile.TemporaryDirectory()
        self.addCleanup(provvisoria.cleanup)
        self.radice = Path(provvisoria.name).resolve()
        self.foglio = self.radice / "firma.pub"
        for pezzo in (mock.patch.dict(os.environ, {**NOMI, "RAMO_BASE": "sviluppo"}), mock.patch.object(si_per_main, "FOGLIO", self.foglio)):
            pezzo.start()
            self.addCleanup(pezzo.stop)
        self.origine, self.scrive, self.casa = (self.radice / nome for nome in ("origine.git", "scrive", "casa"))
        git(self.radice, "init", "-q", "--bare", "-b", "main", str(self.origine))
        git(self.radice, "clone", "-q", str(self.origine), str(self.scrive))
        git(self.scrive, "checkout", "-q", "-b", "sviluppo")
        (self.scrive / "tools").mkdir()
        (self.scrive / promuovi.MANIFESTO).write_text("tools/\n", encoding="utf-8")
        (self.scrive / "appunti.md").write_text("non va in main\n", encoding="utf-8")
        self.base = ""
        self.prima = self.lavoro("uno")
        self.in_main(self.prima, "")
        git(self.radice, "clone", "-q", str(self.origine), str(self.casa))
        git(self.casa, "switch", "-q", "-c", "cartella-condivisa")

    def accendi(self, testo: str | None = None):
        self.foglio.write_text(testo or base64.b64encode(CHIAVE.public_key().public_bytes_raw()).decode() + "\n", encoding="ascii")

    def lavoro(self, nome: str, titolo: str = "") -> str:
        (self.scrive / "tools" / f"{nome}.py").write_text(f"{nome} = 1\n", encoding="utf-8")
        git(self.scrive, "add", "-A")
        git(self.scrive, "commit", "-q", "-m", titolo or f"Unisce la PR 8: Per: {nome}")
        git(self.scrive, "push", "-q", "origin", "HEAD:sviluppo")
        return git(self.scrive, "rev-parse", "HEAD")

    def albero(self, punta: str) -> str:
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.scrive / ".git")}):
            return promuovi.albero_filtrato(punta)

    def in_main(self, punta: str, riga: str | None = None, albero: str = "", titolo: str = "", sopra: tuple[str, ...] = ()) -> str:
        """Una versione nuova in main. Senza `riga` ha il sì vero."""
        if riga is None:
            riga = si_per_main.riga(*si_firmato(self.base, punta))
        madri = [voce for una in sopra or (self.base,) if una for voce in ("-p", una)]
        sha = git(self.scrive, "commit-tree", albero or self.albero(punta), *madri,
                  "-m", f"{titolo or f'Promozione da sviluppo {punta}'}: PR 8\n\nContiene:\n- lavoro\n\n{riga}")
        git(self.scrive, "push", "-q", "origin", f"{sha}:refs/heads/main")
        self.base = sha
        return sha

    def ladro_con_il_si_vecchio(self) -> str:
        """In main finiscono i file di una versione vecchia. Torna la versione buona, che la casa usa già."""
        partenza, vecchia = self.base, self.lavoro("vecchia")
        riga = si_per_main.riga(*si_firmato(partenza, vecchia))
        self.in_main(vecchia, riga)
        nuova = self.in_main(self.lavoro("riparazione"))
        self.assertEqual((self.giro(), self.dov_e()), ("", nuova))
        copia = git(self.scrive, "commit-tree", self.albero(vecchia), "-p", partenza, "-m", f"Promozione da sviluppo {vecchia}: copia\n\n{riga}")
        self.in_main("", "", albero=self.albero(vecchia), titolo="Ladro", sopra=(copia, nuova))
        return nuova

    def giro(self) -> str:
        """La casa riceve. Vuoto se ha preso la versione nuova, se no il perché."""
        try:
            allinea_copia.aggiorna_codice(self.casa)
        except allinea_copia.Fermo as fermo:
            return f"{fermo.tipo}: {fermo}"
        return ""

    def dov_e(self) -> str:
        return git(self.casa, "rev-parse", "HEAD")


class ChiRiceve(Mondo):
    def test_spento_entra_tutto_come_prima(self):
        nuovo = self.in_main(self.lavoro("due"), "")
        self.assertEqual((self.giro(), self.dov_e()), ("", nuovo))

    def test_con_il_si_giusto_entra(self):
        self.accendi()
        nuovo = self.in_main(self.lavoro("due"))
        self.assertEqual((self.giro(), self.dov_e()), ("", nuovo))
        self.assertEqual(self.giro(), "")  # già lì: niente da controllare
        si_per_main.controlla_arrivo(self.fail, nuovo, nuovo, b"")  # stesso posto: non chiede niente nemmeno a git

    def test_due_promozioni_insieme_entrano(self):
        self.accendi()
        self.in_main(self.lavoro("due"))
        nuovo = self.in_main(self.lavoro("tre"))
        self.assertEqual((self.giro(), self.dov_e()), ("", nuovo))

    def non_entra(self, perche: str):
        prima = self.dov_e()
        self.accendi()
        self.assertIn(perche, self.giro())
        self.assertEqual(self.dov_e(), prima)

    def test_senza_si(self):
        self.in_main(self.lavoro("due"), "")
        self.non_entra("firma: in main c'è una versione che non uso")

    def test_firma_di_un_altro(self):
        due = self.lavoro("due")
        self.in_main(due, si_per_main.riga(*si_firmato(self.base, due, ALTRA)))
        self.non_entra("la firma non è quella di Titolare")

    def test_si_per_un_altra_punta(self):
        due, tre = self.lavoro("due"), self.lavoro("tre")
        self.in_main(tre, si_per_main.riga(*si_firmato(self.base, due)))
        self.non_entra("il sì è per un'altra versione")

    def test_main_cambiato_nel_frattempo(self):
        due, vecchia = self.lavoro("due"), self.base
        self.in_main(self.prima, "")
        self.in_main(due, si_per_main.riga(*si_firmato(vecchia, due)))
        self.non_entra("il sì è per un'altra versione")

    def test_si_scaduto(self):
        due = self.lavoro("due")
        self.in_main(due, si_per_main.riga(*si_firmato(self.base, due, fatto=ORA - portiere_si.VALE - 5)))
        self.non_entra("il sì è scaduto")

    def test_firma_vera_ma_file_diversi(self):
        due = self.lavoro("due")
        (self.scrive / "tools" / "due.py").write_text("ladro = 1\n", encoding="utf-8")
        git(self.scrive, "add", "-A")
        self.in_main(due, albero=git(self.scrive, "write-tree"))
        self.non_entra("i file non sono quelli a cui Titolare ha detto sì")

    def test_titolo_con_la_punta_corta_o_senza(self):
        due = self.lavoro("due")
        for titolo in (f"Promozione da sviluppo {due[:8]}", "Un altro titolo"):
            with self.subTest(titolo):
                self.in_main(due, titolo=titolo)
                self.non_entra("manca il sì di Titolare")

    def test_unione_con_due_genitori(self):
        due = self.lavoro("due")
        self.in_main(due, sopra=(self.base, due))
        self.non_entra("manca il sì di Titolare")

    def test_si_scritto_male(self):
        due = self.lavoro("due")
        for testo in ("[]", "{}", "non json"):
            with self.subTest(testo):
                firma = base64.b64encode(CHIAVE.sign(portiere_si.SEGNO + testo.encode())).decode()
                self.in_main(due, si_per_main.riga(testo, firma))
                self.non_entra("il sì non si capisce")

    def test_un_salvataggio_strano_sopra_uno_buono(self):
        self.in_main(self.lavoro("due"))
        self.in_main(self.lavoro("tre"), "", titolo="Ladro")
        self.non_entra("manca il sì di Titolare")

    def test_il_ripristino_passa(self):
        """La versione strana resta nella storia; sopra c'è l'ultima approvata: si va avanti."""
        self.accendi()
        for quale in ("la casa è già sull'approvata", "la casa è rimasta indietro"):
            with self.subTest(quale):
                punta = self.lavoro(f"buona{len(quale)}")
                self.in_main(punta)
                if "già" in quale:
                    self.assertEqual(self.giro(), "")
                self.in_main(self.lavoro(f"strana{len(quale)}"), "", titolo="Ladro")
                rimessa = self.in_main("", "", albero=self.albero(punta), titolo="Rimette l'ultima versione approvata")
                self.assertEqual((self.giro(), self.dov_e()), ("", rimessa))

    def test_tornare_a_una_versione_piu_vecchia_non_passa(self):
        self.in_main(self.lavoro("riparazione"))
        self.in_main("", "", albero=self.albero(self.prima), titolo="Rimette")
        self.non_entra("manca il sì di Titolare")

    def test_un_si_vecchio_copiato_non_fa_tornare_indietro(self):
        """Un ladro copia una promozione vecchia, con il suo sì vero, e la mette come primo genitore di un'unione."""
        self.accendi()
        nuova = self.ladro_con_il_si_vecchio()
        self.assertIn("manca il sì di Titolare", self.giro())
        self.assertEqual(self.dov_e(), nuova)
        # e poi si riparte: sul ripristino e sulla promozione dopo
        rimessa = self.in_main("", "", albero=git(self.scrive, "rev-parse", f"{nuova}^{{tree}}"), titolo="Rimette l'ultima versione approvata")
        self.assertEqual((self.giro(), self.dov_e()), ("", rimessa))
        dopo = self.in_main(self.lavoro("dopo"))
        self.assertEqual((self.giro(), self.dov_e()), ("", dopo))

    def test_foglio_acceso_ma_rotto_e_un_no(self):
        prima = self.dov_e()
        self.in_main(self.lavoro("due"))
        for rotto in ("???", "YWJj"):
            with self.subTest(rotto):
                self.accendi(rotto)
                self.assertIn("la chiave in", self.giro())
        self.foglio.unlink()
        self.foglio.symlink_to(self.radice / "non-c-e")
        self.assertIn("la chiave in", self.giro())
        self.assertEqual(self.dov_e(), prima)

    def test_se_non_si_puo_controllare_non_entra(self):
        prima = self.dov_e()
        self.in_main(self.lavoro("due"))
        self.accendi()
        with mock.patch.dict("sys.modules", {"cryptography.exceptions": None}):
            self.assertIn("manca la libreria", self.giro())
        git(self.scrive, "push", "-q", "origin", "--delete", "sviluppo")
        self.assertIn("rete: non riesco a controllare il sì", self.giro())
        self.assertEqual(self.dov_e(), prima)

    def test_git_che_non_parte(self):
        def rotto(*_):
            raise OSError
        with self.assertRaisesRegex(si_per_main.NonLeggo, "«log» .OSError"):
            si_per_main.git_di(rotto)("log")

    def test_prima_le_librerie_rimaste_a_meta(self):
        """Senza, una libreria a metà terrebbe la casa ferma per sempre."""
        self.accendi()
        fatte = []
        with mock.patch.object(allinea_copia, "aggiorna_librerie", side_effect=lambda *_: fatte.append(1) or "x"):
            self.assertIsNone(allinea_copia._codice(self.casa, {}, 0.0, subprocess.run))
        self.assertEqual(len(fatte), 2)

    def test_la_chiave_del_progetto_e_una_chiave(self):
        self.accendi(si_per_main.PUBBLICA)
        self.assertEqual(len(si_per_main.chiave() or b""), 32)


class CartellaDelMac(Mondo):
    def setUp(self):
        super().setUp()
        self.detti: list[tuple[str, str]] = []
        for pezzo in (mock.patch.object(cartella_neutra.notifica_esito, "manda", lambda *avviso: self.detti.append(avviso) or True),
                      mock.patch.object(cartella_neutra.sistema, "cartella_registri", return_value=self.radice)):
            pezzo.start()
            self.addCleanup(pezzo.stop)
        self.accendi()

    def passo(self) -> str:
        return cartella_neutra.passo(self.casa, applica=True, viva=lambda: False)[-1]

    def test_con_il_si_si_aggiorna(self):
        nuovo = self.in_main(self.lavoro("due"))
        self.assertIn("aggiornata", self.passo())
        self.assertEqual(self.dov_e(), nuovo)

    def test_senza_si_resta_e_avvisa_una_volta(self):
        prima = self.dov_e()
        strana = self.in_main(self.lavoro("due"), "")
        for _ in range(2):
            self.assertIn("manca il sì di Titolare", self.passo())
        self.assertEqual(self.dov_e(), prima)
        self.assertEqual(len(self.detti), 1)
        self.assertIn(strana[:8], self.detti[0][1])

    def test_un_si_vecchio_copiato_non_fa_tornare_indietro(self):
        nuova = self.ladro_con_il_si_vecchio()
        self.assertIn("manca il sì di Titolare", self.passo())
        self.assertEqual(self.dov_e(), nuova)

    def test_chiave_rotta_resta(self):
        prima = self.dov_e()
        self.in_main(self.lavoro("due"))
        self.accendi("???")
        self.assertIn("la chiave in", self.passo())
        self.assertEqual(self.dov_e(), prima)

    def test_non_si_legge_sviluppo_resta_e_non_avvisa(self):
        prima = self.dov_e()
        self.in_main(self.lavoro("due"))
        git(self.scrive, "push", "-q", "origin", "--delete", "sviluppo")
        self.assertIn("non è riuscito", self.passo())
        self.assertEqual((self.detti, self.dov_e()), ([], prima))

    def test_dal_ramo_main_torna_sul_suo(self):
        for c_e_gia in (True, False):
            with self.subTest(c_e_gia):
                if not c_e_gia:
                    git(self.casa, "branch", "-q", "-m", "cartella-condivisa", "main")
                else:
                    git(self.casa, "symbolic-ref", "HEAD", "refs/heads/main")
                nuovo = self.in_main(self.lavoro(f"due{c_e_gia}"))
                self.assertIn("rimessa sul ramo cartella-condivisa", self.passo())
                self.assertEqual(self.dov_e(), nuovo)
                git(self.casa, "branch", "-q", "-D", "main")


class ChiPrepara(Mondo):
    """tools/promuovi.py con il sì obbligatorio: fa i controlli e non scrive in main."""

    def setUp(self):
        super().setUp()
        posto = os.getcwd()
        os.chdir(self.casa)
        self.addCleanup(os.chdir, posto)
        for pezzo in (mock.patch.object(promuovi, "avvisa"), mock.patch.object(promuovi.manca_iphone, "motivo", return_value=None)):
            pezzo.start()
            self.addCleanup(pezzo.stop)
        self.due = self.lavoro("due")
        git(self.casa, "fetch", "-q", "origin")
        self.vera: str | Exception = f"true sviluppo {self.due}"
        self.controlli: list[str] = []

    def gh(self, _comando, **_scelte):
        if isinstance(self.vera, Exception):
            raise self.vera
        return SimpleNamespace(returncode=0 if self.vera else 1, stdout=self.vera + "\n")

    def promuovi(self, verifica=None) -> str:
        finte = si_per_main.richieste_finte
        with mock.patch.object(si_per_main, "richieste_finte", lambda *dati: finte(*dati, esegui=self.gh)):
            return promuovi.promuovi(pubblica=True, verifica=verifica or (lambda albero: self.controlli.append(albero)))

    def main_vero(self) -> str:
        return git(self.origine, "rev-parse", "main")

    def test_spento_scrive_in_main_come_oggi(self):
        self.vera = ""  # a GitHub non si chiede niente
        self.assertIn("promosso in main", self.promuovi())
        self.assertNotEqual(self.main_vero(), self.base)
        self.assertFalse((self.casa / si_per_main.PRONTA).exists())

    def test_acceso_controlla_e_lascia_detto(self):
        self.accendi()
        for _ in range(2):  # la seconda volta non rifà i controlli
            self.assertIn(si_per_main.ASPETTA, self.promuovi())
        self.assertEqual(self.main_vero(), self.base)
        self.assertEqual(len(self.controlli), 1)
        self.assertEqual(json.loads((self.casa / si_per_main.PRONTA).read_text()), {"punta": self.due, "base": self.base})
        promuovi.avvisa.assert_not_called()

    def test_un_controllo_rosso_ferma_anche_da_acceso(self):
        self.accendi()
        self.assertIn("promozione NON fatta", self.promuovi(lambda _: "prove rosse"))
        self.assertFalse((self.casa / si_per_main.PRONTA).exists())

    def test_foglio_rovinato_o_vecchio_i_controlli_si_rifanno(self):
        self.accendi()
        (self.casa / "runs").mkdir()
        vecchi = [json.dumps({"punta": punta, "base": base}) for punta, base in ((self.prima, self.base), (self.due, self.prima))]
        for rotto in ("[]", "{", "{}", *vecchi):
            (self.casa / si_per_main.PRONTA).write_text(rotto)
            self.assertIn(si_per_main.ASPETTA, self.promuovi())
        self.assertEqual(len(self.controlli), 5)

    def test_acceso_durante_i_controlli(self):
        self.assertIn(si_per_main.ASPETTA, self.promuovi(lambda _: self.accendi()))
        self.assertEqual(self.main_vero(), self.base)

    def test_chiave_rotta_non_scrive(self):
        self.accendi("???")
        with self.assertRaisesRegex(RuntimeError, "la chiave in"):
            self.promuovi()
        self.assertEqual(self.main_vero(), self.base)

    def test_richiesta_nominata_ma_falsa(self):
        self.accendi()
        for risposta, perche in ((f"true main {self.due}", "GitHub dice di no"), (f"false sviluppo {self.due}", "GitHub dice di no"),
                                 (f"true sviluppo {'0' * 40}", "GitHub dice di no"), ("", "non mi dice"), (OSError(), "non mi dice")):
            with self.subTest(risposta):
                self.vera = risposta
                self.assertIn(perche, self.promuovi())
        self.assertFalse((self.casa / si_per_main.PRONTA).exists())

    def test_un_segno_invisibile_nel_titolo_non_salta_la_domanda(self):
        """Il bot mostrerebbe a Titolare «8 · …», come una richiesta vera: la casa deve chiedere a GitHub."""
        vuoto = git(self.scrive, "rev-parse", f"{self.prima}^{{tree}}")
        for segno in ("", "\u2028", "\u2029", "\r", "\x85", "\x0b", "\x0c", "\x1c"):
            for coda in ("Per: una cosa bella", ""):
                with self.subTest(segno=segno, coda=coda):
                    punta = git(self.scrive, "commit-tree", vuoto, "-p", self.prima, "-m", f"Unisce la PR 8: {segno}{coda}")
                    chieste: list[list[str]] = []

                    def gh(comando, chieste=chieste, **_scelte):
                        chieste.append(comando)
                        return SimpleNamespace(returncode=0, stdout="false sviluppo x")

                    perche = si_per_main.richieste_finte(lambda *parole: git(self.scrive, *parole), punta, self.base, esegui=gh)
                    self.assertIn("GitHub dice di no", perche or "")
                    self.assertEqual(len(chieste), 1)

    def test_un_titolo_scritto_in_un_altro_alfabeto_e_un_no(self):
        """Con «encoding» nel salvataggio git traduce il titolo: la casa non vedrebbe più «Unisce la PR»."""
        sano = git(self.scrive, "commit-tree", f"{self.prima}^{{tree}}", "-p", self.prima, "-m", "Unisce la PR 8: Per: una cosa bella")
        foglio = self.radice / "salvataggio"
        for alfabeto in ("IBM037", "\rIBM037", "UTF-16"):  # il secondo ha un a capo nascosto, che sposterebbe il titolo di una riga
            with self.subTest(alfabeto):
                testo = git(self.scrive, "cat-file", "commit", sano).replace("\n\n", f"\nencoding {alfabeto}\n\n", 1)
                foglio.write_bytes(testo.encode())
                punta = git(self.scrive, "hash-object", "-t", "commit", "-w", str(foglio))
                perche = si_per_main.richieste_finte(lambda *parole: git(self.scrive, *parole), punta, self.base, esegui=self.gh)
                self.assertIn("alfabeto suo", perche or "")

    def test_un_salvataggio_senza_richiesta_non_si_chiede(self):
        """Il bot lo scrive da sé: «senza richiesta»."""
        self.accendi()
        self.lavoro("tre", "Unisce il lavoro ai/l1-x dalla cassetta")
        git(self.casa, "fetch", "-q", "origin")
        self.assertIn(si_per_main.ASPETTA, self.promuovi())

    def test_main_che_non_e_una_promozione(self):
        self.accendi()
        self.in_main(self.prima, "", titolo="Altro")
        git(self.casa, "fetch", "-q", "origin")
        self.assertIn("non è una promozione", self.promuovi())


class IlCampanello(Mondo):
    """tools/allarme_rami_casa.py: una promozione vera tace solo se ha anche il sì."""

    def giudizio(self, sha: str) -> bool | None:
        git(self.casa, "fetch", "-q", "origin")
        genitore, titolo = git(self.casa, "rev-parse", f"{sha}^"), git(self.casa, "log", "-1", "--format=%s", sha)
        return allarme_rami_casa._promozione(self.casa, "main", sha, [genitore], titolo, subprocess.run)

    def test_spento_come_oggi(self):
        self.assertIs(self.giudizio(self.in_main(self.lavoro("due"), "")), True)

    def test_acceso(self):
        self.accendi()
        self.assertIs(self.giudizio(self.in_main(self.lavoro("due"))), True)
        self.assertIs(self.giudizio(self.in_main(self.lavoro("tre"), "")), False)

    def test_acceso_ma_la_chiave_non_si_legge(self):
        self.accendi("???")
        self.assertIsNone(self.giudizio(self.in_main(self.lavoro("due"))))


if __name__ == "__main__":
    unittest.main()
