"""S22: una prova che nel recinto non può stare in piedi porta il segno «serve fuori dal recinto: …», col motivo.

La misura delle righe nuove gira nel recinto: una prova che lì cade la ferma tutta. Con il segno la prova si salta lì, la
misura lo dice, e fuori gira come sempre. Qui si guardano i fogli di tests/ senza lanciarli, e si trovano i modi certi di
cadere: accendere un altro recinto, leggere i programmi accesi veri, usare una presa di rete che il sostituto non sa
fare, leggere un file con un nome da chiave (`.env`, `.key`…). Quello che si vede solo lanciando lo trova ogni giorno tools/sentinella_recinto.py.

Leggendo il codice però non si vede tutto: la cosa vera può stare in una funzione d'appoggio, o la legge il programma
provato (S22b). Per questo i segni che ci sono stanno anche scritti qui sotto, in SEGNATE: toglierne uno solo, o
aggiungerne uno senza scriverlo, fa la prova rossa.
"""
# prova-di-regola
import ast
import tempfile
import unittest
from pathlib import Path

from tests import nel_recinto
from tools import misura_rotta

FOGLI = Path(__file__).resolve().parent
SEGNO = "serve_fuori_dal_recinto"
# Chi legge i programmi accesi veri, e i pezzi che una prova può sostituire per non leggerli davvero.
LEGGE_I_PROGRAMMI = {"limite_tempo._processi", "limite_tempo._elenco_ps", "recinto._processi", "recinto.spegni_rimasti",
                     "visual_office.process_alive"}
RECINTO_VERO = ("PROGRAMMA_MAC", "sandbox" + "-exec")
RETE_SENZA_SOSTITUTO = {"socket.create_server", "socket.socketpair", "asyncio.start_server"}
LEGGE_UN_FILE = {"read_text", "read_bytes", "stat"}
# Chi porta il segno oggi, riga per riga come in `senza_segno`: «foglio: Classe[.prova] (cosa)».
SEGNATE = """\
test_avvio_servizi.py: AvvioServiziTest.test_con_i_file_delle_password_crea_i_mancanti (chiavi)
test_controlli_qui.py: RecintoVeroTest (recinto)
test_hook_cartella_condivisa.py: ScrittureStrane.test_tilde_di_un_utente_vero (utenti)
test_hook_usa_la_casa.py: TestPercorsiPerComponenti.test_file_fuori_dal_progetto_non_conta (cartella)
test_hook_usa_la_casa.py: TestEstensioniECasaDaFuori.test_file_della_casa_con_percorso_intero_da_un_altra_cartella (cartella)
test_import_progetto_storia.py: TestImportConChiaveNellaStoria.git (chiavi)
test_import_progetto_storia.py: TestImportConChiaveNellaStoria.importa (chiavi)
test_import_progetto_storia.py: TestImportConChiaveNellaStoria.test_chiave_nella_stash_dice_dove (chiavi)
test_import_solo_dentro.py: ImportazioneVeraTest.chiave_gia_preparata (chiavi)
test_import_solo_dentro.py: ImportazioneVeraTest.chiave_riaccesa_da_una_sottocartella (chiavi)
test_import_solo_dentro.py: ArrivoSuGitHubTest.test_con_il_gh_vero_e_un_github_finto_sul_disco (server)
test_import_un_deposito_solo.py: ConUnDepositoDentro.dentro (chiavi)
test_import_un_deposito_solo.py: SiSalvaComePrimaTest.test_un_deposito_con_il_nome_di_una_chiave_resta_e_le_chiavi_vere_no (chiavi)
test_import_un_deposito_solo.py: SiSalvaComePrimaTest.test_un_deposito_diventato_un_file_di_chiavi_non_si_salva (chiavi)
test_land_revisione_dentro.py: LandConRevisione (chiavi)
test_limite_tempo.py: FiglioStaccatoTest (ps)
test_limite_tempo.py: ElenchiProcessiTest.test_elenco_vero_ha_il_gruppo_di_ogni_processo (ps)
test_limite_tempo.py: NipoteStaccatoTest (ps)
test_limite_tempo.py: FinitoInTempoTest.test_pezzo_staccato_dopo_prove_finite_in_tempo_viene_fermato (ps)
test_limite_tempo.py: LavoroVeroTest (ps)
test_limite_tempo.py: NomeTest.test_nome_di_un_processo_vero_senza_argomenti (ps)
test_lucchetto_fuori.py: TestMetterla.test_dentro_torna_indietro (terminale)
test_lucchetto_fuori.py: TestMetterla.test_dentro_se_le_impostazioni_non_si_cambiano (terminale)
test_promozione_giro.py: PromozioneGiroTest.test_token_letto_da_dotenv_se_manca_nell_ambiente (chiavi)
test_pubblico_scanner.py: ValoriDelMacTest.test_valori_sensibili_dei_file_env (chiavi)
test_recinto.py: RecintoVeroSulMacTest (recinto)
test_recinto.py: ProgrammiRimastiMixin.test_un_programma_lasciato_in_sottofondo_si_spegne (ps)
test_recinto.py: ProgrammiRimastiMixin.test_un_programma_scappato_con_setsid_si_spegne (ps)
test_recinto.py: ProgrammiRimastiMixin.test_con_il_tempo_scaduto_si_spegne_lo_stesso (ps)
test_recinto.py: ProgrammiRimastiMixin.test_un_programma_che_non_ascolta_il_colpo_gentile_si_spegne_per_forza (ps)
test_recinto.py: ProgrammiRimastiTest.test_chi_chiama_con_un_gruppo_suo_va_bene_lo_stesso (ps)
test_recinto.py: ProgrammiRimastiTest.test_un_programma_che_non_si_spegne_fa_fallire_il_passo (ps)
test_recinto.py: ProgrammiRimastiNelRecintoVeroTest (recinto)
test_recinto.py: ElencoDeiProgrammiTest.test_ps_vero_vede_anche_chi_chiama (ps)
test_recinto.py: ElencoDeiProgrammiTest.test_lsof_vero_trova_la_cartella_di_un_programma (ps)
test_recinto.py: RifinitureNelRecintoVeroTest (recinto)
test_recinto.py: FessureChiuseNelRecintoVeroTest (recinto)
test_recinto.py: CertificatiDelProgettoNelRecintoVeroTest (recinto)
test_recinto_chiavi.py: ChiaviConIlRecintoVeroTest (recinto)
test_recinto_chiavi.py: LeStradeSonoVereTest.test_fuori_dal_recinto_ogni_strada_apre_una_chiave_finta (chiavi)
test_revisione_percorsi_casa.py: RamiLocaliConControlloAcceso (chiavi)
test_revisore_revisiona.py: TestRevisiona.test_k97_firma_ancora_con_la_chiave_della_casa (chiavi)
test_scarico_pacchetti.py: InstallazioneVeraSulMacTest (recinto)
test_scarico_pacchetti.py: InstallazioneNpmVeraSulMacTest (recinto)
test_scarico_pacchetti.py: InstallazionePyprojectVeraSulMacTest (recinto)
test_sonar_copertura_ambiente.py: SoloIlTokenDiSonar.foglio_leggibile (chiavi)
test_visual_office.py: OfficeSessionsTest.test_process_alive_rejects_reused_pid (ps)
""".splitlines()


def _segni(nodo) -> set[str]:
    """Le cose scritte nei segni messi sopra la classe o la prova."""
    return {str(argomento.value) for d in nodo.decorator_list if isinstance(d, ast.Call) and SEGNO in ast.unparse(d.func)
            for argomento in d.args if isinstance(argomento, ast.Constant)}


def _nomi_del_recinto(albero: ast.Module) -> set[str]:
    """I nomi del foglio che dicono «qui il recinto vero c'è» (per esempio SUL_MAC)."""
    return {bersaglio.id for nodo in albero.body if isinstance(nodo, ast.Assign)
            if any(parola in ast.unparse(nodo.value) for parola in RECINTO_VERO)
            for bersaglio in nodo.targets if isinstance(bersaglio, ast.Name)}


def _solo_col_recinto_vero(nodo, nomi: set[str]) -> bool:
    condizioni = [ast.unparse(d) for d in nodo.decorator_list if "skipUnless" in ast.unparse(d)]
    return any(parola in testo for testo in condizioni for parola in (*RECINTO_VERO, *nomi))


def _lancia_ps(chiamata: ast.Call) -> bool:
    primo = chiamata.args[0] if chiamata.args else None
    return isinstance(primo, ast.List) and bool(primo.elts) and isinstance(primo.elts[0], ast.Constant) \
        and primo.elts[0].value in ("ps", "/bin/ps")


def _legge_una_chiave(funzione: ast.expr) -> bool:
    """`(cartella / ".env").read_text`: nel recinto un file con un nome da chiave non si legge, nemmeno se è finto."""
    return isinstance(funzione, ast.Attribute) and funzione.attr in LEGGE_UN_FILE and any(
        isinstance(pezzo, ast.Constant) and isinstance(pezzo.value, str) and nel_recinto.NOME_DA_CHIAVE.search(pezzo.value)
        for pezzo in ast.walk(funzione.value))


def _cosa_vuole(prova) -> set[str]:
    """Le cose vietate nel recinto che la prova usa per davvero: chi le sostituisce (mock) o passa un `esegui` o un `elenca` finto no."""
    testo = ast.unparse(prova)
    vuole = set()
    for nodo in ast.walk(prova):
        if not isinstance(nodo, ast.Call):
            continue
        nome = ast.unparse(nodo.func)
        finto = "mock.patch" in testo or any(k.arg in ("esegui", "elenca") for k in nodo.keywords)
        if (nome in LEGGE_I_PROGRAMMI and not finto) or (nome.startswith("subprocess.") and _lancia_ps(nodo)):
            vuole.add("ps")
        if nome in RETE_SENZA_SOSTITUTO:
            vuole.add("server")
        if _legge_una_chiave(nodo.func) and "salta_con_una_chiave" not in testo:
            vuole.add("chiavi")
    return vuole


def segnate(foglio: Path) -> list[str]:
    """Le classi e le prove del foglio che hanno il segno, o che si saltano da sole con un nome da chiave."""
    trovate = []
    for classe in (n for n in ast.parse(foglio.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef)):
        trovate += [f"{foglio.name}: {classe.name} ({cosa})" for cosa in _segni(classe)]
        for prova in (n for n in classe.body if isinstance(n, ast.FunctionDef)):
            cose = _segni(prova)
            if any(isinstance(nodo, ast.Call) and ast.unparse(nodo.func).endswith("salta_con_una_chiave")
                   and not any(k.arg == "vietate" for k in nodo.keywords) for nodo in ast.walk(prova)):
                cose |= {"chiavi"}  # con `vietate=` è la prova del segno stesso, non un segno
            trovate += [f"{foglio.name}: {classe.name}.{prova.name} ({cosa})" for cosa in cose]
    return trovate


def senza_segno(foglio: Path) -> list[str]:
    """Le prove del foglio che nel recinto cadrebbero e non hanno il segno, con la cosa che vogliono."""
    albero = ast.parse(foglio.read_text(encoding="utf-8"))
    nomi = _nomi_del_recinto(albero)
    trovate = []
    for classe in (n for n in albero.body if isinstance(n, ast.ClassDef) and not _segni(n)):  # basta un segno: si salta
        if _solo_col_recinto_vero(classe, nomi):
            trovate.append(f"{foglio.name}: {classe.name} (recinto)")
        for prova in (n for n in classe.body if isinstance(n, ast.FunctionDef) and not _segni(n)):
            vuole = _cosa_vuole(prova) | ({"recinto"} if _solo_col_recinto_vero(prova, nomi) else set())
            trovate += [f"{foglio.name}: {classe.name}.{prova.name} ({cosa})" for cosa in sorted(vuole)]
    return trovate


class SegnoDelRecinto(unittest.TestCase):
    def test_ogni_prova_che_nel_recinto_cade_ha_il_segno(self):
        trovate = [voce for foglio in sorted(FOGLI.glob("test_*.py")) for voce in senza_segno(foglio)]
        self.assertEqual(trovate, [], "queste prove nel recinto cadono e fermano la misura delle righe nuove: fai usare "
                                      "loro un sostituto finto, o metti sopra @serve_fuori_dal_recinto(…)")

    def test_i_segni_sono_quelli_dichiarati(self):
        trovate = sorted(voce for foglio in FOGLI.glob("test_*.py") for voce in segnate(foglio))
        self.assertEqual(trovate, sorted(SEGNATE), "i segni «serve fuori dal recinto» non sono quelli scritti in SEGNATE "
                                                  "(tests/test_segno_recinto_regola.py). Un segno tolto per sbaglio va "
                                                  "rimesso: senza, la prova cade nel recinto. Un segno nuovo, o una "
                                                  "prova che cambia nome, va scritto anche in SEGNATE")

    def test_un_segno_tolto_non_passa(self):
        testo = ("class T(unittest.TestCase):\n    @serve_fuori_dal_recinto('ps')\n    def test_a(self):\n        aiuto()\n\n"
                 "    def test_b(self):\n        salta_con_una_chiave('.env')\n\n"
                 "    def test_c(self):\n        salta_con_una_chiave('.env', vietate=set())\n")
        self.assertEqual(self.segnate_in(testo), ["test_x.py: T.test_a (ps)", "test_x.py: T.test_b (chiavi)"])
        self.assertEqual(self.segnate_in(testo.replace("    @serve_fuori_dal_recinto('ps')\n", "")),
                         ["test_x.py: T.test_b (chiavi)"])

    def test_togliendo_i_segni_la_regola_diventa_rossa(self):
        con_ps = ("test_limite_tempo.py", "test_recinto.py", "test_visual_office.py")
        col_recinto = ("test_recinto.py", "test_recinto_chiavi.py", "test_controlli_qui.py", "test_scarico_pacchetti.py")
        for nomi, cosa in ((con_ps, "(ps)"), (col_recinto, "(recinto)")):
            for nome in nomi:
                with self.subTest(foglio=nome, cosa=cosa):
                    righe = (FOGLI / nome).read_text(encoding="utf-8").splitlines(keepends=True)
                    nudo = "".join(riga for riga in righe if not riga.lstrip().startswith(f"@{SEGNO}("))
                    self.assertTrue([v for v in self.trovate_in(nudo) if v.endswith(cosa)])

    def trovate_in(self, testo: str, cerca=senza_segno) -> list[str]:
        with tempfile.TemporaryDirectory() as cartella:
            foglio = Path(cartella) / "test_x.py"
            foglio.write_text(testo, encoding="utf-8")
            return cerca(foglio)

    def segnate_in(self, testo: str) -> list[str]:
        return self.trovate_in(testo, segnate)

    def test_i_modi_di_cadere_uno_per_uno(self):
        classe = "class T(unittest.TestCase):\n    {}def test_a(self):\n        {}\n"
        for corpo, cosa in (("subprocess.run(['ps', '-ax'])", "ps"), ("limite_tempo._processi()", "ps"),
                            ("recinto._processi()", "ps"), ("socket.create_server(('127.0.0.1', 0))", "server"),
                            ("(self.dir / 'conf' / '.env').read_text()", "chiavi"),
                            ("Path(d, 'x.key').read_bytes()", "chiavi")):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.trovate_in(classe.format("", corpo)), [f"test_x.py: T.test_a ({cosa})"])
                self.assertEqual(self.trovate_in(classe.format(f"@{SEGNO}('{cosa}')\n    ", corpo)), [])
        for innocuo in ("recinto._processi(esegui=finto)", "recinto.spegni_rimasti([], set(), 0, elenca=finto)",
                        "subprocess.run(['git', 'ps'])", "(self.dir / '.env').write_text('')",
                        "(self.dir / 'prova.env.txt').read_text()",
                        "salta_con_una_chiave('.env'); (self.dir / '.env').read_text()", "subprocess.run(comando)",
                        "with mock.patch.object(limite_tempo, '_elenco_ps'): limite_tempo._processi()"):
            with self.subTest(innocuo=innocuo):
                self.assertEqual(self.trovate_in(classe.format("", innocuo)), [])

    def test_il_nome_che_dice_sul_mac_si_segue(self):
        testo = ("import unittest\nSUL_MAC = Path(recinto.PROGRAMMA_MAC).exists()\n\n\n"
                 "@unittest.skipUnless(SUL_MAC, 'solo sul Mac')\nclass T(unittest.TestCase):\n    pass\n")
        self.assertEqual(self.trovate_in(testo), ["test_x.py: T (recinto)"])

    def test_il_segno_e_la_misura_usano_la_stessa_frase(self):
        self.assertEqual(nel_recinto.SERVE_FUORI, misura_rotta.SERVE_FUORI)


if __name__ == "__main__":
    unittest.main()
