"""Il foglio dei permessi (.claude/collegamento-minimo.txt): nomina solo file veri, e un sì di Titolare non resta acceso.

K98h: il programma principale e i modelli di `usa_la_casa` si cambiano solo con un suo sì dato per quel lavoro. Il lavoro è
finito quando si consegna: da lì la riga resta scritta come commento (la storia) e non vale più. Perciò in `sviluppo` una
riga accesa per uno di questi file non ci deve essere mai: è di un lavoro finito, e lascerebbe passare chiunque.
"""
import tempfile
import unittest
from pathlib import Path

from tools import promuovi
from tools.hooks import usa_la_casa

RADICE = Path(__file__).resolve().parent.parent
FOGLIO = RADICE / ".claude" / "collegamento-minimo.txt"
PROGRAMMA = "orchestrator.py"
COME_CHIUDERLO = ("nel foglio dei permessi c'è un file di Titolare ancora libero. Se il lavoro è finito, metti «# » davanti alla "
                  "riga: resta scritta e non vale più. Se è ancora in corso, fallo prima di consegnare")


def percorsi_mancanti(testo, radice=RADICE):
    """Ritorna i percorsi nominati fuori dai commenti che non esistono nel progetto.

    Quelli che il manifesto lascia fuori dalla copia pubblica si controllano solo dove c'è docs/architettura/."""
    manifesto = (RADICE / promuovi.MANIFESTO).read_text(encoding="utf-8")
    progetto_intero = (radice / "docs" / "architettura").is_dir()
    mancanti = []
    for riga in testo.splitlines():
        pulita = riga.strip()
        if not pulita or pulita.startswith("#"):
            continue
        if not progetto_intero and not promuovi.filtra([pulita], manifesto):
            continue
        if not (radice / pulita.rstrip("/")).exists():
            mancanti.append(pulita)
    return mancanti


def file_di_titolare(radice=RADICE):
    """Il programma principale e tutti i modelli che `usa_la_casa` riconosce nel progetto."""
    trovati = [file for cartella in ("templates", "tools", "docs") for file in (radice / cartella).rglob("*")]
    nomi = [file.relative_to(radice).as_posix() for file in (*radice.glob("*"), *trovati)]
    return [PROGRAMMA, *(nome for nome in nomi if usa_la_casa._modello(nome))]


def permessi_accesi(righe, file):
    """Le righe del foglio, lette come le leggono i guardiani, che lasciano libero uno di quei file: per nome o con una cartella.
    Le maiuscole non contano: sul disco del Mac è lo stesso file."""
    return [riga for riga in righe if usa_la_casa._modello(riga)
            or any(usa_la_casa._dichiarato(nome.casefold(), riga.casefold()) for nome in file)]


class TestCollegamentoMinimoPulito(unittest.TestCase):
    def test_ogni_file_del_foglio_esiste(self):
        testo = FOGLIO.read_text(encoding="utf-8")
        self.assertEqual(percorsi_mancanti(testo), [], "nel foglio dei permessi c'è un file che non esiste")

    def test_il_controllo_avvisa_se_una_riga_nomina_un_file_finto(self):
        with tempfile.TemporaryDirectory() as cartella:
            finto = Path(cartella) / "foglio.txt"
            finto.write_text("# commento\ntools/non_esiste.py\n", encoding="utf-8")
            trovati = percorsi_mancanti(finto.read_text(encoding="utf-8"))
        self.assertEqual(trovati, ["tools/non_esiste.py"])

    def test_senza_cartella_architettura_le_pagine_tecniche_si_saltano(self):
        with tempfile.TemporaryDirectory() as cartella:
            trovati = percorsi_mancanti("docs/architettura/x.md\ntools/non_esiste.py\n", Path(cartella))
        self.assertEqual(trovati, ["tools/non_esiste.py"])

    def test_con_cartella_architettura_la_pagina_assente_manca(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "docs" / "architettura").mkdir(parents=True)
            trovati = percorsi_mancanti("docs/architettura/x.md\n", Path(cartella))
        self.assertEqual(trovati, ["docs/architettura/x.md"])


class TestPermessiDiTitolare(unittest.TestCase):
    """K98h: i sì di Titolare valgono per un lavoro solo."""

    def con_in_fondo(self, riga):
        """Le righe accese del foglio vero con `riga` in fondo, lette dal guardiano."""
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella) / ".claude" / FOGLIO.name
            foglio.parent.mkdir()
            foglio.write_text(FOGLIO.read_text(encoding="utf-8") + riga + "\n", encoding="utf-8")
            return usa_la_casa._leggi_dichiarati(cartella)

    def test_nessun_permesso_resta_acceso_a_lavoro_finito(self):
        righe = usa_la_casa._leggi_dichiarati(str(RADICE))
        self.assertTrue(righe, "il guardiano non legge il foglio")
        self.assertEqual(permessi_accesi(righe, file_di_titolare()), [], COME_CHIUDERLO)

    def test_una_riga_di_un_lavoro_finito_si_vede(self):
        """Per nome, con le maiuscole, con una cartella intera, con un pezzo di percorso."""
        for riga in (PROGRAMMA, "  orchestrator.py  ", "Orchestrator.py", "/orchestrator.py", usa_la_casa.FOGLIO_ESEMPIO,
                     "templates", "templates/", "progetto_nuovo", "templates/progetto_nuovo/claude_settings.json",
                     "tools/", "un_altro/lavoro.plist.esempio"):
            with self.subTest(riga=riga):
                self.assertEqual(permessi_accesi(self.con_in_fondo(riga), file_di_titolare()), [riga.strip()])

    def test_un_commento_o_un_altro_file_non_contano(self):
        for riga in ("# orchestrator.py", "#orchestrator.py", "tools/workspace.py", "tests/orchestrator.py", "strator.py"):
            with self.subTest(riga=riga):
                self.assertEqual(permessi_accesi(self.con_in_fondo(riga), file_di_titolare()), [])

    def test_il_programma_principale_e_fermo_e_passa_solo_con_un_permesso_suo(self):
        for strumento in ("Edit", "Write"):
            with self.subTest(strumento=strumento):
                fermo = usa_la_casa.decidi(strumento, PROGRAMMA, usa_la_casa._leggi_dichiarati(str(RADICE)))
                self.assertEqual((fermo or ("libero",))[0], "blocca")
                self.assertIsNone(usa_la_casa.decidi(strumento, PROGRAMMA, self.con_in_fondo(PROGRAMMA)))


if __name__ == "__main__":
    unittest.main()
