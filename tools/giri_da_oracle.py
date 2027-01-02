"""I giri pubblici lanciati dalla macchina Oracle, quando il Mac dorme (ordine O22).

Il giro è lo stesso del Mac (tools/pubblico_giro.py): qui ci sono solo le cose che su Oracle mancano.
1. Un «aiutante» di GitHub (una GitHub App di Titolare) al posto di una chiave personale. Ha un'identità sua, è montato
   sulla sola copia pubblica, riceve permessi che durano un'ora e una regola di GitHub gli chiude ogni ramo che non è casa/….
   Sonar non ha bisogno di una chiave: il voto della copia si legge senza.
2. Il «fagotto» del Mac: parole private, casi già ammessi, nome della cartella personale. Così la copia esce uguale.
   Le chiavi vere del Mac non viaggiano: di quelle lunghe c'è solo l'impronta, per riconoscerle se finiscono in un lavoro.
3. L'allarme (`sorveglia`): a ogni giro, e ogni 10 minuti da tools/allinea_copia.py, confronta le scritture dell'aiutante
   con il registro di quelle fatte qui. Se ce n'è una che non è nostra l'aiutante viene smontato: da lì la sua chiave non
   apre più niente, e rimontarlo può farlo solo Titolare.

Il `main` della copia lo aggiorna solo il Mac. Se è rimasto indietro (subito dopo una promozione) il giro parte lo stesso,
senza scriverlo: prima e dopo si guarda se il confronto con quel main vecchio può dare un verde sbagliato (O23,
`perche_non_so` e `righe_annacquate`). Se può, la risposta è «non so», mai «verde».

Tutto sta nella cartella del portiere (~/.house-notify/pubblico-giro): fuori dal progetto, chiusa agli altri utenti
(600), mai aperta dal recinto, mai toccata dallo specchio. Il permesso di un'ora va solo ai comandi che parlano con la
copia pubblica, nel loro ambiente: mai nella riga di comando, mai nei registri. A fine giro si butta.

Uso:
    python -m tools.giri_da_oracle prepara    # sul Mac: chiude i rami con la regola e passa fagotto e chiave a «ricevi»
    python -m tools.giri_da_oracle ricevi     # sulla macchina: prova l'aiutante e, se va bene, mette tutto al suo posto
    python -m tools.giri_da_oracle stato      # che cosa c'è e se funziona
    python -m tools.giri_da_oracle sorveglia  # un controllo dell'allarme, adesso
    python -m tools.giri_da_oracle togli      # toglie chiave e fagotto dalla macchina
Con --candidata lo chiama tools/controlli_pubblici.py, al posto dello script del Mac.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import jwt
import requests

from tools import copertura_righe_nuove, notifica_mac, pubblico_giro, ramo_base, riferimento_git, sistema, workspace
from tools import pubblico_scanner as scanner

CHIAVE = "aiutante.pem"
FAGOTTO = "dal-mac.json"
REGISTRO = "mandati.json"  # le scritture fatte da qui: serve all'allarme e resta anche dopo «togli»
SPENTO = "aiutante-spento.txt"
GIA_DETTE = "gia-dette.json"  # le scritture estranee di un allarme già scattato: dopo che Titolare rimonta non suonano di nuovo
MACCHINA = "ai-software-house-allinea.json"  # nei registri: lo scrive tools/allinea_copia.py
ELENCHI = (pubblico_giro.FILE_PAROLE, "privati.txt", "ammessi.txt")
API = "https://api.github.com"
PERMESSI = {"contents": "write", "pull_requests": "write", "actions": "read"}
REGOLE: tuple[tuple[str, str, list[str]], ...] = (  # due nomi diversi: GitHub rifiuta due regole con lo stesso nome, anche se una è per i rami e una per le etichette
    ("branch", "Solo la casa scrive fuori dai rami di prova", ["refs/heads/casa/**"]),
    ("tag", "Solo la casa mette le etichette", []))
AMMINISTRATORE = 5  # il numero che GitHub dà al ruolo «Repository admin»: Titolare, quindi il Mac
CHIUSURE = ("creation", "update", "deletion", "non_fast_forward")
PAGINA_AIUTANTI = "https://github.com/settings/apps"
INVIO_BUONO = re.compile(r"([0-9a-f]{40,64}):(refs/heads/casa/[A-Za-z0-9][A-Za-z0-9._-]*)")
MINIMO_IMPRONTA = 16  # una password corta si potrebbe indovinare partendo dalla sua impronta: quella resta sul Mac
IN_ATTESA = 3  # stesso codice di tools.promozione_pubblica.IN_ATTESA
NON_SO = 2  # per tools/controlli_pubblici.py è «fermo»: né verde né rosso
MAIN_DEL_MAC = re.compile(r"Stato di main \(copia anonimizzata\) ([0-9a-f]{8})")  # così lo firma tools/pubblico_giro.py
TETTO_DEI_TIPI = "tools/mypy_tetto.txt"
CONTI_DI_SONAR = (  # (quante righe non vanno bene, su quante, come si dicono): senza il primo numero vale il secondo, nel dubbio non va
    ("new_uncovered_lines", "new_lines_to_cover", "righe nuove senza una prova"),
    ("new_uncovered_conditions", "new_conditions_to_cover", "scelte nuove senza una prova"),
    ("new_duplicated_lines", "new_lines", "righe nuove ripetute"))
MEMORIA = 30 * 86400  # secondi: l'allarme guarda una settimana, il registro ne ricorda di più
FERMO = 3600  # secondi: oltre un'ora senza un controllo della macchina, l'allarme non è acceso
LENTEZZA = 15 * 60  # secondi che si lasciano a GitHub per scrivere una nostra scrittura nella sua storia


class NonPronto(RuntimeError):
    """Manca qualcosa o qualcosa non va: il messaggio lo dice a parole semplici, senza mai la chiave."""


class ReteMuta(NonPronto):
    """GitHub non risponde: non vuol dire né bene né male."""


class MainIndietro(RuntimeError):
    """Il main della copia non è quello di adesso. Il testo è «albero firma» del suo ultimo salvataggio: quali file ha e a quale main vero è fermo."""


# --- i fogli sulla macchina ---------------------------------------------------------------------------------------

def _cartella() -> Path:
    return Path(pubblico_giro.CASA)


def pronto(cartella: Path | None = None, sotto_prova=notifica_mac.sotto_prova) -> bool:
    """Vero solo su Linux, con chiave e fagotto al loro posto. Dentro le prove è falso: non parte mai un giro vero."""
    cartella = cartella or _cartella()
    return sistema.nome() == "linux" and not sotto_prova() and all((cartella / nome).is_file() for nome in (CHIAVE, FAGOTTO))


def comando() -> list[str]:
    return [sys.executable, "-m", "tools.giri_da_oracle"]


def _scrivi_chiuso(file: Path, testo: str) -> None:
    """Il file nasce già chiuso agli altri utenti (600) e prende il suo posto in un colpo solo."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.parent.chmod(0o700)
    provvisorio = file.with_name(f".{file.name}.{os.getpid()}")
    provvisorio.unlink(missing_ok=True)
    with open(os.open(provvisorio, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as aperto:
        aperto.write(testo)
    provvisorio.replace(file)


def _apri(testo: str) -> dict[str, Any]:
    """Il fagotto, solo se ha tutte le sue parti: con una parte in meno il controllo sarebbe più largo di quello del Mac."""
    try:
        fagotto = json.loads(testo)
        if (not fagotto["casa"].startswith("/Users/") or set(fagotto["elenchi"]) != set(ELENCHI)
                or not all(isinstance(valore, str) for valore in (*fagotto["elenchi"].values(), *fagotto["dati"]))
                or not re.fullmatch(r"\d+", fagotto["aiutante"])
                or not all(re.fullmatch(r"\d+:[0-9a-f]{32}", voce) for voce in fagotto["impronte"])):
            raise ValueError("parti sbagliate")
        bytes.fromhex(fagotto["sale"])
        int(fagotto["quando"])
    except (ValueError, KeyError, TypeError, AttributeError) as errore:
        raise NonPronto("il fagotto del Mac manca o è rovinato: rilancia la riga che lo manda") from errore
    return fagotto


def leggi_fagotto(cartella: Path) -> dict[str, Any]:
    try:
        return _apri((cartella / FAGOTTO).read_text(encoding="utf-8"))
    except OSError as errore:
        raise NonPronto("su questa macchina manca il fagotto del Mac (le parole private da nascondere)") from errore


# --- l'aiutante ---------------------------------------------------------------------------------------------------

class Aiutante:
    """La GitHub App. Con la sua chiave si presenta a GitHub; per lavorare chiede ogni volta un permesso di un'ora."""

    def __init__(self, numero: str, chiave: str, chiedi=requests.request):
        self.numero, self.chiave, self.chiedi = numero, chiave, chiedi

    @classmethod
    def dal_foglio(cls, cartella: Path) -> Aiutante:
        foglio = cartella / CHIAVE
        try:
            if foglio.is_symlink() or foglio.stat().st_mode & 0o077:
                raise NonPronto("il foglio della chiave si può leggere da altri utenti: togli la chiave e rimettila")
            return cls(leggi_fagotto(cartella)["aiutante"], foglio.read_text(encoding="utf-8"))
        except OSError as errore:
            raise NonPronto("su questa macchina non c'è la chiave dell'aiutante") from errore

    def domanda(self, metodo: str, percorso: str, permesso: str = "", dati: dict | None = None) -> requests.Response:
        try:
            return self.chiedi(metodo, f"{API}/{percorso}", json=dati, timeout=30, headers={
                "Authorization": f"Bearer {permesso or self._tessera()}", "Accept": "application/vnd.github+json"})
        except requests.RequestException:
            raise ReteMuta("GitHub non risponde: riprova fra poco") from None  # l'errore vero può contenere la chiave

    def _tessera(self) -> str:
        adesso = int(time.time())
        try:
            return jwt.encode({"iat": adesso - 60, "exp": adesso + 540, "iss": self.numero}, self.chiave, algorithm="RS256")
        except (ValueError, TypeError, jwt.PyJWTError):
            raise NonPronto("il foglio della chiave dell'aiutante è rovinato: rimetti la chiave") from None

    def _json(self, risposta: requests.Response, *buoni: int, altrimenti: str) -> Any:
        if risposta.status_code not in buoni:
            raise ReteMuta("GitHub ha un problema: riprova fra poco") if risposta.status_code >= 500 else NonPronto(altrimenti)
        return risposta.json()

    def nome(self) -> str:
        """Il nome con cui GitHub firma le sue scritture."""
        app = self._json(self.domanda("GET", "app"), 200, altrimenti="GitHub non riconosce l'aiutante: controlla il numero (App ID) e la chiave")
        return f"{app['slug']}[bot]"

    def posto(self) -> dict[str, Any]:
        """Dove è montato: deve essere la copia pubblica."""
        return self._json(self.domanda("GET", f"repos/{pubblico_giro.REPO}/installation"), 200,
                          altrimenti="l'aiutante non è montato su ai-software-house-ci: premi «Install» nella sua pagina")

    @contextlib.contextmanager
    def permesso(self) -> Iterator[str]:
        """Un permesso per la sola copia pubblica. Dura un'ora, ma si butta appena finito."""
        dati = {"repositories": [pubblico_giro.REPO.split("/")[1]], "permissions": PERMESSI}
        nuovo = self._json(self.domanda("POST", f"app/installations/{self.posto()['id']}/access_tokens", dati=dati), 201,
                           altrimenti="GitHub non dà il permesso all'aiutante: guarda i suoi permessi")["token"]
        try:
            yield nuovo
        finally:
            with contextlib.suppress(NonPronto):
                self.domanda("DELETE", "installation/token", nuovo)

    def prova(self) -> None:
        """`NonPronto`, con il motivo, se l'aiutante può più del dovuto, meno del dovuto, o se la regola sui rami non c'è."""
        nome, posto = self.nome(), self.posto()
        ha = {voce: valore for voce, valore in posto["permissions"].items() if voce != "metadata"}
        if ha != PERMESSI:
            diversi = ", ".join(sorted(voce for voce in {*ha, *PERMESSI} if ha.get(voce) != PERMESSI.get(voce)))
            raise NonPronto(f"i permessi di {nome} non sono quelli giusti: guarda {diversi}")
        if posto.get("repository_selection") != "selected":
            raise NonPronto("l'aiutante è montato su tutti i tuoi progetti: scegli «Only select repositories» e solo ai-software-house-ci")
        with self.permesso() as permesso:
            for ramo in sorted({*ramo_base.PROTETTI} - {"HEAD"}):
                regole = self._json(self.domanda("GET", f"repos/{pubblico_giro.REPO}/rules/branches/{ramo}", permesso), 200,
                                    altrimenti="non riesco a leggere le regole della copia pubblica")
                if mancano := set(CHIUSURE) - {regola["type"] for regola in regole}:
                    raise NonPronto(f"il ramo {ramo} della copia non è chiuso all'aiutante (manca: {', '.join(sorted(mancano))})")
        # il permesso qui sopra è già ristretto: per sapere dove arriva la chiave si guarda dove l'aiutante è montato
        intero = self._json(self.domanda("POST", f"app/installations/{posto['id']}/access_tokens"), 201, altrimenti="GitHub non dà il permesso")["token"]
        progetti = self._json(self.domanda("GET", "installation/repositories", intero), 200, altrimenti="non vedo dove è montato l'aiutante")
        self.domanda("DELETE", "installation/token", intero)
        if [progetto["full_name"] for progetto in progetti["repositories"]] != [pubblico_giro.REPO]:
            raise NonPronto("l'aiutante apre anche altri progetti: lasciagli solo ai-software-house-ci")

    def scritture(self) -> list[tuple[str, str, str, int]]:
        """Le scritture dell'aiutante nell'ultima settimana, chiunque le abbia fatte: (ramo, salvataggio, tipo, numero)."""
        nome = self.nome()
        with self.permesso() as permesso:
            storia = self._json(self.domanda("GET", f"repos/{pubblico_giro.REPO}/activity?time_period=week&per_page=100&actor={nome}", permesso),
                                200, altrimenti="non riesco a leggere la storia della copia pubblica")
        return [(voce["ref"], voce["after"], voce["activity_type"], voce["id"]) for voce in storia]

    def smonta(self) -> bool:
        """Toglie l'aiutante dalla copia. Smontato e non solo sospeso: una sospensione la toglie chi ha la chiave, questo no."""
        risposta = self.domanda("GET", f"repos/{pubblico_giro.REPO}/installation")
        if risposta.status_code == 404:
            return True
        numero = self._json(risposta, 200, altrimenti="GitHub non dice dove è montato l'aiutante")["id"]
        return self.domanda("DELETE", f"app/installations/{numero}").status_code == 204


# --- l'allarme ----------------------------------------------------------------------------------------------------

def _registro(cartella: Path) -> dict[str, dict[str, Any]]:
    """«ramo salvataggio» → quando, e se GitHub l'ha accettato. Un registro perso fa scattare l'allarme: nel dubbio si chiude."""
    try:
        voci = json.loads((cartella / REGISTRO).read_text(encoding="utf-8"))
        return {nome: voce for nome, voce in voci.items() if time.time() - voce["quando"] < MEMORIA}
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return {}


def _segna(cartella: Path, ramo: str, salvataggio: str, arrivato: bool) -> None:
    voci = _registro(cartella) | {f"{ramo} {salvataggio}": {"quando": time.time(), "arrivato": arrivato}}
    _scrivi_chiuso(cartella / REGISTRO, json.dumps(voci))


def _gia_dette(cartella: Path) -> list[int]:
    """I numeri delle scritture estranee per cui l'allarme è già scattato. Foglio perso: suona di nuovo, nel dubbio si chiude."""
    try:
        return list(json.loads((cartella / GIA_DETTE).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return []


def sorveglia(cartella: Path | None = None, aiutante: Aiutante | None = None) -> str | None:
    """Una frase se qualcosa non va, None se ogni scrittura dell'aiutante è nostra. `ReteMuta` se GitHub non risponde.

    Una scrittura non nostra (anche un ramo cancellato o forzato) smonta l'aiutante e toglie la chiave da qui."""
    cartella = cartella or _cartella()
    with contextlib.suppress(OSError):
        return (cartella / SPENTO).read_text(encoding="utf-8").strip()
    if aiutante is None and not (cartella / CHIAVE).is_file():
        return None
    aiutante = aiutante or Aiutante.dal_foglio(cartella)
    viste = aiutante.scritture()
    nostre = _registro(cartella)  # letto dopo: ogni nostra scrittura si segna prima di partire
    dette = _gia_dette(cartella)
    estranee = [voce for voce in viste if voce[3] not in dette
                and (f"{voce[0]} {voce[1]}" not in nostre or voce[2] not in ("push", "branch_creation"))]
    if estranee:
        if not aiutante.smonta():
            return f"un estraneo ha scritto nella copia pubblica e NON riesco a spegnere l'aiutante: toglilo tu da {PAGINA_AIUTANTI}"
        frase = (f"un estraneo ha scritto nella copia pubblica ({len(estranee)} volte): ho spento l'aiutante. "
                 f"Prima di rimontarlo butta la sua chiave vecchia e fanne una nuova: {PAGINA_AIUTANTI}. "
                 "Cambia anche la chiave di Sonar della copia pubblica")
        _scrivi_chiuso(cartella / GIA_DETTE, json.dumps([*dette, *(voce[3] for voce in estranee)]))
        _scrivi_chiuso(cartella / SPENTO, frase + "\n")
        (cartella / CHIAVE).unlink(missing_ok=True)
        return frase
    adesso, note = time.time(), {f"{ramo} {salvataggio}" for ramo, salvataggio, *_ in viste}
    if len(viste) < 100 and any(voce["arrivato"] and LENTEZZA < adesso - voce["quando"] < 6 * 86400 and nome not in note
                                for nome, voce in nostre.items()):
        return "l'allarme dell'aiutante non vede le nostre scritture: finché non le vede non mando niente"
    return None


# --- dal Mac alla macchina ----------------------------------------------------------------------------------------

def chiudi_i_rami(esegui=subprocess.run) -> None:
    """Sul Mac: la regola di GitHub che lascia all'aiutante solo i rami casa/…. Chi amministra (il Mac) passa come prima."""
    def gh(*parole: str, dati: str | None = None) -> str:
        r = esegui(["gh", "api", *parole], input=dati, capture_output=True, text=True, timeout=60, check=False)
        if r.returncode:
            raise NonPronto("non riesco a mettere la regola sui rami della copia pubblica: " + f"{r.stderr.strip()} {r.stdout.strip()}"[:400])
        return r.stdout

    dove = f"repos/{pubblico_giro.REPO}/rulesets"
    gia = {(regola["name"], regola["target"]) for regola in json.loads(gh(dove))}
    for cosa, nome, tranne in REGOLE:
        if (nome, cosa) not in gia:
            gh("-X", "POST", dove, "--input", "-", dati=json.dumps({
                "name": nome, "target": cosa, "enforcement": "active", "rules": [{"type": tipo} for tipo in CHIUSURE],
                "bypass_actors": [{"actor_id": AMMINISTRATORE, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
                "conditions": {"ref_name": {"include": ["~ALL"], "exclude": tranne}}}))


def _chiave_scaricata(scaricati: Path) -> str:
    fogli = sorted(scaricati.glob("*.private-key.pem"), key=lambda foglio: foglio.stat().st_mtime)
    if not fogli:
        raise NonPronto("non trovo la chiave fra i file scaricati: premi «Generate a private key» nella pagina dell'aiutante")
    return fogli[-1].read_text(encoding="utf-8")


def fagotto_del_mac(numero: str) -> dict[str, Any]:
    """Elenchi, nome della cartella e impronte delle chiavi di questo Mac. Serve a Oracle e al portiere del progetto (O38)."""
    if len(pubblico_giro.parole_private()) < pubblico_giro.MINIMO_PAROLE:
        raise NonPronto(f"qui manca l'elenco delle parole private ({pubblico_giro.FILE_PAROLE}): lancia questa riga sul Mac")
    valori = scanner.valori_del_mac(pubblico_giro.PRIVATO)
    chiavi = {valore for valore, categoria in valori.items() if categoria == "valore-del-env"}
    portate, sale = {valore for valore in chiavi if _si_puo_portare(valore)}, secrets.token_bytes(32)
    fagotto = {"quando": int(time.time()), "casa": pubblico_giro.CASA_UTENTE, "aiutante": numero,
               "dati": sorted(valore for valore, categoria in valori.items() if categoria == "dato-del-mac"),
               "elenchi": {nome: pubblico_giro.leggi(nome) for nome in ELENCHI},
               "sale": sale.hex(), "impronte": sorted(f"{len(valore)}:{_impronta(sale, valore)}" for valore in portate)}
    print(f"Chiavi del Mac: {len(portate)} viaggiano come impronta, {len(chiavi) - len(portate)} troppo corte restano solo sul Mac.",
          file=sys.stderr)
    return _apri(json.dumps(fagotto))


def prepara(numero: str, scaricati: Path) -> str:
    """Il fagotto da mandare, con la chiave dell'aiutante appena scaricata."""
    return json.dumps(fagotto_del_mac(numero) | {"chiave": _chiave_scaricata(scaricati)}, ensure_ascii=False)


def ricevi(testo: str, cartella: Path, chiedi=requests.request) -> None:
    """Sulla macchina: prova l'aiutante e, solo se va bene, salva tutto."""
    if not testo.strip():
        raise NonPronto("dal Mac non è arrivato niente: leggi che cosa dice la riga sopra")
    fagotto = _apri(testo)
    chiave = str(fagotto.pop("chiave", ""))
    Aiutante(fagotto["aiutante"], chiave, chiedi).prova()
    _scrivi_chiuso(cartella / FAGOTTO, json.dumps(fagotto, ensure_ascii=False))
    for nome, elenco in fagotto["elenchi"].items():
        _scrivi_chiuso(cartella / nome, elenco + "\n")
    _scrivi_chiuso(cartella / CHIAVE, chiave)
    (cartella / SPENTO).unlink(missing_ok=True)


# --- le impronte delle chiavi vere --------------------------------------------------------------------------------

def _si_puo_portare(valore: str) -> bool:
    """Solo i valori lunghi e mescolati: da un'impronta non si torna indietro. Gli altri si potrebbero indovinare."""
    return (len(valore) >= MINIMO_IMPRONTA and not re.search(r"\s", valore) and len(set(valore)) >= 8
            and any(c.isdigit() for c in valore) and any(c.isalpha() for c in valore))


def _impronta(sale: bytes, pezzo: str) -> str:
    return hashlib.blake2b(pezzo.encode("utf-8", "replace"), key=sale, digest_size=16).hexdigest()


def con_una_chiave_vera(file: Iterable[tuple[str, bytes]], fagotto: dict) -> str | None:
    """Il primo file che contiene una chiave vera del Mac (anche dentro un archivio), o None. Mai il valore."""
    sale = bytes.fromhex(fagotto["sale"])
    per_misura: dict[int, set[str]] = {}
    for voce in fagotto["impronte"]:
        misura, impronta = voce.split(":")
        per_misura.setdefault(int(misura), set()).add(impronta)
    visti: set[str] = set()
    for nome, dati in file:
        for _, pezzo, _ in scanner.contenuti(nome, dati):
            for parola in set(re.findall(rf"\S{{{MINIMO_IMPRONTA},}}", f"{nome}\n{pezzo.decode('utf-8', 'replace')}")) - visti:
                visti.add(parola)
                for misura, impronte in per_misura.items():
                    if any(_impronta(sale, parola[i:i + misura]) in impronte for i in range(len(parola) - misura + 1)):
                        return nome
    return None


def _del_progetto(*parole: str) -> bytes:
    r = workspace.lancia_git(Path(pubblico_giro.PRIVATO), *parole, timeout=120)
    if r.returncode:
        raise NonPronto("non riesco a leggere i file di questo lavoro: non mando niente")
    return r.stdout


def file_cambiati(albero: str, main: str = "origin/main") -> Iterator[tuple[str, bytes]]:
    """I file dell'albero diversi da main: quelli di main sono già passati dal Mac."""
    for nome in filter(None, _del_progetto("diff", "--name-only", "--no-renames", "--diff-filter=d", "-z", main, albero).split(b"\0")):
        yield os.fsdecode(nome), _del_progetto("cat-file", "blob", f"{albero}:{os.fsdecode(nome)}")


# --- il main della copia è indietro (O23) -------------------------------------------------------------------------

def _righe_nuove(main: str, albero: str) -> dict[str, set[int]]:
    diff = _del_progetto(*riferimento_git.diff_testo("-U0", main, albero))
    return copertura_righe_nuove.righe_nuove(diff.decode("utf-8", "replace"))


def _tetto(dove: str) -> float:
    """Quanti errori di tipo sono ammessi in quel punto; senza il foglio non c'è un limite."""
    if not _del_progetto("ls-tree", "--name-only", dove, "--", TETTO_DEI_TIPI):
        return float("inf")
    return int(_del_progetto("cat-file", "blob", f"{dove}:{TETTO_DEI_TIPI}"))


def _rifatto_qui(main: str) -> str:
    """L'albero che uscirebbe da qui per quel main vero: deve essere quello che il Mac ha messo nella copia."""
    with tempfile.TemporaryDirectory(prefix="pubblico-rifatto-") as tmp:
        dove = Path(tmp, "albero")
        dove.mkdir()
        Path(tmp, "main.tar").write_bytes(_del_progetto("archive", main))
        subprocess.run(["tar", "-xf", str(Path(tmp, "main.tar")), "-C", str(dove)], check=True, timeout=120)
        pubblico_giro.anonimizza(str(dove))
        for parole in (("init", "-q"), ("add", "-A", "-f"), ("write-tree",)):
            r = workspace.lancia_git(dove, *parole, timeout=120)
            if r.returncode:
                raise NonPronto("non riesco a rifare qui il main della copia: non mando niente")
        return r.stdout.decode().strip()


def perche_non_so(salvataggio: str, albero: str, fagotto: dict) -> str | None:
    """Prima di mandare: None se il confronto con il main vecchio della copia è severo almeno quanto quello con il main vero.

    GitHub e Sonar guardano le righe nuove rispetto al main della copia. Se è vecchio contano anche quelle già promosse:
    di più, quindi va bene. Non va bene se una riga nuova di questo lavoro lì sembra vecchia: nessuno la guarderebbe.
    E il main può essere diverso anche perché qui l'elenco delle parole private è vecchio: allora non deve uscire niente."""
    copiato, _, firma = salvataggio.strip().partition(" ")
    trovato = MAIN_DEL_MAC.fullmatch(firma)
    try:
        vecchio = _del_progetto("rev-parse", "--verify", f"{trovato[1]}^{{commit}}").decode().strip() if trovato else ""
        _del_progetto("merge-base", "--is-ancestor", vecchio, "origin/main")
    except NonPronto:
        return "non riconosco a quale main vero è fermo"
    if _rifatto_qui(vecchio) != copiato:
        return "gli stessi file qui escono diversi da come li ha mandati il Mac: forse l'elenco delle parole private di questa macchina è vecchio"
    if dove := con_una_chiave_vera(file_cambiati(albero, vecchio), fagotto):
        return f"in «{dove}» c'è una chiave vera del Mac"
    if _del_progetto("diff", "--name-only", vecchio, albero, "--", ".github/workflows"):
        return "nel frattempo sono cambiati i controlli di GitHub, che può mandare solo il Mac"
    viste = _righe_nuove(vecchio, albero)
    if nascoste := sorted(nome for nome, righe in _righe_nuove("origin/main", albero).items() if not righe <= viste.get(nome, set())):
        return f"alcune righe nuove di questo lavoro lì sembrano vecchie e nessuno le guarderebbe ({', '.join(nascoste[:3])})"
    if min(_tetto(vecchio), _tetto(albero)) > _tetto("origin/main"):
        return "lì sono ammessi più errori di tipo che nel main vero"
    return None


def righe_annacquate(commit: str, numero: int) -> tuple[int, str] | None:
    """Dopo un verde: None se vale anche per il main vero, altrimenti la risposta da dare al suo posto.

    Copertura e righe ripetute sono percentuali. Con il main vecchio dentro ci sono anche le righe già promosse, che le
    abbassano o le alzano: le righe senza prova di questo lavoro ci si possono perdere. Vale solo se non ce n'è nessuna.
    Il rosso invece non cambia: le righe già promosse sono passate dallo stesso controllo, contro lo stesso main."""
    from tools import controlli_pubblici, sonar_copertura  # qui dentro: evita cicli di import
    metriche = ",".join(nome for conto in CONTI_DI_SONAR for nome in conto[:2])
    try:
        token = controlli_pubblici._token_sonar()
        if controlli_pubblici.pr_sonar(token, commit, numero=numero) is None:
            return IN_ATTESA, "CI verde, ma Sonar non ha ancora l'analisi di questo commit"
        dati = sonar_copertura._chiedi(token, "measures/component", component=controlli_pubblici.PROGETTO, metricKeys=metriche, pullRequest=numero)
        misure = {}
        for misura in dati["component"]["measures"]:
            periodo = misura.get("period") or (misura.get("periods") or [misura])[0]
            misure[misura["metric"]] = float(misura.get("value") or periodo["value"])
    except (sonar_copertura.CoperturaNonLetta, LookupError, TypeError, ValueError, AttributeError):
        return NON_SO, _non_so("Sonar non risponde come mi aspetto")
    if not {"new_lines", "new_lines_to_cover"} <= misure.keys():  # le scelte no: chi misura la copertura qui non le conta
        return NON_SO, _non_so("Sonar non dice quante righe nuove ha guardato")
    for male, tutte, nome in CONTI_DI_SONAR:
        if misure.get(male, misure.get(tutte, 0)):
            return NON_SO, _non_so(f"Sonar vede {nome}, e non si capisce se sono di questo lavoro")
    return None


def _non_so(motivo: str) -> str:
    return f"non so dire se va bene: il main della copia pubblica non è quello di adesso, lo aggiorna solo il Mac, e {motivo}. Riprova quando il Mac è acceso"


# --- il giro ------------------------------------------------------------------------------------------------------

class Portiere:
    """Lancia i comandi del portiere. Il permesso va solo a quelli che parlano con la copia pubblica."""

    def __init__(self, permesso: str, lancia, segna):
        self.permesso, self.lancia, self.segna = permesso, lancia, segna
        self.superato = False  # un altro computer ha mandato lo stesso ramo un attimo prima
        self.indietro = False  # il main della copia è indietro: un verde va riguardato (O23)

    def _con_il_permesso(self, env: dict | None) -> dict:
        """GitHub usa questo permesso e non la chiave di sola lettura già salvata sulla macchina."""
        base = dict(os.environ if env is None else env)
        gia = int(base.get("GIT_CONFIG_COUNT") or 0)  # le impostazioni che ci sono già restano
        for numero, valore in enumerate(("", "!gh auth git-credential"), start=gia):  # il primo, vuoto, toglie quelle salvate
            base |= {f"GIT_CONFIG_KEY_{numero}": "credential.https://github.com.helper", f"GIT_CONFIG_VALUE_{numero}": valore}
        return base | {"GH_TOKEN": self.permesso, "GIT_CONFIG_COUNT": str(gia + 2)}

    def __call__(self, comando: list[str], cwd=None, env=None) -> str:
        repo = pubblico_giro.REPO
        if comando[:2] == ["git", "push"]:
            return self._manda(comando, cwd, env)
        copia = comando[:2] == ["git", "clone"] or (
            comando[0] == "gh" and any(parola == repo or parola.startswith(f"repos/{repo}/") for parola in comando))
        return self._lancia(comando, cwd, self._con_il_permesso(env) if copia else env)

    def _lancia(self, comando: list[str], cwd, env) -> str:
        try:
            return self.lancia(comando, cwd=cwd, env=env)
        except RuntimeError as errore:
            raise RuntimeError(str(errore).replace(self.permesso, "…")) from None

    def _manda(self, comando: list[str], cwd, env) -> str:
        if comando[-1] == "HEAD:main":  # HEAD è il main nuovo appena preparato e resta qui: quello vero della copia è il suo genitore
            raise MainIndietro(workspace.lancia_git(Path(cwd), "log", "-1", "--format=%T %s", "HEAD~1", timeout=120).stdout.decode("utf-8", "replace"))
        buono = INVIO_BUONO.fullmatch(comando[-1])
        if not buono:
            raise RuntimeError("da Oracle si scrive solo nei rami di prova della copia pubblica (casa/…)")
        self.segna(buono[2], buono[1], False)  # prima di partire: così l'allarme non scambia la nostra scrittura per un'altra
        try:
            uscita = self._lancia(comando, cwd, self._con_il_permesso(env))
        except RuntimeError as errore:
            if "workflow" in str(errore):
                raise RuntimeError("questo lavoro cambia i controlli di GitHub: il suo giro lo può fare solo il Mac") from None
            self.superato = bool(re.search(r"rejected|fetch first|non-fast-forward|cannot lock ref", str(errore)))
            raise
        self.segna(buono[2], buono[1], True)
        return uscita

    def giro_di_main(self, giro, albero: str, fagotto: dict) -> int:
        """Il primo passo del portiere, che porta avanti il main della copia. Da qui non si scrive: si guarda se si può farne a meno."""
        try:
            return giro()
        except MainIndietro as trovato:
            if motivo := perche_non_so(str(trovato), albero, fagotto):
                raise RuntimeError(_non_so(motivo)) from None
        self.indietro = True
        print("il main della copia pubblica è indietro: non lo tocco e vado avanti con il lavoro")
        return 0

    def risposta(self, rispondi, codice: int, ultima: str, commit: str = "", pr: int = 0) -> int:
        """L'ultima parola del portiere. Un verde contro un main vecchio passa solo se vale anche per quello vero."""
        if self.indietro and codice == 0:
            codice, ultima = righe_annacquate(commit, pr) or (codice, ultima)
        return rispondi(codice, ultima, commit, pr)


@contextlib.contextmanager
def _come_il_mac(fagotto: dict, portiere: Portiere, albero: str) -> Iterator[None]:
    """Per la durata del giro il portiere lavora con gli elenchi e i nomi del Mac: la copia esce uguale, file per file.

    Di diverso c'è solo il main della copia: qui non si scrive mai (O23)."""
    qui = scanner.valori_del_mac
    dati = dict.fromkeys(fagotto["dati"], "dato-del-mac")
    prima = pubblico_giro.esegui, pubblico_giro.CASA_UTENTE
    giro, rispondi = pubblico_giro.giro, pubblico_giro.rispondi
    pubblico_giro.esegui, pubblico_giro.CASA_UTENTE = portiere, fagotto["casa"]
    pubblico_giro.giro = lambda: portiere.giro_di_main(giro, albero, fagotto)
    pubblico_giro.rispondi = lambda *voci: portiere.risposta(rispondi, *voci)
    scanner.valori_del_mac = lambda privato: qui(privato) | dati
    try:
        yield
    finally:
        pubblico_giro.esegui, pubblico_giro.CASA_UTENTE = prima
        pubblico_giro.giro, pubblico_giro.rispondi = giro, rispondi
        scanner.valori_del_mac = qui


def macchina_rossa(stato_macchina: Path) -> str | None:
    """Il controllo di ogni 10 minuti (tools/allinea_copia.py) deve girare ed essere verde: se no da qui non parte niente."""
    try:
        visto = json.loads(stato_macchina.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        visto = {}
    if time.time() - (visto.get("giro") or 0) > FERMO:
        return "il controllo di ogni 10 minuti non gira"
    if visto.get("accesi"):
        return "la casa è accesa in due posti"
    if visto.get("chiavi"):
        return "c'è una chiave in mezzo ai file della casa"
    return visto.get("problema") if visto.get("tipo") != "rete" else None


def candidata(argv: list[str], cartella: Path) -> int:
    """Come `pubblico_giro --candidata`, con le stesse risposte. Uscite: 0 verde, 1 rosso o errore, 2 bloccato, 3 in corso."""
    ramo = pubblico_giro.dopo(argv, "--ramo") or ""
    if not re.fullmatch(r"casa/[A-Za-z0-9][A-Za-z0-9._-]*", ramo) or pubblico_giro.PROMOZIONE in argv:
        raise NonPronto("da Oracle si mandano solo i lavori (rami casa/…): main e sviluppo della copia sono del Mac")
    albero = pubblico_giro.dopo(argv, "--candidata") or ""
    if not re.fullmatch(r"[0-9a-f]{40,64}", albero):
        raise NonPronto("albero non valido")
    if rosso := macchina_rossa(sistema.cartella_registri() / MACCHINA):
        raise NonPronto(f"questa macchina non è a posto: {rosso}")
    fagotto, aiutante = leggi_fagotto(cartella), Aiutante.dal_foglio(cartella)
    if guaio := sorveglia(cartella, aiutante):
        raise NonPronto(guaio)
    if dove := con_una_chiave_vera(file_cambiati(albero), fagotto):
        print(f"NON inviato: in «{dove}» c'è una chiave vera del Mac")
        return 2
    with aiutante.permesso() as permesso:
        portiere = Portiere(permesso, pubblico_giro.esegui, lambda *voce: _segna(cartella, *voce))
        with _come_il_mac(fagotto, portiere, albero):
            codice = pubblico_giro.main(argv)
    if codice and portiere.superato:
        print("un altro computer ha appena mandato lo stesso ramo: leggo il suo giro al prossimo tentativo")
        return IN_ATTESA
    return codice


# --- riga di comando ----------------------------------------------------------------------------------------------

def stato(cartella: Path) -> list[str]:
    righe = []
    try:
        Aiutante.dal_foglio(cartella).prova()
        righe.append("Aiutante: c'è e funziona. Scrive solo nei rami di prova della copia pubblica.")
        righe.append(f"Allarme: {sorveglia(cartella) or 'acceso, ogni scrittura è nostra'}.")
    except NonPronto as errore:
        righe.append(f"Aiutante: {errore}.")
    try:
        quando = time.strftime("%d/%m/%Y", time.localtime(leggi_fagotto(cartella)["quando"]))
        righe.append(f"Parole private del Mac: ci sono, del {quando}.")
    except NonPronto as errore:
        righe.append(f"Parole private del Mac: {errore}.")
    return righe


def togli(cartella: Path) -> list[str]:
    """Toglie la chiave e il fagotto. Dice che cosa ha tolto. Il registro resta: serve all'allarme se si rimette la chiave."""
    tolti = [nome for nome in (CHIAVE, FAGOTTO, *ELENCHI) if (cartella / nome).is_file()]
    for nome in tolti:
        (cartella / nome).unlink()
    return tolti


def _prepara_dal_mac() -> None:
    if sys.stdout.isatty():
        raise NonPronto("questa riga stampa una chiave: va collegata a «ricevi» sulla macchina, mai lanciata da sola")
    print("Numero dell'aiutante (App ID, in cima alla sua pagina): ", end="", file=sys.stderr, flush=True)
    fagotto = prepara(sys.stdin.readline().strip(), Path.home() / "Downloads")
    chiudi_i_rami()
    print(fagotto)


def _azione(argv: list[str], cartella: Path) -> int:
    azione = argv[0] if len(argv) == 1 else ""
    if azione in ("ricevi", "togli") and sistema.nome() != "linux":
        raise NonPronto("questa riga va lanciata sulla macchina Oracle, non qui")
    if azione == "prepara":
        _prepara_dal_mac()
    elif azione == "ricevi":
        ricevi(sys.stdin.read(), cartella)
        print("TUTTO BENE: l'aiutante è pronto e scrive solo nei rami di prova. Adesso butta il file .pem dagli Scaricati.")
    elif azione == "stato":
        print("\n".join(stato(cartella)))
    elif azione == "sorveglia":
        guaio = sorveglia(cartella)
        print(f"ALLARME: {guaio}." if guaio else "Tutto bene: ogni scrittura è nostra.")
        return 1 if guaio else 0
    elif azione == "togli":
        print("TOLTO: " + (", ".join(togli(cartella)) or "non c'era niente") + ".")
        print(f"Adesso cancella l'aiutante anche su GitHub: {PAGINA_AIUTANTI}")
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None, cartella: Path | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cartella = cartella or _cartella()
    try:
        return candidata(argv, cartella) if "--candidata" in argv else _azione(argv, cartella)
    except NonPronto as errore:
        # quello che «prepara» scrive va alla macchina: il suo errore deve restare davanti agli occhi
        print(f"NON FATTO: {errore}.", file=sys.stderr if argv[:1] == ["prepara"] else sys.stdout)
        return 1


if __name__ == "__main__":
    sys.exit(main())
