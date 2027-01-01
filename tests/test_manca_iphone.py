"""O49: un lavoro dell'ufficio dice se manca la prova con l'iPhone finto, e senza non va in main (fuori dal Mac)."""
import contextlib
import io
import json
import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import manca_iphone as m
from tools import promuovi

BUONO = {"context": m.CONTESTO, "state": "success", "description": m.PROVATO}


class Progetto(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        self.esiti: dict[str, list] = {}
        self.guasto = False
        self.scritti: list[list[str]] = []
        self.git("init", "-q", "-b", "main")
        self.partenza = self.salva("README.md", "Partenza")
        self.git("commit", "-q", "--allow-empty", "-m", f"Promozione da sviluppo {self.partenza[:9]}: partenza")
        self.main = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "-b", "sviluppo", self.partenza)

    def git(self, *argomenti):
        firma = ["-c", "user.name=prova", "-c", "user.email=prova@example.invalid"]
        return subprocess.run(["git", "-C", str(self.radice), *firma, *argomenti], check=True,
                              capture_output=True, text=True).stdout.strip()

    def salva(self, nome, titolo):
        foglio = self.radice / nome
        foglio.parent.mkdir(parents=True, exist_ok=True)
        foglio.write_text(titolo, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", titolo)
        return self.git("rev-parse", "HEAD")

    def esegui(self, comando, **opzioni):
        if comando[0] != "gh":
            return subprocess.run(comando, **opzioni)
        if self.guasto:
            return subprocess.CompletedProcess(comando, 1, "", "rete giù")
        if "POST" in comando:
            self.scritti.append(comando)
            return subprocess.CompletedProcess(comando, 0, "{}", "")
        sha = comando[2].split("/commits/")[1].split("/")[0]
        return subprocess.CompletedProcess(comando, 0, json.dumps(self.esiti.get(sha, [])), "")

    def motivo(self, punta, sistema="linux"):
        return m.motivo(punta, self.main, sistema=sistema, cartella=self.radice, esegui=self.esegui)


class Fermo(Progetto):
    def test_pagina_toccata_senza_esito(self):
        for nome in ("templates/office/office.js", "tools/visual_office.py", "tools/static_unico.py"):
            punta = self.salva(nome, f"Cambia {nome}")
            self.assertIn("da provare sul Mac", self.motivo(punta))
            self.assertIn("accendi il Mac", self.motivo(punta))

    def test_esito_di_un_altra_punta_non_vale(self):
        vecchia = self.salva("templates/office/office.js", "Prima")
        self.esiti[vecchia] = [BUONO]
        self.assertIsNone(self.motivo(vecchia))
        nuova = self.salva("altro.txt", "Dopo")
        self.assertIsNotNone(self.motivo(nuova))

    def test_esito_del_browser_non_vale(self):
        punta = self.salva("templates/office/office.css", "Colori")
        for esito in ({**BUONO, "description": "provato nel browser, non sull'iPhone finto"},
                      {**BUONO, "context": "telefono nel browser"}, {**BUONO, "state": "failure"}):
            self.esiti[punta] = [esito]
            self.assertIsNotNone(self.motivo(punta), esito)

    def test_conta_solo_l_esito_piu_nuovo(self):
        punta = self.salva("templates/office/office.css", "Colori")
        self.esiti[punta] = [{**BUONO, "state": "failure"}, BUONO]  # GitHub mette per primo il più nuovo
        self.assertIsNotNone(self.motivo(punta))

    def test_se_github_non_risponde_vale_no(self):
        punta = self.salva("templates/office/office.js", "Cambia")
        self.guasto = True
        self.assertIn("da provare sul Mac", self.motivo(punta))

    def test_un_file_tolto_o_spostato_dall_ufficio_conta(self):
        self.salva("templates/office/fumetto.js", "Aggiunge")
        self.main = self.git("rev-parse", "HEAD")
        self.git("mv", "templates/office/fumetto.js", "fumetto.js")
        self.git("commit", "-q", "-m", "Sposta fuori")
        self.assertIsNotNone(self.motivo(self.git("rev-parse", "HEAD")))


class Passa(Progetto):
    def test_richiesta_che_non_tocca_l_ufficio(self):
        punta = self.salva("tools/altro.py", "Non tocca l'ufficio")
        self.guasto = True  # non deve nemmeno chiedere a GitHub
        self.assertIsNone(self.motivo(punta))
        self.assertEqual(m.stato(punta, self.main, cartella=self.radice, esegui=self.esegui), "iPhone finto: non serve")

    def test_sul_mac_non_ferma_ma_lo_dice(self):
        punta = self.salva("templates/office/office.js", "Cambia")
        self.assertIsNone(self.motivo(punta, sistema="darwin"))
        self.assertEqual(m.stato(punta, self.main, cartella=self.radice, esegui=self.esegui),
                         "iPhone finto: da provare sul Mac")
        self.esiti[punta] = [BUONO]
        self.assertEqual(m.stato(punta, self.main, cartella=self.radice, esegui=self.esegui), "iPhone finto: provato")


class Indietro(Progetto):
    def test_elenco_giusto_anche_dopo_un_riavvio(self):
        self.salva("templates/office/office.js", "Bottone nuovo")
        self.salva("tools/altro.py", "Non tocca l'ufficio")
        punta = self.salva("tools/visual_office.py", "Pagina nuova")
        chiedi = lambda: m.indietro(punta, self.main, cartella=self.radice, esegui=self.esegui)
        prima = chiedi()
        self.assertEqual([t.split(" ", 1)[1] for t in prima], ["Pagina nuova", "Bottone nuovo"])
        self.assertEqual(chiedi(), prima)  # niente ricordi in memoria: si rilegge da git e da GitHub
        self.esiti[punta] = [BUONO]
        self.assertEqual(chiedi(), [])

    def test_senza_promozioni_scritte_non_inventa(self):
        punta = self.salva("templates/office/office.js", "Bottone")
        self.assertEqual(m.indietro(punta, self.partenza, cartella=self.radice, esegui=self.esegui)[0].split(" ", 1)[1],
                         "Bottone")


class Segna(Progetto):
    def test_solo_sul_mac_con_l_iphone_finto(self):
        punta = self.salva("templates/office/office.js", "Cambia")
        for sistema, ambiente in (("linux", {"IOS_SIMULATOR_UDID": "x"}), ("darwin", {})):
            with self.assertRaises(ValueError):
                m.segna(punta, sistema=sistema, ambiente=ambiente, cartella=self.radice, esegui=self.esegui)
        self.assertEqual(self.scritti, [])
        m.segna(punta, sistema="darwin", ambiente={"IOS_SIMULATOR_UDID": "x"}, cartella=self.radice,
                esegui=self.esegui)
        self.assertIn(f"repos/{{owner}}/{{repo}}/statuses/{punta}", self.scritti[0])
        self.assertIn(f"description={m.PROVATO}", self.scritti[0])

    def test_se_github_rifiuta_lo_dice(self):
        punta = self.salva("templates/office/office.js", "Cambia")
        self.guasto = True
        with self.assertRaises(ValueError):
            m.segna(punta, sistema="darwin", ambiente={"IOS_SIMULATOR_UDID": "x"}, cartella=self.radice,
                    esegui=self.esegui)


class Guasti(Progetto):
    def test_gh_che_non_parte_o_risponde_male_vale_da_provare(self):
        punta = self.salva("templates/office/office.js", "Cambia")

        def manca_gh(comando, **opzioni):
            raise FileNotFoundError("gh")

        self.assertFalse(m.provato(punta, self.radice, manca_gh))
        male = lambda comando, **opzioni: subprocess.CompletedProcess(comando, 0, "non è json", "")
        self.assertFalse(m.provato(punta, self.radice, male))

    def test_si_lancia_come_programma(self):
        with mock.patch("sys.argv", ["manca_iphone", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita:
            runpy.run_path(m.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class Comando(Progetto):
    def lancia(self, *argomenti, **opzioni):
        righe: list[str] = []
        codice = m.main(list(argomenti), cartella=self.radice, esegui=self.esegui, scrivi=righe.append, **opzioni)
        return codice, "\n".join(righe)

    def test_stato_elenco_e_segna(self):
        punta = self.salva("templates/office/office.js", "Bottone")
        self.git("update-ref", "refs/remotes/origin/sviluppo", punta)
        self.git("update-ref", "refs/remotes/origin/main", self.main)
        self.assertEqual(self.lancia("stato"), (3, "iPhone finto: da provare sul Mac"))
        self.assertIn("Bottone", self.lancia("elenco")[1])
        codice, testo = self.lancia("segna", punta, sistema="linux", ambiente={})
        self.assertEqual(codice, 2)
        self.assertIn("solo sul Mac", testo)
        self.assertEqual(self.lancia("segna", punta, sistema="darwin", ambiente={"IOS_SIMULATOR_UDID": "x"})[0], 0)
        self.esiti[punta] = [BUONO]
        self.assertEqual(self.lancia("stato"), (0, "iPhone finto: provato"))
        self.assertEqual(self.lancia("elenco"), (0, "Nessun lavoro dell'ufficio aspetta l'iPhone finto."))

    def test_comando_sbagliato(self):
        self.assertEqual(self.lancia("boh")[0], 2)
        self.assertEqual(self.lancia()[0], 2)
        self.assertEqual(self.lancia("stato", "non-esiste")[0], 2)


if __name__ == "__main__":
    unittest.main()


class ConIlGitDiChiChiama(Progetto):
    def test_conta_solo_i_nomi_delle_pagine(self):
        for uscita, attesa in (("abc\n", False), ("", False), ("templates/office/a.js\n", True),
                               ("tools/static_unico.py\n", True), ("templates/officina.js\n", False)):
            self.assertEqual(m.tocca_ufficio("a", "b", git=lambda argomenti: uscita), attesa, uscita)


class PrimaDiMain(Progetto):
    """La promozione chiede davvero al controllo, e se dice no `main` resta com'è."""

    def promuovi(self, motivo):
        punta = self.salva("templates/office/office.js", "Bottone")
        self.salva("tools/produzione_manifesto.txt", "templates/\ntools/\n")
        punta = self.git("rev-parse", "HEAD")
        chieste = []

        def finto(sha, base, git):
            chieste.append((sha, base))
            return motivo

        qui = os.getcwd()
        os.chdir(self.radice)
        try:
            with mock.patch.object(m, "motivo", finto), mock.patch.object(promuovi.ferma_tutto, "motivo", lambda: None), \
                    mock.patch.object(promuovi.ramo_cervello, "problema", lambda *a, **k: None), \
                    mock.patch.object(promuovi, "avvisa", lambda *a: None), \
                    mock.patch("tools.promozione_elenco.modifiche", lambda *a: []):
                esito = promuovi.promuovi(punta, self.main, pubblica=True)
        finally:
            os.chdir(qui)
        self.assertEqual(chieste, [(punta, self.main)])
        return esito

    def test_senza_prova_main_resta_com_e(self):
        esito = self.promuovi("iPhone finto: da provare sul Mac")
        self.assertEqual(esito, "promozione NON fatta, main resta com'è: iPhone finto: da provare sul Mac")
