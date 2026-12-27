"""Il foglio dei permessi (.claude/collegamento-minimo.txt): nomina solo file veri, e un sì di Titolare non resta acceso.

K98h, K99b: i file protetti (l'elenco grande `DEFAULT_PROTECTED`) e i modelli di `usa_la_casa` si cambiano solo con un suo sì
dato per quel lavoro. Il lavoro è finito quando si consegna: da lì la riga resta scritta come commento (la storia) e non vale
più. Perciò in `sviluppo` una riga accesa per uno di questi file non ci deve essere mai: è di un lavoro finito, e lascerebbe
passare chiunque.
"""
import functools
import tempfile
import unittest
from pathlib import Path

from tools import promuovi, workspace
from tools.hooks import usa_la_casa

RADICE = Path(__file__).resolve().parent.parent
FOGLIO = RADICE / ".claude" / "collegamento-minimo.txt"
PROGRAMMA = "orchestrator.py"
COME_CHIUDERLO = ("nel foglio dei permessi c'è un file di Titolare ancora libero. Se il lavoro è finito, metti «# » davanti alla "
                  "riga: resta scritta e non vale più. Se è ancora in corso, fallo prima di consegnare. Un percorso che comincia "
                  "con «/» non ci va mai: scrivilo dalla cima del progetto")
# Dove stanno i file protetti, oltre alla cima del progetto. Non tutto `.claude` né `runs`: sul Mac hanno dentro altre copie.
CARTELLE = (".claude/agents", ".github", "docs", "skills", "templates", "tests", "tools")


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


@functools.cache
def protetto(percorso):
    """Vero se il percorso è nell'elenco grande o è un modello. Un percorso che comincia con `/` conta sempre: non dice quale
    file del progetto è, e sul computer dove quella cartella c'è davvero lo lascerebbe libero."""
    return bool(workspace.check_path(percorso, workspace.DEFAULT_PROTECTED) or usa_la_casa._modello(percorso))


def file_di_titolare(radice=RADICE):
    """I file protetti che ci sono nel progetto."""
    trovati = [file for cartella in CARTELLE for file in (radice / cartella).rglob("*")]
    nomi = [file.relative_to(radice).as_posix() for file in (*radice.glob("*"), *(radice / ".claude").glob("*"), *trovati)]
    return [nome for nome in nomi if protetto(nome)]


def permessi_accesi(righe, file):
    """Le righe del foglio, lette come le leggono i guardiani, che lasciano libero uno di quei file: per nome o con una cartella.
    Le maiuscole non contano: sul disco del Mac è lo stesso file."""
    return [riga for riga in righe if protetto(riga)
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
    """K98h, K99b: i sì di Titolare valgono per un lavoro solo."""

    @classmethod
    def setUpClass(cls):
        cls.file = file_di_titolare()
        # Se una riga è rimasta accesa lo dice una prova sola: le altre guardano solo la riga che aggiungono loro.
        cls.gia_accese = permessi_accesi(usa_la_casa._leggi_dichiarati(str(RADICE)), cls.file)

    def con_in_fondo(self, riga):
        """Le righe accese del foglio vero con `riga` in fondo, lette dal guardiano."""
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella) / ".claude" / FOGLIO.name
            foglio.parent.mkdir()
            foglio.write_text(FOGLIO.read_text(encoding="utf-8") + riga + "\n", encoding="utf-8")
            return usa_la_casa._leggi_dichiarati(cartella)

    def test_nessun_permesso_resta_acceso_a_lavoro_finito(self):
        self.assertTrue(usa_la_casa._leggi_dichiarati(str(RADICE)), "il guardiano non legge il foglio")
        self.assertEqual(self.gia_accese, [], COME_CHIUDERLO)

    def test_l_elenco_ha_i_file_protetti_di_ogni_cartella(self):
        """Solo file che ci sono anche nella copia pubblica."""
        for nome in (PROGRAMMA, "tools/workspace.py", "tools/session_sync.sh", "tools/hooks/usa_la_casa.py",
                     usa_la_casa.FOGLIO_ESEMPIO, "templates/progetto_nuovo/claude_settings.json"):
            with self.subTest(nome=nome):
                self.assertIn(nome, self.file)
        self.assertNotIn("tools/visual_office.py", self.file)

    def test_una_riga_di_un_lavoro_finito_si_vede(self):
        """Per nome, con le maiuscole, con una cartella intera, con un pezzo di percorso, con il percorso intero."""
        for riga in (PROGRAMMA, "  orchestrator.py  ", "Orchestrator.py", "/orchestrator.py", usa_la_casa.FOGLIO_ESEMPIO,
                     "templates", "templates/", "progetto_nuovo", "templates/progetto_nuovo/claude_settings.json",
                     "tools/", "un_altro/lavoro.plist.esempio", "tools/workspace.py", "Tools/Recinto.py", "recinto.py", "Recinto.py",
                     "tools/hooks", "hooks/", "tools/revisore_nuovo.py", "tools/session_sync.sh", ".claude/settings.json",
                     ".claude", ".github/", "skills", "json.py", "/Users/u/casa/orchestrator.py", "/un/altro/esempio.py", "/"):
            with self.subTest(riga=riga):
                self.assertEqual(permessi_accesi(self.con_in_fondo(riga), self.file), [*self.gia_accese, riga.strip()])

    def test_un_commento_o_un_altro_file_non_contano(self):
        for riga in ("# orchestrator.py", "#orchestrator.py", "# tools/workspace.py · permesso chiuso", "tools/visual_office.py",
                     "tests/orchestrator.py", "strator.py", "space.py", "docs/guida/hook-di-controllo.md"):
            with self.subTest(riga=riga):
                self.assertEqual(permessi_accesi(self.con_in_fondo(riga), self.file), self.gia_accese)

    def test_un_file_protetto_e_fermo_e_passa_solo_con_un_permesso_suo(self):
        """Tutti quelli che il guardiano ferma: guardiani, prove, documenti e impostazioni si scrivono a mano per regola."""
        fermati = [nome for nome in self.file if usa_la_casa.decidi("Edit", nome, [])]
        for nome in (PROGRAMMA, "tools/workspace.py", "tools/session_sync.sh", "tools/recinto.py", usa_la_casa.FOGLIO_ESEMPIO):
            self.assertIn(nome, fermati)
        oggi = usa_la_casa._leggi_dichiarati(str(RADICE))
        for nome in fermati:
            con_il_suo = self.con_in_fondo(nome)
            for strumento in ("Edit", "Write", "NotebookEdit"):
                with self.subTest(nome=nome, strumento=strumento):
                    fermo = usa_la_casa.decidi(strumento, nome, oggi)
                    self.assertEqual((fermo or ("libero",))[0], "blocca")
                    self.assertIsNone(usa_la_casa.decidi(strumento, nome, con_il_suo))


if __name__ == "__main__":
    unittest.main()
