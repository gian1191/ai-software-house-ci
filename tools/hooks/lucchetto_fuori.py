"""G57b: il lucchetto dei rami acceso da una copia FUORI dai file del progetto. Qui si guarda se è a posto.

Il lucchetto (tools/git-hooks/pre-push) è un file del progetto: se il progetto torna a una versione vecchia, o perde una
cartella, cambia o sparisce anche lui. Perciò git lo accende da una copia nella sua cartella (.git/hooks/casa), che i
comandi sul progetto non toccano e che vale per tutte le cartelle di lavoro. La mette `sh tools/install_git_hooks.sh fuori`
(Titolare dal Terminale), la aggiorna la casa dopo una promozione e solo se Titolare ha scelto «da-sola».

Finché la copia non è mai stata messa (il cloud, un computer nuovo) vale tutto come prima. Da quando c'è, se manca, è
spenta, è diversa o è più vecchia di quella di main, `main_protetto` non fa partire nessun invio.
Limiti: `main` è quello che questo computer conosce (l'ultimo scaricato), e chi cancella insieme la copia e la riga che
la accende torna a «mai messa»: per questo `main_protetto` ferma i comandi che toccano la cartella dei ganci di git.
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

GANCIO = "tools/git-hooks/pre-push"
CASA = os.path.join("hooks", "casa")
RIGA = "hooks/casa/impostazioni"  # la riga «include» che accende la copia, come la scrive tools/install_git_hooks.sh
FRASI = {
    "manca": "non c'è più",
    "spento": "c'è ma è spento",
    "cambiato": "non è quello giusto",
    "vecchio": "è più vecchio di quello di main",
    "non si sa": "non si riesce a confrontare con quello di main",
}


def _tipo(cwd, cartella_git):
    """Che cosa non va nella copia fuori: una chiave di FRASI, oppure None se è a posto o se non è mai stata messa."""
    casa = os.path.join(cartella_git, CASA)
    copia = os.path.join(casa, "pre-push")
    righe = comune.git(cwd, "config", "--file", os.path.join(cartella_git, "config"), "--get-all", "include.path")
    acceso = comune.git(cwd, "config", "--get", "core.hooksPath")
    if not os.path.lexists(casa) and RIGA not in righe.splitlines() and not acceso.rstrip("/").endswith("hooks/casa"):
        return None
    # un collegamento può portare di nuovo dentro il progetto; un file che non si può eseguire git lo salta e basta
    if os.path.islink(casa) or os.path.islink(copia) or not os.access(copia, os.X_OK):
        return "manca"
    if acceso != casa:
        return "spento"
    impronta = comune.git(cwd, "hash-object", "--no-filters", copia)
    buona = comune.git(cwd, "rev-parse", "--verify", f"origin/main:{GANCIO}")
    if not impronta or not buona:
        return "non si sa"
    if impronta == buona:
        return None
    storia = comune.git(cwd, "log", "--format=", "--raw", "--no-abbrev", "origin/main", "--", GANCIO)
    return "vecchio" if impronta in storia.split() else "cambiato"


def guasto(cwd):
    """(tipo, frase) se la copia fuori non è a posto, altrimenti None."""
    cartella_git = comune.git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    tipo = _tipo(cwd, os.path.realpath(cartella_git)) if cartella_git else None
    if tipo is None:
        return None
    return tipo, (f"Il lucchetto dei rami principali, nella sua copia fuori dai file del progetto, {FRASI[tipo]}: per "
                  "sicurezza da qui non parte nessun invio (si ferma ogni comando con la parola «push»). Una sessione non può rimetterlo: dillo a Titolare, che lancia "
                  f"questa riga nel Terminale: cd '{os.path.dirname(os.path.realpath(cartella_git))}' && "
                  "sh tools/install_git_hooks.sh fuori")


def passo(cwd, applica=False, esegui=subprocess.run):
    """Il giro di pulizia della casa: dopo una promozione aggiorna la copia vecchia, se Titolare ha scelto «da-sola».

    Una copia che manca, è spenta o è cambiata non la rimette nessuno da solo: qualcosa l'ha toccata, e si dice."""
    trovato = guasto(cwd)
    if trovato is None:
        return []
    tipo, frase = trovato
    if tipo != "vecchio" or comune.git(cwd, "config", "--get", "casa.lucchetto") != "da-sola":
        return [f"Lascio il lucchetto dei rami com'è. {frase}"]
    if not applica:
        return ["Aggiornerei la copia del lucchetto dei rami fuori dai file del progetto."]
    esito = esegui(["sh", "tools/install_git_hooks.sh", "fuori"], cwd=cwd, capture_output=True, text=True, timeout=120)
    return [(esito.stdout + esito.stderr).strip()]


if __name__ == "__main__":  # `session_sync.sh start` lo chiede per la sua cartella: una riga se non va, altrimenti niente
    print((guasto(sys.argv[1]) or ("", ""))[1])
