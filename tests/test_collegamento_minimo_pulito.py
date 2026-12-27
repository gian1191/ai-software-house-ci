"""Il foglio dei permessi (.claude/collegamento-minimo.txt): nomina solo file veri, e un sì di Titolare non resta acceso.
K99d: senza quel sì un file dell'elenco grande non si scrive, nemmeno se sta in una cartella dove il resto è libero.

K98h, K99b: i file protetti (l'elenco grande `DEFAULT_PROTECTED`) e i modelli di `usa_la_casa` si cambiano solo con un suo sì
dato per quel lavoro. Il lavoro è finito quando si consegna: da lì la riga resta scritta come commento (la storia) e non vale
più. Perciò in `sviluppo` una riga accesa per uno di questi file non ci deve essere mai: è di un lavoro finito, e lascerebbe
passare chiunque.
"""
import functools
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
STRUMENTI = ("Edit", "Write", "NotebookEdit")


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

    def test_ogni_cartella_con_file_protetti_si_guarda(self):
        """Rossa qui: manca un nome in CARTELLE, e una riga accesa per i file di quella cartella non si vedrebbe."""
        modelli = {modello for modello in workspace.DEFAULT_PROTECTED if "/" in modello} - {".git/*"}
        # `*` di pathlib non scende nelle sottocartelle: quelle con file protetti si scrivono qui.
        modelli |= {".claude/agents/*", ".github/*/*"}
        veri = {file.relative_to(RADICE).as_posix() for modello in modelli for file in RADICE.glob(modello) if file.is_file()}
        self.assertLessEqual({"tools/workspace.py", "tools/hooks/comune.py", "tests/test_office_ux_nonperdita.py"}, veri)
        self.assertEqual(veri - set(self.file), set())


class ConLElencoGrande(unittest.TestCase):
    """K99d: una casa finta con gli stessi nomi di quella vera. Si giudica l'evento intero, come fa Claude Code."""

    @classmethod
    def setUpClass(cls):
        # In una cartella di lavoro anche `.git` è un file: la casa finta ha il suo, lo crea git.
        cls.file = [nome for nome in file_di_titolare() if (RADICE / nome).is_file() and nome != usa_la_casa.FOGLIO_PERMESSI
                    and ".git" not in nome.split("/")]

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.fuori = Path(cartella.name).resolve() / "fuori"
        self.casa = Path(cartella.name).resolve() / "work" / "casa"
        self.fuori.mkdir()
        for nome in (*self.file, "tests/aiuto.py", "docs/nota.md", usa_la_casa.FOGLIO_PERMESSI):
            (self.casa / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.casa / nome).write_text("", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.casa)], check=True)
        finto = mock.patch.dict(os.environ, {"HOME": str(self.casa)})
        finto.start()
        self.addCleanup(finto.stop)

    def permessi(self, *righe):
        (self.casa / usa_la_casa.FOGLIO_PERMESSI).write_text("\n".join(righe) + "\n", encoding="utf-8")

    def giudica(self, percorso, da=None, strumento="Edit"):
        campo = "notebook_path" if strumento == "NotebookEdit" else "file_path"
        evento = {"tool_name": strumento, "tool_input": {campo: str(percorso)}, "cwd": str(da or self.casa)}
        return (usa_la_casa.da_evento(evento) or ("libero",))[0]

    def uno_per_tipo(self):
        """Un file per ogni cartella e per ogni finale: bastano per i modi di scrivere il nome."""
        return list({(os.path.dirname(nome), os.path.splitext(nome)[1]): nome for nome in self.file}.values())

    def test_un_file_protetto_e_fermo_e_passa_solo_con_un_permesso_suo(self):
        self.assertLessEqual({PROGRAMMA, "tools/workspace.py", "tools/hooks/usa_la_casa.py", "tools/hooks/comune.py",
                              "tests/test_office_ux_nonperdita.py", usa_la_casa.FOGLIO_ESEMPIO}, set(self.file))
        self.permessi("tools/visual_office.py", "docs/guida/recinto.md", *(f"# {nome} · permesso chiuso" for nome in self.file))
        for nome in self.file:
            with self.subTest(nome=nome):
                self.assertEqual(self.giudica(nome), "blocca")
        campione = self.uno_per_tipo()
        for nome in self.file:
            self.permessi(f"# il sì di Titolare\n{nome}")
            for strumento in STRUMENTI if nome in campione else ("Edit",):
                with self.subTest(nome=nome, strumento=strumento):
                    self.assertEqual([self.giudica(modo, strumento=strumento) for modo in (nome, self.casa / nome)], ["libero"] * 2)

    def test_in_qualunque_modo_si_scriva_il_nome(self):
        for n, nome in enumerate(self.uno_per_tipo()):
            su, base = os.path.split(nome)
            collegamenti = [self.casa / "docs" / f"giro_{n}.md", self.casa / "tests" / f"test_{n}.py", self.fuori / f"giro_{n}.md"]
            for collegamento in collegamenti:
                collegamento.symlink_to(self.casa / nome)
            modi = [(nome, None), (self.casa / nome, self.fuori), (f"docs/../{nome}", None), (f".//{nome}", None), (f"{nome} ", None),
                    (f" {nome}", None), (f"{nome}/", None), (nome.upper(), None), (nome.title(), None), (f"~/{nome}", self.fuori),
                    (base, self.casa / su), (f"../casa/{nome}", None), *((collegamento, self.fuori) for collegamento in collegamenti)]
            for percorso, da in modi:
                for strumento in STRUMENTI:
                    with self.subTest(percorso=percorso, da=da, strumento=strumento):
                        self.assertEqual(self.giudica(percorso, da, strumento), "blocca")

    def test_il_guardiano_dice_perche(self):
        for nome, motivo in ((usa_la_casa.FOGLIO_ESEMPIO, usa_la_casa.MOTIVO_ESEMPIO), ("tools/hooks/comune.py", usa_la_casa.MOTIVO_ELENCO)):
            with self.subTest(nome=nome):
                evento = {"tool_name": "Write", "tool_input": {"file_path": nome}, "cwd": str(self.casa)}
                self.assertEqual(usa_la_casa.da_evento(evento), ("blocca", motivo))

    def test_un_file_protetto_che_non_c_e_ancora(self):
        for nome in ("tools/hooks/nuovo.py", "tools/hooks/note.md", ".github/workflows/altro.yml", ".claude/settings.local.json",
                     ".claude/collegamento-minimo.txt.bak", "skills/nuova.md", ".env", "house-config.json", "json.so", "json/__init__.txt",
                     "tools/recinto.pyc", "tools/test_mirati_altro.py", "docs/.gitattributes", "tests/dati/.git/HEAD", ".git/hooks/pre-push"):
            with self.subTest(nome=nome):
                self.assertEqual(self.giudica(nome), "blocca")
                self.assertEqual(self.giudica(self.casa / nome, self.fuori), "blocca")

    def test_i_file_di_tutti_i_giorni_restano_liberi(self):
        for nome in ("tests/aiuto.py", "tests/test_nuovo.py", "docs/nota.md", "docs/guida/recinto.md", "docs/hooks/a.py", "README.md",
                     "runs/x/a.py", "tools/nota.txt", "templates/office/dati.json", "docs/skills/a.md", usa_la_casa.FOGLIO_PERMESSI):
            for strumento in STRUMENTI:
                with self.subTest(nome=nome, strumento=strumento):
                    self.assertEqual([self.giudica(modo, strumento=strumento) for modo in (nome, self.casa / nome)], ["libero"] * 2)
        self.assertEqual(self.giudica("tools/visual_office.py"), "blocca")  # il codice, come prima

    def test_un_altro_progetto_non_e_la_casa(self):
        subprocess.run(["git", "init", "-q", str(self.fuori)], check=True)
        for nome in ("skills/a.md", ".github/workflows/ci.yml", ".claude/settings.json", "tools/hooks/a.py", ".env"):
            with self.subTest(nome=nome):
                self.assertEqual(self.giudica(self.fuori / nome), "libero")

    def test_una_cartella_che_si_finge_la_casa_non_apre_niente(self):
        finta = self.casa / "tools" / usa_la_casa.SEGNO_DELLA_CASA
        finta.parent.mkdir(parents=True)
        finta.write_text("", encoding="utf-8")
        self.assertEqual(self.giudica("tools/hooks/comune.py"), "blocca")

    def test_una_cartella_di_lavoro_ha_il_suo_foglio(self):
        lavoro = self.casa / "work" / "tema"
        for nome in (usa_la_casa.SEGNO_DELLA_CASA, usa_la_casa.FOGLIO_PERMESSI):
            (lavoro / nome).parent.mkdir(parents=True, exist_ok=True)
            (lavoro / nome).write_text("", encoding="utf-8")
        (lavoro / ".git").write_text("gitdir: x\n", encoding="utf-8")
        self.permessi("skills/a.md")
        self.assertEqual([self.giudica(lavoro / nome) for nome in ("skills/a.md", ".gitattributes")], ["blocca"] * 2)
        (lavoro / usa_la_casa.FOGLIO_PERMESSI).write_text("skills/a.md\n.gitattributes\n", encoding="utf-8")
        self.assertEqual([self.giudica(lavoro / nome) for nome in ("skills/a.md", ".gitattributes")], ["libero"] * 2)

    def test_il_nome_di_una_cartella_sopra_la_casa_non_apre_niente(self):
        self.permessi("work", "casa", str(self.casa), self.casa.parent.name + "/")
        for nome in self.uno_per_tipo():
            with self.subTest(nome=nome):
                self.assertEqual([self.giudica(nome), self.giudica(self.casa / nome)], ["blocca"] * 2)

    def test_il_foglio_dei_permessi_non_porta_altrove(self):
        foglio = self.casa / usa_la_casa.FOGLIO_PERMESSI
        foglio.unlink()
        foglio.symlink_to(self.casa / "tools" / "hooks" / "comune.py")
        self.assertEqual(self.giudica(usa_la_casa.FOGLIO_PERMESSI), "blocca")

    def test_se_l_elenco_non_si_legge_tutto_chiede_il_permesso(self):
        self.permessi("docs/guida/dichiarato.md")
        rotto = self.fuori / "workspace.py"
        for testo in (None, "", "DEFAULT_PROTECTED = [\nECCEZIONI_PROTETTI = 1\n", "DEFAULT_PROTECTED = []\nECCEZIONI_PROTETTI = 1\n"):
            if testo is not None:
                rotto.write_text("\n" + testo, encoding="utf-8")
            with self.subTest(testo=testo), mock.patch.object(usa_la_casa, "ELENCO_GRANDE", str(rotto)):
                self.assertEqual([self.giudica(nome) for nome in ("docs/nota.md", "docs/guida/dichiarato.md", usa_la_casa.FOGLIO_PERMESSI)],
                                 ["blocca", "libero", "libero"])


class LElencoDelGuardiano(unittest.TestCase):
    """Il guardiano legge l'elenco come testo, perché con il Python del Mac quel programma non si carica: qui si guarda che
    legga proprio quello. Rossa qui: l'elenco in tools/workspace.py è scritto in un modo nuovo, e il guardiano non lo capisce."""

    def test_e_lo_stesso_elenco_della_casa(self):
        self.assertEqual(set(usa_la_casa._elenco_grande(usa_la_casa.ELENCO_GRANDE)), {modello.casefold() for modello in workspace.DEFAULT_PROTECTED})

    def test_da_le_stesse_risposte_della_casa(self):
        """Nomi protetti e nomi vicini, uno per ogni modello scritto a mano o quasi: dei moduli di Python ne basta qualcuno."""
        modelli = [modello for modello in workspace.DEFAULT_PROTECTED if "/" in modello.removesuffix("/__init__.*") or modello[0] < "b"]
        nomi = [modello.replace("*", "x") for modello in modelli]
        self.assertGreater(len(nomi), 500)
        for nome in (*nomi, *(nome + "x" for nome in nomi[::3]), *map(str.upper, nomi[::3]), *file_di_titolare(), "skills", "tests/.git/x", ".GIT/config", "x.gitattributes", "tools/recinto.pyx"):
            if bool(usa_la_casa._nell_elenco(nome)) != bool(workspace.check_path(nome, workspace.DEFAULT_PROTECTED)):
                self.fail(f"il guardiano e la casa non sono d'accordo su {nome}")

    def test_con_un_python_vecchio(self):
        """Il Python 3.9 del Mac non sa l'elenco dei suoi moduli: si guarda quali ha sul disco."""
        with mock.patch.object(sys, "stdlib_module_names", None, create=True):
            elenco = usa_la_casa._elenco_grande.__wrapped__(usa_la_casa.ELENCO_GRANDE)
        self.assertLessEqual({"json.so", "json/__init__.*", "sys.pyc", "tools/hooks/*", "tools/recinto.*.so"}, set(elenco))


if __name__ == "__main__":
    unittest.main()
