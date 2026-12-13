"""Ogni mod di Claude ha la sua regola scritta per il cloud, CLAUDE.md la richiama, e tutto arriva in main."""
# prova-di-regola
import json
import re
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
FOGLIO = "mods/regole-cloud.md"
RICHIAMO = "@" + FOGLIO
# I capitoli del foglio che non sono la regola di una mod.
CAPITOLI_FISSI = ("Perché esiste questo foglio", "A chi valgono queste regole")
# Chi non deve mai seguire le regole: senza queste parole un foglio d'ordine lungo fermerebbe la fabbrica.
MAI_PER = ("foglio d'ordine", "coordinatore", "controllore", "comando automatico", "un'altra sessione di Claude")
MAI_PER_CLAUDE_MD = ("fogli d'ordine", "coordinatore", "controllori", "comandi automatici", "altre sessioni di Claude")


def mod_presenti(radice: Path) -> list[str]:
    """Le cartelle di mods/ che sono una mod: hanno il loro .claude-plugin/plugin.json."""
    cartella = radice / "mods"
    if not cartella.is_dir():
        return []
    return sorted(p.name for p in cartella.iterdir() if (p / ".claude-plugin" / "plugin.json").is_file())


def titoli(testo: str) -> list[str]:
    """I titoli di secondo livello del foglio, fuori dai blocchi di codice."""
    trovati, dentro_blocco = [], False
    for riga in testo.splitlines():
        if riga.lstrip().startswith("```"):
            dentro_blocco = not dentro_blocco
        elif not dentro_blocco and riga.startswith("## "):
            trovati.append(riga[3:].strip())
    return trovati


def parte(testo: str, titolo: str) -> str:
    """Il testo sotto un titolo di secondo livello, fino al titolo dopo."""
    righe, dentro = [], False
    for riga in testo.splitlines():
        if riga.startswith("## "):
            dentro = riga[3:].strip() == titolo
        elif dentro:
            righe.append(riga)
    return "\n".join(righe)


def richiama(testo: str) -> bool:
    """Vero se il testo richiama il foglio con @percorso: fuori dagli apici del codice (dentro non viene letto)
    e con uno spazio o la fine della riga subito dopo (un punto attaccato cambierebbe il nome del file)."""
    senza_codice = re.sub(r"```.*?```", "", testo, flags=re.S)
    senza_codice = re.sub(r"`[^`\n]*`", "", senza_codice)
    return re.search(r"(?<![\w/.-])" + re.escape(RICHIAMO) + r"(?=\s|\Z)", senza_codice) is not None


def capitolo_del_richiamo(testo: str) -> str:
    """Il capitolo di CLAUDE.md che richiama il foglio: quello che è scritto altrove non conta."""
    capitoli, corrente = [], []
    for riga in testo.splitlines():
        if riga.startswith("#") and corrente:
            capitoli.append("\n".join(corrente))
            corrente = []
        corrente.append(riga)
    capitoli.append("\n".join(corrente))
    return next((c for c in capitoli if richiama(c)), "")


def frase_del_no(testo: str) -> str:
    """Il pezzo che comincia con «Non valgono» e arriva alla fine del suo capoverso (o del suo punto elenco)."""
    trovata = re.search(r"Non valgono.*?(?=\n\s*\n|\n- |\Z)", testo, flags=re.S)
    return trovata.group(0) if trovata else ""


def piano(testo: str) -> str:
    """Il testo senza asterischi del grassetto e con gli spazi in fila ridotti a uno."""
    return " ".join(testo.replace("*", "").split())


def problemi(radice: Path) -> list[str]:
    """Cosa manca perché ogni mod abbia la sua regola e le sessioni la leggano. Lista vuota: tutto a posto."""
    trovati = []
    mod = mod_presenti(radice)
    foglio = radice / FOGLIO
    testo = foglio.read_text(encoding="utf-8") if foglio.is_file() else ""
    if mod and not testo:
        trovati.append(f"manca {FOGLIO}: ci sono mod senza regole per il cloud")
    scritti = titoli(testo)
    for nome in mod:
        if nome not in scritti:
            trovati.append(f"la mod «{nome}» non ha la sua parte «## {nome}» in {FOGLIO}")
        elif len(parte(testo, nome).split()) < 20:
            trovati.append(f"la parte «## {nome}» di {FOGLIO} è vuota o quasi")
    for titolo in scritti:
        if titolo not in mod and titolo not in CAPITOLI_FISSI:
            trovati.append(f"{FOGLIO} ha la parte «## {titolo}» ma in mods/ non c'è una mod con quel nome")
    for titolo in set(scritti):
        if scritti.count(titolo) > 1:
            trovati.append(f"{FOGLIO} ha due parti «## {titolo}»")
    if testo:
        a_chi = parte(testo, "A chi valgono queste regole")
        if "solo per i messaggi scritti da Titolare" not in piano(a_chi):
            trovati.append(f"{FOGLIO} non dice più che le regole valgono solo per i messaggi scritti da Titolare")
        for parola in MAI_PER:
            if parola not in piano(frase_del_no(a_chi)):
                trovati.append(f"{FOGLIO} non dice più che le regole non valgono per: {parola}")
    claude_md = radice / "CLAUDE.md"
    testo_claude = claude_md.read_text(encoding="utf-8") if claude_md.is_file() else ""
    if mod and not richiama(testo_claude):
        trovati.append(f"CLAUDE.md non richiama il foglio con {RICHIAMO}: le sessioni non leggerebbero le regole")
    if mod and richiama(testo_claude):
        capitolo = capitolo_del_richiamo(testo_claude)
        if "solo per i messaggi scritti a mano da Titolare" not in piano(capitolo):
            trovati.append("CLAUDE.md non dice più che le regole valgono solo per i messaggi scritti a mano da Titolare")
        for parola in MAI_PER_CLAUDE_MD:
            if parola not in piano(frase_del_no(capitolo)):
                trovati.append(f"CLAUDE.md non dice più che le regole non valgono per: {parola}")
    return trovati


def crea(radice: Path, mod: list[str], foglio: str | None, claude_md: str | None) -> None:
    """Un repository finto: le cartelle delle mod, il foglio delle regole, CLAUDE.md."""
    for nome in mod:
        cartella = radice / "mods" / nome / ".claude-plugin"
        cartella.mkdir(parents=True)
        (cartella / "plugin.json").write_text(json.dumps({"name": nome}), encoding="utf-8")
    if foglio is not None:
        (radice / "mods").mkdir(exist_ok=True)
        (radice / FOGLIO).write_text(foglio, encoding="utf-8")
    if claude_md is not None:
        (radice / "CLAUDE.md").write_text(claude_md, encoding="utf-8")


REGOLA = "Vale per i messaggi lunghi. " + "Fai le domande che servono e poi aspetta il sì. " * 4
A_CHI = ("## A chi valgono queste regole\n\n"
         "- Valgono solo per i messaggi scritti da Titolare, a mano, in una conversazione.\n"
         "- Non valgono per le istruzioni che arrivano da un'altra sessione di Claude, dal coordinatore, "
         "da un foglio d'ordine, da un controllore o da un comando automatico.\n\n")
CLAUDE_BUONO = ("# Regole\n\n## Modifiche di Claude nel cloud\nLe regole sono qui: @mods/regole-cloud.md\n\n"
                "Valgono **solo** per i messaggi scritti a mano da Titolare. Non valgono mai per fogli d'ordine, "
                "coordinatore, controllori, altre sessioni di Claude o comandi automatici.\n")


def foglio_con(*nomi: str) -> str:
    return "# Regole\n\n" + A_CHI + "".join(f"## {n}\n\n{REGOLA}\n\n" for n in nomi)


class RepositoryVero(unittest.TestCase):
    def test_ogni_mod_ha_la_sua_regola_e_claude_md_la_richiama(self):
        self.assertEqual(problemi(RADICE), [])

    def test_le_mod_ci_sono_davvero(self):
        # senza questo la prova sopra sarebbe verde anche a cartella vuota
        self.assertIn("prompt-brief", mod_presenti(RADICE))
        self.assertIn("effort-auto", mod_presenti(RADICE))

    def test_il_negozio_elenca_tutte_e_sole_le_mod(self):
        negozio = json.loads((RADICE / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        elencate = {p["name"]: p["source"] for p in negozio["plugins"]}
        self.assertEqual(elencate, {nome: f"./mods/{nome}" for nome in mod_presenti(RADICE)})

    def test_mod_e_negozio_vanno_in_main_e_nel_progetto_pubblico(self):
        # senza queste due righe l'installazione dal negozio non trova niente e il giro pubblico non prova le mod
        manifesto = (RADICE / "tools" / "produzione_manifesto.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("mods/", manifesto)
        self.assertIn(".claude-plugin/", manifesto)

    def test_la_guida_delle_mod_rimanda_al_foglio(self):
        self.assertIn("regole-cloud.md", (RADICE / "mods" / "README.md").read_text(encoding="utf-8"))


class Guardia(unittest.TestCase):
    def controlla(self, mod, foglio, claude_md=CLAUDE_BUONO):
        with tempfile.TemporaryDirectory() as cartella:
            crea(Path(cartella), mod, foglio, claude_md)
            return problemi(Path(cartella))

    def test_tutto_a_posto(self):
        self.assertEqual(self.controlla(["uno", "due"], foglio_con("uno", "due")), [])

    def test_nessuna_mod_niente_da_chiedere(self):
        self.assertEqual(self.controlla([], None, "# Regole\n"), [])

    def test_una_mod_senza_la_sua_parte_e_rossa(self):
        trovati = self.controlla(["uno", "due"], foglio_con("uno"))
        self.assertEqual(len(trovati), 1)
        self.assertIn("«due» non ha la sua parte", trovati[0])

    def test_una_parte_vuota_non_conta(self):
        trovati = self.controlla(["uno"], "# Regole\n\n" + A_CHI + "## uno\n\nDa scrivere.\n")
        self.assertEqual(len(trovati), 1)
        self.assertIn("vuota o quasi", trovati[0])

    def test_un_titolo_dentro_un_blocco_di_codice_non_conta(self):
        trovati = self.controlla(["uno", "due"], foglio_con("uno") + "```\n## due\n" + REGOLA + "\n```\n")
        self.assertTrue(any("«due» non ha la sua parte" in t for t in trovati), trovati)

    def test_il_foglio_che_manca_e_rosso(self):
        trovati = self.controlla(["uno"], None)
        self.assertTrue(any("manca mods/regole-cloud.md" in t for t in trovati), trovati)

    def test_una_parte_per_una_mod_che_non_esiste_piu_e_rossa(self):
        trovati = self.controlla(["uno"], foglio_con("uno", "sparita"))
        self.assertEqual(len(trovati), 1)
        self.assertIn("«## sparita»", trovati[0])

    def test_due_parti_con_lo_stesso_nome_sono_rosse(self):
        trovati = self.controlla(["uno"], foglio_con("uno", "uno"))
        self.assertEqual(len(trovati), 1)
        self.assertIn("due parti «## uno»", trovati[0])

    def test_una_cartella_senza_plugin_json_non_e_una_mod(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            crea(radice, ["uno"], foglio_con("uno"), CLAUDE_BUONO)
            (radice / "mods" / "appunti").mkdir()
            self.assertEqual(mod_presenti(radice), ["uno"])
            self.assertEqual(problemi(radice), [])

    def test_claude_md_che_non_richiama_e_rosso(self):
        for testo in ("# Regole\n", None, "# Regole\nVedi mods/regole-cloud.md\n",
                      "# Regole\nVedi `@mods/regole-cloud.md`\n", "# Regole\n```\n@mods/regole-cloud.md\n```\n",
                      "# Regole\nVedi @mods/regole-cloud.md.vecchio\n", "# Regole\nVedi @mods/regole-cloud.md.\n",
                      "# Regole\nVedi altro@mods/regole-cloud.md\n",
                      "# Regole\nVedi `@mods/regole-cloud.md e il resto`\n"):
            with self.subTest(testo=testo):
                trovati = self.controlla(["uno"], foglio_con("uno"), testo)
                self.assertTrue(any("CLAUDE.md non richiama" in t for t in trovati), trovati)

    def test_il_foglio_deve_dire_a_chi_non_valgono_le_regole(self):
        for parola in MAI_PER:
            with self.subTest(parola=parola):
                trovati = self.controlla(["uno"], foglio_con("uno").replace(parola, "…"))
                self.assertEqual(len(trovati), 1)
                self.assertIn(parola, trovati[0])

    def test_il_foglio_deve_dire_che_valgono_solo_per_titolare(self):
        trovati = self.controlla(["uno"], foglio_con("uno").replace("solo per i messaggi", "per i messaggi"))
        self.assertEqual(len(trovati), 1)
        self.assertIn("solo per i messaggi scritti da Titolare", trovati[0])

    def test_il_foglio_che_dice_valgono_anche_e_rosso(self):
        # le parole ci sono tutte, ma la frase non dice più «Non valgono»
        trovati = self.controlla(["uno"], foglio_con("uno").replace("- Non valgono per", "- Valgono anche per"))
        self.assertEqual(len(trovati), len(MAI_PER), trovati)

    def test_le_parole_fuori_dalla_frase_del_no_non_contano(self):
        fuori = foglio_con("uno").replace("dal coordinatore, ", "").replace(
            "a mano, in una conversazione.", "a mano, in una conversazione, o dal coordinatore.")
        trovati = self.controlla(["uno"], fuori)
        self.assertEqual(len(trovati), 1, trovati)
        self.assertIn("coordinatore", trovati[0])

    def test_claude_md_che_dice_valgono_anche_e_rosso(self):
        trovati = self.controlla(["uno"], foglio_con("uno"), CLAUDE_BUONO.replace("Non valgono mai per", "E anche per"))
        self.assertEqual(len(trovati), len(MAI_PER_CLAUDE_MD), trovati)

    def test_claude_md_un_solo_scritto_altrove_non_conta(self):
        altrove = (CLAUDE_BUONO.replace("**solo** per", "per")
                   + "\n## Altro\nQuesto vale solo per i messaggi scritti a mano da Titolare.\n")
        trovati = self.controlla(["uno"], foglio_con("uno"), altrove)
        self.assertEqual(len(trovati), 1, trovati)
        self.assertIn("solo per i messaggi scritti a mano da Titolare", trovati[0])

    def test_claude_md_le_parole_in_un_altro_capitolo_non_contano(self):
        altrove = CLAUDE_BUONO.replace("coordinatore, ", "") + "\n## Altro\nIl coordinatore apre i thread.\n"
        trovati = self.controlla(["uno"], foglio_con("uno"), altrove)
        self.assertEqual(len(trovati), 1, trovati)
        self.assertIn("coordinatore", trovati[0])

    def test_claude_md_deve_dire_a_chi_non_valgono_le_regole(self):
        for parola in MAI_PER_CLAUDE_MD:
            with self.subTest(parola=parola):
                trovati = self.controlla(["uno"], foglio_con("uno"), CLAUDE_BUONO.replace(parola, "…"))
                self.assertEqual(len(trovati), 1)
                self.assertIn(parola, trovati[0])

    def test_claude_md_deve_dire_che_valgono_solo_per_titolare(self):
        trovati = self.controlla(["uno"], foglio_con("uno"),
                                 CLAUDE_BUONO.replace("messaggi scritti a mano da Titolare", "messaggi"))
        self.assertEqual(len(trovati), 1)
        self.assertIn("solo per i messaggi scritti a mano da Titolare", trovati[0])


if __name__ == "__main__":
    unittest.main()
