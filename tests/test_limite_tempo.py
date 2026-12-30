import contextlib
import os
import subprocess
import sys
import tempfile
import threading
import time
import signal
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import limite_tempo


def _esiste(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return not _zombie(pid)


def _zombie(pid: int) -> bool:
    # Su Linux un processo ucciso resta «zombie» (stato Z) finché qualcuno non lo raccoglie.
    # In alcuni container il processo 1 non raccoglie gli orfani: lì lo zombie resta per sempre,
    # ma è già spento. Sul Mac /proc non c'è: si guarda solo os.kill.
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            riga = f.read()
    except OSError:
        return False
    # Il nome del processo sta fra parentesi e può contenere spazi: lo stato viene dopo l'ultima «)».
    dopo = riga.rpartition(")")[2].split()
    # Se è finito solo il primo filo (18° campo: quanti fili restano) il programma lavora ancora.
    return bool(dopo) and dopo[0] == "Z" and dopo[17] in ("0", "1")


def _senza_dubbi():
    # K99: allo scadere un orfano nato durante il lavoro è un dubbio (codice 125). Dove la prova guarda altro, il
    # dubbio si spegne (ha prove sue, sotto). G92: le prove più vecchie non ne hanno più bisogno.
    return mock.patch.object(limite_tempo, "_orfani_nuovi", return_value=[])


@contextlib.contextmanager
def _conta_solo_i_gruppi(gruppi: set[int]):
    """Fra gli orfani nuovi contano solo quelli dei gruppi indicati, accesi dalla prova.

    Sul Mac nascono di continuo altri programmi senza padre (per esempio quelli che accende Chrome). Sono un dubbio
    giusto, ma qui non c'entrano. Chi non ha un gruppo nell'elenco si conta lo stesso."""
    leggi, orfani, ultimo = limite_tempo._processi, limite_tempo._orfani_nuovi, {}

    def processi():
        elenco = leggi()
        ultimo["gruppi"] = elenco.gruppi
        return elenco

    def dei_gruppi(prima):
        return [n for n in orfani(prima) if ultimo["gruppi"].get(n) in {None, *gruppi}]

    with mock.patch.object(limite_tempo, "_processi", side_effect=processi), \
            mock.patch.object(limite_tempo, "_orfani_nuovi", side_effect=dei_gruppi):
        yield


def _aspetta_che_nasca(file_pid: str) -> int:
    """Il numero che il pezzo da guardare scrive quando è partito; 0 se dopo 30 secondi non l'ha ancora scritto."""
    for _ in range(300):
        if os.path.exists(file_pid) and (numero := Path(file_pid).read_text()):
            return int(numero)
        time.sleep(0.1)
    return 0


@contextlib.contextmanager
def _conta_solo_il_lavoro(file_pid: str | None = None):
    """Contano solo i pezzi del lavoro: il suo gruppo e quello del figlio che scrive il suo numero in `file_pid`.

    Il tempo del lavoro parte quando quel figlio è nato: se il computer è carico ci mette di più.
    L'ora della nascita finisce nell'elenco che restituisce: serve a chi misura quanto ci mette a spegnerlo."""
    gruppi, aspetta, nato = set(), limite_tempo._aspetta, []

    def segna(p, secondi, noti):
        gruppi.add(p.pid)
        if file_pid:
            gruppi.add(_aspetta_che_nasca(file_pid))
        nato.append(time.monotonic())
        return aspetta(p, secondi, noti)

    with mock.patch.object(limite_tempo, "_aspetta", side_effect=segna), _conta_solo_i_gruppi(gruppi):
        yield nato


class LimiteTempoTest(unittest.TestCase):
    def test_finisce_subito(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "pass"], 20), 0)

    def test_codice_di_uscita(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "raise SystemExit(3)"], 20), 3)

    def test_il_comando_parte_in_una_sessione_sua(self):
        # G92d: `_gruppi_di_prima` e `_scegli` si fidano di questo. Lo dice il comando stesso, poi finisce da solo:
        # nessun tempo da rispettare, e gli altri programmi accesi non contano.
        chi_sono = "import os,sys; open(sys.argv[1],'w').write(f'{os.getpid()} {os.getsid(0)}')"
        with tempfile.TemporaryDirectory() as cartella:
            risposta = Path(cartella) / "risposta"
            codice = limite_tempo.esegui_con_limite([sys.executable, "-c", chi_sono, str(risposta)], 60,
                                                   env=dict(os.environ))
            self.assertEqual(codice, 0)
            numero, sessione = risposta.read_text().split()
        self.assertEqual(sessione, numero, "il comando sta nella sessione di chi lo ha lanciato")

    def test_scaduto(self):
        inizio = time.time()
        with _conta_solo_il_lavoro():
            codice = limite_tempo.esegui_con_limite(["sleep", "30"], 1)
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
        self.assertLess(time.time() - inizio, 15)

    def test_ferma_anche_il_figlio(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            codice_figlio = (
                "import subprocess,sys;"
                "f=subprocess.Popen(['sleep','30']);"
                f"open({file_pid!r},'w').write(str(f.pid));"
                "f.wait()"
            )
            with _conta_solo_il_lavoro(file_pid):
                codice = limite_tempo.esegui_con_limite([sys.executable, "-c", codice_figlio], 2)
            self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
            with open(file_pid, encoding="utf-8") as f:
                pid = int(f.read())
            for _ in range(20):
                if not _esiste(pid):
                    break
                time.sleep(0.2)
            self.assertFalse(_esiste(pid))


# K55: un figlio che si stacca dal gruppo (fork + setsid) non resta acceso dopo il tempo massimo.
CODICE_STACCATO = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    os.setsid()\n"
    "    open(sys.argv[1],'w').write(str(os.getpid()))\n"
    "    time.sleep(30)\n"
    "    os._exit(0)\n"
    "time.sleep(30)\n"
)


def _leggi_numero(percorso: str) -> int:
    for _ in range(50):
        if os.path.exists(percorso) and open(percorso, encoding="utf-8").read().strip():
            return int(open(percorso, encoding="utf-8").read())
        time.sleep(0.1)
    raise AssertionError("il figlio non ha scritto il suo numero")


@serve_fuori_dal_recinto("ps")
class FiglioStaccatoTest(unittest.TestCase):
    def test_figlio_staccato_non_resta_acceso(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            with _conta_solo_il_lavoro(file_pid) as nato:
                codice = limite_tempo.esegui_con_limite([sys.executable, "-c", CODICE_STACCATO, file_pid], 1)
            fine = time.monotonic()
            pid = _leggi_numero(file_pid)
            vivo = _esiste(pid)
            if vivo:  # non lasciarlo acceso nemmeno se la prova è rossa
                os.kill(pid, signal.SIGKILL)
            self.assertFalse(vivo, "il figlio staccato è ancora acceso")
            self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
            self.assertLess(fine - nato[0], 8)  # G92f: si conta da quando il pezzo è nato, non da prima

    def test_figlio_staccato_trovato_anche_solo_col_segno(self):
        # Senza l'elenco preso allo scadere resta il segno nell'ambiente, che il figlio eredita.
        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.object(limite_tempo, "_discendenti", side_effect=OSError("niente elenco")):
            file_pid = os.path.join(cartella, "pid")
            with _conta_solo_il_lavoro(file_pid):
                codice = limite_tempo.esegui_con_limite([sys.executable, "-c", CODICE_STACCATO, file_pid], 1)
            pid = _leggi_numero(file_pid)
            vivo = _esiste(pid)
            if vivo:
                os.kill(pid, signal.SIGKILL)
            self.assertFalse(vivo)
            self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)


class RestaAccesoTest(unittest.TestCase):
    """Cosa succede quando un processo non si lascia fermare, o non si riesce a controllare."""

    def _scade(self, **finti):
        with mock.patch.object(limite_tempo.subprocess, "Popen") as popen, \
                mock.patch.object(limite_tempo.os, "getpgid", return_value=7), \
                mock.patch.object(limite_tempo.os, "killpg"), \
                mock.patch.object(limite_tempo, "_processi", return_value={}), \
                mock.patch.object(limite_tempo, "_aspetta", side_effect=subprocess.TimeoutExpired("x", 1)), \
                mock.patch("sys.stderr") as errore:
            popen.return_value.pid = 4242
            popen.return_value.wait.return_value = 0
            with mock.patch.object(limite_tempo, "_ferma_rimasti", **finti):
                codice = limite_tempo.esegui_con_limite(["x"], 1)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        return codice, scritto, popen

    def test_resta_acceso_un_processo(self):
        codice, scritto, _ = self._scade(return_value=[555, 556])
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertNotEqual(codice, limite_tempo.CODICE_SCADUTO)
        self.assertIn("resta acceso un processo: 555, 556", scritto)

    def test_non_riesco_a_controllare_e_rosso(self):
        codice, scritto, _ = self._scade(side_effect=OSError("ps rotto"))
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertIn("non riesco a controllare", scritto)

    def test_chi_non_ascolta_la_richiesta_gentile_viene_spento_a_forza(self):
        p = mock.Mock(pid=4242)
        p.wait.side_effect = [subprocess.TimeoutExpired("x", 10), -9]
        with mock.patch.object(limite_tempo.os, "getpgid", return_value=7), \
                mock.patch.object(limite_tempo.os, "killpg") as killpg, \
                mock.patch.object(limite_tempo, "_processi", return_value={}), \
                mock.patch.object(limite_tempo, "_ferma_rimasti", return_value=[]), \
                mock.patch.object(limite_tempo, "_dubbi", return_value={}), mock.patch("sys.stderr"):
            self.assertEqual(limite_tempo._scaduto(p, 1, "s", {}, {}), limite_tempo.CODICE_SCADUTO)
        self.assertEqual([c.args for c in killpg.call_args_list], [(7, signal.SIGTERM), (7, signal.SIGKILL)])
        self.assertEqual(p.wait.call_count, 2)

    def test_un_dubbio_sui_nati_durante_il_lavoro_e_rosso(self):  # S22: senza programmi veri, gira anche nel recinto
        with mock.patch.object(limite_tempo, "_dubbi", return_value={77: "sleep"}):
            codice, scritto, _ = self._scade(return_value=[])
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertIn("nati durante il lavoro e senza padre 77 (77 = sleep)", scritto)

    def test_segno_nell_ambiente_del_comando(self):
        _, _, popen = self._scade(return_value=[])
        ambiente = popen.call_args.kwargs["env"]
        self.assertRegex(ambiente[limite_tempo.NOME_SEGNO], r"^[0-9a-f]{32}$")

    def test_ambiente_dato_resta_com_e_piu_il_segno(self):
        with mock.patch.object(limite_tempo.subprocess, "Popen") as popen, \
                mock.patch.object(limite_tempo, "_processi", return_value={}):
            popen.return_value.wait.return_value = 0
            limite_tempo.esegui_con_limite(["x"], 1, env={"PATH": "/bin"})
        self.assertEqual(set(popen.call_args.kwargs["env"]), {"PATH", limite_tempo.NOME_SEGNO})


def _stato(stato="S", fili="1", nascita="100"):
    """Il pezzo di /proc/<numero>/stat dopo il nome: padre 1, gruppo 9, sessione 5, fili (18°) e nascita (20°)."""
    return " ".join([stato, "1", "9", "5", *["0"] * 13, fili, "0", nascita])


def _finto_processo(radice, numero, stato, ambiente=None) -> Path:
    cartella = Path(radice) / str(numero)
    cartella.mkdir(parents=True)
    (cartella / "stat").write_text(f"{numero} (x) {stato}")
    (cartella / "cmdline").write_bytes(b"x\0")
    if ambiente is not None:
        (cartella / "environ").write_bytes(ambiente)
    return cartella


class ElenchiProcessiTest(unittest.TestCase):
    def test_elenco_ps(self):
        uscita = "  10     1 /bin/sh -c x A=1\n  11    10 sleep 30 ASH_LIMITE_TEMPO_SEGNO=abc\n  12 1\nrotta\n"
        with mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = uscita
            processi = limite_tempo._elenco_ps()
        self.assertEqual(processi, {10: (1, "/bin/sh -c x A=1"), 11: (10, "sleep 30 ASH_LIMITE_TEMPO_SEGNO=abc"),
                                    12: (1, "")})
        self.assertIn("-E", run.call_args.args[0])

    def test_elenco_ps_con_il_gruppo(self):
        uscita = "  10     1    10 /bin/sh -c 7 A=1\n  11    10    10 sleep 30\n  12     1    12\nPID PPID PGID x\n"
        with mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = uscita
            processi = limite_tempo._elenco_ps()
        self.assertEqual(processi, {10: (1, "/bin/sh -c 7 A=1"), 11: (10, "sleep 30"), 12: (1, "")})
        self.assertEqual(processi.gruppi, {10: 10, 11: 10, 12: 12})
        self.assertIn("pid=,ppid=,pgid=,command=", run.call_args.args[0])

    @serve_fuori_dal_recinto("ps")
    def test_elenco_vero_ha_il_gruppo_di_ogni_processo(self):
        processi = limite_tempo._processi()
        self.assertEqual(set(processi.gruppi), set(processi))
        self.assertEqual(processi.gruppi[os.getpid()], os.getpgid(0))

    def test_elenco_proc(self):
        with tempfile.TemporaryDirectory() as radice:
            radice = Path(radice)
            for numero, stato, comando, ambiente in (
                    ("20", "20 (sh) S 1 20", b"sh\0-c\0", b"A=1\0"),
                    ("21", "21 (a b) c) S 20 20", b"sleep\x0030\0", b"ASH_LIMITE_TEMPO_SEGNO=xyz\0"),
                    ("22", "22 (rotto)", b"x", b"")):
                cartella = radice / numero
                cartella.mkdir()
                (cartella / "stat").write_text(stato)
                (cartella / "cmdline").write_bytes(comando)
                (cartella / "environ").write_bytes(ambiente)
            (radice / "23").mkdir()  # di un altro utente o già finito: niente da leggere
            (radice / "self").mkdir()
            processi = limite_tempo._elenco_proc(radice)
        self.assertEqual(sorted(processi), [20, 21])
        self.assertEqual(processi[21][0], 20)
        self.assertIn("ASH_LIMITE_TEMPO_SEGNO=xyz", processi[21][1])

    def test_leggi_proc_non_scambia_padre_e_gruppo(self):
        # Numeri tutti diversi: vale comunque si lanci la prova, anche quando chi la lancia è capo del suo gruppo.
        with tempfile.TemporaryDirectory() as radice:
            cartella = _finto_processo(radice, 30, "S 1 9 5", ambiente=b"A=1\0")
            self.assertEqual(limite_tempo._leggi_proc(cartella), (1, 9, "x  A=1 "))

    def test_elenco_proc_ricorda_quando_e_nato_ogni_processo(self):
        with tempfile.TemporaryDirectory() as radice:
            _finto_processo(radice, 30, _stato(nascita="4321"), ambiente=b"")
            _finto_processo(radice, 31, "S 1 9 5", ambiente=b"")  # riga corta: la nascita non si sa
            elenco = limite_tempo._elenco_proc(Path(radice))
            self.assertEqual(limite_tempo._nascita(Path(radice) / "32"), "")  # finito nel frattempo
        self.assertEqual((sorted(elenco), elenco.nascite), ([30, 31], {30: "4321", 31: ""}))

    def test_se_e_finito_solo_il_primo_filo_si_legge_da_un_altro(self):
        with tempfile.TemporaryDirectory() as radice:
            cartella = _finto_processo(radice, 30, _stato("Z", fili="3"))  # qui l'ambiente non c'è più
            # Il 30 è il primo filo (certi sistemi rispondono vuoto, senza errore); il 31 finisce proprio adesso.
            for filo, ambiente in ((30, b""), (31, None), (32, b"A=1\0")):
                _finto_processo(cartella / "task", filo, "S 1 9 5", ambiente=ambiente)
            self.assertEqual(limite_tempo._leggi_proc(cartella), (1, 9, "x  A=1 "))
            (cartella / "task" / "32" / "environ").unlink()
            self.assertIsNone(limite_tempo._leggi_proc(cartella))  # finiti tutti mentre si legge
            _finto_processo(radice, 40, _stato("Z", fili="3"))
            self.assertIsNone(limite_tempo._leggi_proc(Path(radice) / "40"))  # sparita anche la cartella dei fili

    def test_chi_non_si_lascia_leggere_resta_nell_elenco_solo_se_e_dell_utente(self):
        io, altro = os.getuid(), os.getuid() + 1
        with tempfile.TemporaryDirectory() as radice, \
                mock.patch.object(Path, "read_bytes", side_effect=PermissionError):
            for numero, utenti in ((30, f"Uid:\t{io}\t{altro}\t{altro}\t{altro}"),
                                   (31, f"Uid:\t{altro}\t{io}\t{io}\t{io}")):
                (_finto_processo(radice, numero, _stato()) / "status").write_text(f"Name:\tx\n{utenti}\nGid:\t{io}\n")
            _finto_processo(radice, 32, _stato())  # finito prima di sapere di chi è
            elenco = limite_tempo._elenco_proc(Path(radice))
        self.assertEqual((elenco, elenco.gruppi), ({30: (1, "")}, {30: 9}))

    def test_elenco_proc_legge_anche_chi_nasce_mentre_si_legge(self):
        nomi = [["20"], ["20", "21"], ["20", "21"]]
        radice = mock.MagicMock()
        radice.iterdir.side_effect = [[Path(n) for n in giro] for giro in nomi]
        radice.__truediv__.side_effect = Path
        with mock.patch.object(limite_tempo, "_leggi_proc", side_effect=lambda c: (1, 9, c.name)) as leggi:
            elenco = limite_tempo._elenco_proc(radice)
        self.assertEqual((elenco, elenco.gruppi), ({20: (1, "20"), 21: (1, "21")}, {20: 9, 21: 9}))
        self.assertEqual(leggi.call_count, 2)  # ognuno una volta sola

    def test_processi_sceglie_la_strada(self):
        with mock.patch.object(limite_tempo, "_elenco_proc", return_value={1: (0, "a")}) as proc, \
                mock.patch.object(limite_tempo, "_elenco_ps", return_value={2: (0, "b")}) as ps, \
                mock.patch.object(limite_tempo, "PROC", mock.Mock(is_dir=lambda: True)) as finta:
            self.assertEqual(limite_tempo._processi("linux"), {1: (0, "a")})
            self.assertEqual(limite_tempo._processi("darwin"), {2: (0, "b")})
        proc.assert_called_once_with(finta)
        ps.assert_called_once_with()

    def test_discendenti(self):
        processi = {1: (0, "init"), 5: (1, "a"), 6: (5, "b"), 7: (6, "c"), 8: (1, "estraneo")}
        self.assertEqual(limite_tempo._discendenti(5, processi), {5: "a", 6: "b", 7: "c"})
        self.assertEqual(limite_tempo._discendenti(99, {99: (99, "giro")}), {99: "giro"})

    def test_rimasti_segno_o_stesso_discendente(self):
        segno = "s1"
        processi = {os.getpid(): (1, f"io {limite_tempo.NOME_SEGNO}=s1"), 30: (1, f"x {limite_tempo.NOME_SEGNO}=s1"),
                    31: (1, "sleep 30 A=1"), 32: (1, "altro programma"), 33: (1, "y")}
        with mock.patch.object(limite_tempo, "_processi", return_value=processi):
            rimasti = limite_tempo._rimasti(segno, {31: "sleep 30 A=1", 32: "sleep 30 A=1", 34: "z"})
        self.assertEqual(rimasti, [30, 31])  # 32 ha preso un numero libero: è un altro, non si tocca
        self.assertFalse(limite_tempo._stesso("x", ""))

    def test_manda_ignora_chi_non_c_e(self):
        with mock.patch.object(limite_tempo.os, "kill", side_effect=[ProcessLookupError, PermissionError, None]) as kill:
            limite_tempo._manda([1, 2, 3], signal.SIGTERM)
        self.assertEqual(kill.call_count, 3)

    def test_ferma_rimasti(self):
        with mock.patch.object(limite_tempo, "_rimasti", return_value=[]) as rimasti, \
                mock.patch.object(limite_tempo, "_manda") as manda:
            self.assertEqual(limite_tempo._ferma_rimasti("s", {}), [])
        rimasti.assert_called_once()
        manda.assert_not_called()

    def test_ferma_rimasti_testardo(self):
        with mock.patch.object(limite_tempo, "_rimasti", return_value=[77]), \
                mock.patch.object(limite_tempo, "_manda") as manda, \
                mock.patch.object(limite_tempo, "SECONDI_DI_GARBO", 0.15), \
                mock.patch.object(limite_tempo.time, "sleep"):
            self.assertEqual(limite_tempo._ferma_rimasti("s", {}), [77])
        self.assertEqual([c.args[1] for c in manda.call_args_list], [signal.SIGTERM, signal.SIGKILL])


# K99: il nipote del giudizio sulla richiesta 949. Il comando accende un figlio che accende un nipote; il nipote si
# stacca (setsid), esce dalla cartella, si svuota l'ambiente (niente segno) e il figlio muore prima dello scadere.
CODICE_NIPOTE = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    if os.fork()==0:\n"
    "        os.setsid()\n"
    "        os.chdir('/')\n"
    "        os.execve(sys.executable, [sys.executable, '-c', sys.argv[3], sys.argv[1]], {})\n"
    "    time.sleep(float(sys.argv[2]))\n"
    "    os._exit(0)\n"
    "time.sleep(30)\n"
)
NIPOTE_DORME = "import os,sys,time\nopen(sys.argv[1],'w').write(str(os.getpid()))\ntime.sleep(30)\n"


def _spegni(pid: int) -> bool:
    """Vero se era ancora acceso; in ogni caso lo spegne, per non lasciarlo acceso anche se la prova è rossa."""
    vivo = _esiste(pid)
    if vivo:
        os.kill(pid, signal.SIGKILL)
    return vivo


@serve_fuori_dal_recinto("ps")
class NipoteStaccatoTest(unittest.TestCase):
    def _lancia(self, cartella, vita_del_padre, secondi=3):
        file_pid = os.path.join(cartella, "pid")
        with mock.patch("sys.stderr") as errore:
            codice = limite_tempo.esegui_con_limite(
                [sys.executable, "-c", CODICE_NIPOTE, file_pid, str(vita_del_padre), NIPOTE_DORME], secondi)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        return codice, _leggi_numero(file_pid), scritto

    def test_nipote_visto_prima_dello_scadere_viene_fermato(self):
        # Il padre vive un secondo: l'elenco preso mentre il comando lavora vede il nipote e lo tiene.
        with tempfile.TemporaryDirectory() as cartella, _senza_dubbi(), \
                mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 0.2):
            codice, pid, _ = self._lancia(cartella, 1.0)
            vivo = _spegni(pid)
        self.assertFalse(vivo, "il nipote staccato è ancora acceso")
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)

    def test_nipote_mai_visto_e_un_dubbio_mai_fermato(self):
        # Il padre muore subito e l'elenco non fa in tempo a vedere il nipote: la casa non scrive «Fermato».
        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 100):
            codice, pid, scritto = self._lancia(cartella, 0)
            vivo = _spegni(pid)
        self.assertTrue(vivo)  # nessuno l'ha visto: non si ferma, perché potrebbe essere di altri
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertNotEqual(codice, limite_tempo.CODICE_SCADUTO)
        self.assertIn("resta acceso un processo", scritto)
        self.assertIn(str(pid), scritto)

    def test_nipote_visto_che_poi_si_toglie_il_segno_e_un_dubbio(self):
        # Giudizio sulla PR 996: il nipote si stacca e tiene il segno per un po' (l'elenco lo vede), il padre
        # muore, poi il nipote si svuota l'ambiente. Non è più riconoscibile e resta acceso: mai «Fermato» (124).
        vero = limite_tempo._orfani_nuovi
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")

            def solo_il_nipote(prima):
                # Sul Mac nascono di continuo processi del sistema senza padre: qui conta solo il nipote.
                nipote = _leggi_numero(file_pid)
                return [n for n in vero(prima) if n == nipote]

            with mock.patch.object(limite_tempo, "_orfani_nuovi", side_effect=solo_il_nipote), \
                    mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 0.2), mock.patch("sys.stderr") as errore:
                codice = limite_tempo.esegui_con_limite(
                    [sys.executable, "-c", CODICE_NIPOTE_TARDIVO, file_pid, "0.6", NIPOTE_DORME], 3)
            pid = _leggi_numero(file_pid)
            vivo = _spegni(pid)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        self.assertTrue(vivo)  # cambiato testo: non si riconosce più, quindi non si ferma
        self.assertNotEqual(codice, limite_tempo.CODICE_SCADUTO)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertIn("resta acceso un processo", scritto)
        self.assertIn(str(pid), scritto)


# Come CODICE_NIPOTE, ma il nipote tiene il segno finché il padre non è morto (e ancora un poco): così l'elenco
# preso mentre il comando lavora lo vede. Solo dopo si svuota l'ambiente.
CODICE_NIPOTE_TARDIVO = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    if os.fork()==0:\n"
    "        os.setsid()\n"
    "        os.chdir('/')\n"
    "        padre = os.getppid()\n"
    "        while os.getppid() == padre:\n"
    "            time.sleep(0.05)\n"
    "        time.sleep(0.5)\n"
    "        os.execve(sys.executable, [sys.executable, '-c', sys.argv[3], sys.argv[1]], {})\n"
    "    time.sleep(float(sys.argv[2]))\n"
    "    os._exit(0)\n"
    "time.sleep(30)\n"
)

# K99: il comando finisce in tempo ma lascia acceso un figlio staccato (con il segno nell'ambiente).
CODICE_LASCIA_ACCESO = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    os.setsid()\n"
    "    open(sys.argv[1],'w').write(str(os.getpid()))\n"
    "    time.sleep(30)\n"
    "    os._exit(0)\n"
)


class FinitoInTempoTest(unittest.TestCase):
    @serve_fuori_dal_recinto("ps")
    def test_pezzo_staccato_dopo_prove_finite_in_tempo_viene_fermato(self):
        with tempfile.TemporaryDirectory() as cartella, mock.patch("sys.stderr") as errore:
            file_pid = os.path.join(cartella, "pid")
            codice = limite_tempo.esegui_con_limite([sys.executable, "-c", CODICE_LASCIA_ACCESO, file_pid], 20)
            pid = _leggi_numero(file_pid)
            vivo = _spegni(pid)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        self.assertFalse(vivo, "il pezzo staccato è ancora acceso dopo prove finite in tempo")
        self.assertEqual(codice, 0)
        self.assertIn(f"Fermato un pezzo staccato rimasto acceso: {pid}", scritto)

    def _finito(self, ancora=(66,), **finti):
        with mock.patch.object(limite_tempo, "_rimasti", **finti), \
                mock.patch.object(limite_tempo, "_ferma_rimasti", return_value=list(ancora)), \
                mock.patch("sys.stderr") as errore:
            codice = limite_tempo._finito(0, 5, "s", {5: "x"})
        return codice, "".join(c.args[0] for c in errore.write.call_args_list)

    def test_pezzo_fermato_si_dice_e_il_codice_resta(self):  # S22: senza programmi veri, gira anche nel recinto
        codice, scritto = self._finito(ancora=(), return_value=[66, 67])
        self.assertEqual(codice, 0)
        self.assertIn("Fermato un pezzo staccato rimasto acceso: 66, 67", scritto)

    def test_pezzo_che_non_si_ferma_e_rosso(self):
        codice, scritto = self._finito(return_value=[66])
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertIn("resta acceso un processo: 66", scritto)

    def test_senza_elenco_dei_processi_resta_il_codice_del_comando_e_si_dice(self):
        codice, scritto = self._finito(side_effect=OSError("ps vietato"))
        self.assertEqual(codice, 0)
        self.assertIn("Non riesco a cercare i pezzi staccati", scritto)


class DubbiTest(unittest.TestCase):
    def test_antenati(self):
        self.assertEqual(limite_tempo._antenati(7, {7: (5, ""), 5: (1, ""), 1: (0, "")}), {5, 1, 0})
        self.assertEqual(limite_tempo._antenati(9, {9: (9, "")}), {9})
        self.assertEqual(limite_tempo._antenati(3, {}), set())

    def test_orfani_nuovi(self):
        io = os.getpid()
        adesso = {io: (40, "io"), 40: (1, "chi mi ha lanciato"), 50: (1, "c'era già"), 51: (1, "nuovo"),
                  52: (40, "nuovo, adottato da un antenato"), 53: (99, "nuovo con un padre vivo"),
                  54: (1, "nuovo, visto prima con un altro testo"), 55: (io, "figlio mio")}
        with mock.patch.object(limite_tempo, "_processi", return_value=adesso):
            self.assertEqual(limite_tempo._orfani_nuovi({40: (1, ""), 50: (1, "")}), [51, 52, 54])

    def test_senza_elenco_di_prima_non_si_sa(self):
        with self.assertRaises(OSError):
            limite_tempo._orfani_nuovi(None)

    def test_senza_elenco_di_prima_allo_scadere_e_rosso(self):
        with mock.patch.object(limite_tempo, "_processi", side_effect=OSError("ps vietato")), \
                mock.patch.object(limite_tempo, "_rimasti", return_value=[]), \
                mock.patch("sys.stderr") as errore:
            codice = limite_tempo.esegui_con_limite(["sleep", "30"], 1)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertIn("non riesco a controllare se resta acceso un processo", scritto)

    def test_l_elenco_si_aggiorna_mentre_il_comando_lavora_e_si_ferma_se_non_si_legge(self):
        p = mock.Mock(pid=8, args=["x"])
        p.wait.side_effect = [subprocess.TimeoutExpired("x", 1)] * 3 + [0]
        with mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 0.01), \
                mock.patch.object(limite_tempo, "_processi", side_effect=OSError("ps vietato")) as processi:
            self.assertEqual(limite_tempo._aspetta(p, 60, {}), 0)
        processi.assert_called_once()  # dopo il primo errore non si riprova a ogni giro

    def test_noto_che_resta_acceso_porta_i_suoi_figli(self):
        noti = {20: "nipote"}
        processi = {8: (1, "comando"), 20: (1, "nipote"), 21: (20, "pronipote"), 30: (1, "altro")}
        limite_tempo._aggiungi_discendenti(8, processi, noti)
        self.assertEqual(noti, {8: "comando", 20: "nipote", 21: "pronipote"})
        limite_tempo._aggiungi_discendenti(8, {8: (1, "comando"), 20: (1, "un altro col suo numero")}, noti)
        self.assertEqual(noti[20], "nipote")  # numero riusato da un altro: non diventa del comando

    def test_noto_che_per_un_momento_non_si_lascia_leggere_tiene_il_suo_testo(self):
        # Con il testo vuoto al posto di quello buono, quando torna leggibile non si riconoscerebbe e resterebbe acceso.
        noti = {20: "nipote"}
        limite_tempo._aggiungi_discendenti(8, {8: (1, "comando"), 20: (8, ""), 21: (8, "")}, noti)
        self.assertEqual(noti, {8: "comando", 20: "nipote", 21: ""})
        limite_tempo._aggiungi_discendenti(8, {8: (1, "comando"), 20: (8, "ha cambiato programma")}, noti)
        self.assertEqual(noti[20], "ha cambiato programma")  # un testo vero invece si aggiorna


def _identita(versione: int, versione_primo_padre: int):
    return limite_tempo._Identita(versione=versione, versione_primo_padre=versione_primo_padre)


class EstraneoTest(unittest.TestCase):
    """G92: un orfano nuovo non è un dubbio solo se c'è la prova che non può essere un pezzo del comando."""

    def _scegli(self, padre=1, sessione=51, sistema=False, ancora_acceso=True):
        """Il 51 è nuovo; il 40 è un processo di prima, solo nella sua sessione; il 900 raccoglie gli orfani."""
        prima, di_altri = {40: (1, "di prima")}, set()
        adesso = {**prima, **({51: (padre, "nuovo")} if ancora_acceso else {})}
        with mock.patch.object(limite_tempo.os, "getsid", side_effect=lambda n: 40 if n == 40 else sessione), \
                mock.patch.object(limite_tempo, "_processi", return_value=adesso), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=900), \
                mock.patch.object(limite_tempo, "_nome", return_value="prova"), \
                mock.patch.object(limite_tempo, "_acceso_dal_sistema", return_value=sistema):
            dubbi, finiti = limite_tempo._scegli([51], prima, di_altri)
        return dubbi, finiti, di_altri

    def test_senza_prove_resta_un_dubbio(self):
        dubbio = ({51: "prova"}, {}, set())
        self.assertEqual(self._scegli(), dubbio)
        self.assertEqual(self._scegli(sessione=77), dubbio)  # la sessione di un altro pezzo nuovo
        self.assertEqual(self._scegli(padre=900), dubbio)  # adottato da chi raccoglie, che non è il processo 1

    def test_con_una_prova_e_di_altri(self):
        di_altri = ({}, {}, {51})
        self.assertEqual(self._scegli(padre=40), di_altri)  # l'ha acceso un antenato
        self.assertEqual(self._scegli(sessione=40), di_altri)
        self.assertEqual(self._scegli(sistema=True), di_altri)

    def test_la_prova_vale_anche_se_poi_il_programma_finisce(self):
        self.assertEqual(self._scegli(sessione=40, ancora_acceso=False), ({}, {}, {51}))
        self.assertEqual(self._scegli(sistema=True, ancora_acceso=False), ({}, {}, {51}))
        self.assertEqual(self._scegli(ancora_acceso=False), ({}, {51: "prova"}, set()))

    def test_finito_prima_ancora_del_primo_sguardo(self):
        with mock.patch.object(limite_tempo.os, "getsid", side_effect=ProcessLookupError):
            di_altri = set()
            self.assertEqual(limite_tempo._guarda_subito([51], di_altri), {51: None})
        self.assertEqual(di_altri, set())
        with mock.patch.object(limite_tempo, "_guarda_subito", return_value={51: None}), \
                mock.patch.object(limite_tempo, "_processi", return_value={51: (1, "numero preso da un altro")}), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=1), \
                mock.patch.object(limite_tempo, "_nome", return_value="prova"):
            self.assertEqual(limite_tempo._scegli([51], {}, set()), ({}, {51: "prova"}))

    def test_sessione_di_prima_solo_se_dentro_c_e_ancora_un_processo_di_prima(self):
        prima = {10: (1, "sempre acceso"), 20: (1, "finito"), 30: (1, "numero preso da un altro"), 40: (1, "")}
        adesso = {10: (1, "sempre acceso"), 30: (1, "un altro"), 40: (1, ""), 51: (1, "nuovo")}
        with mock.patch.object(limite_tempo.os, "getsid", side_effect=lambda n: n + 1000):
            self.assertEqual(limite_tempo._sessioni_di_prima(prima, adesso), {1010})

    def test_sul_mac_conta_il_primo_padre(self):
        for launchd, suo, atteso in ((_identita(7, 0), _identita(90, 7), True),  # l'ha acceso launchd
                                     (_identita(7, 0), _identita(90, 88), False),  # launchd l'ha solo adottato
                                     (_identita(0, 0), _identita(90, 0), False)):  # macOS che non lo dice: dubbio
            with self.subTest(atteso=atteso), mock.patch.object(
                    limite_tempo, "_identita", side_effect=lambda n, u=launchd, s=suo: u if n == 1 else s):
                self.assertIs(limite_tempo._acceso_dal_sistema(51), atteso)

    def test_identita_letta_dal_sistema(self):
        def riempi(numero, domanda, _zero, dove, quanto):
            self.assertEqual((numero, domanda, quanto), (51, 17, 56))
            dove._obj.versione_primo_padre = 7
            return 56
        with mock.patch.object(limite_tempo.ctypes, "CDLL") as libreria:
            libreria.return_value.proc_pidinfo = mock.Mock(side_effect=riempi)
            self.assertEqual(limite_tempo._identita(51).versione_primo_padre, 7)
            libreria.return_value.proc_pidinfo = mock.Mock(return_value=0)  # finito, o vietato
            self.assertIsNone(limite_tempo._identita(51))
            libreria.return_value = object()  # Linux: la domanda non esiste
            self.assertIsNone(limite_tempo._identita(51))

    def test_su_linux_conta_il_servizio(self):
        with tempfile.TemporaryDirectory() as radice, mock.patch.object(limite_tempo, "PROC", Path(radice)), \
                mock.patch.object(limite_tempo, "_identita", return_value=None):
            for numero, gruppo in ((os.getpid(), "0::/system.slice/casa.service\n"),
                                   (51, "0::/system.slice/casa.service\n"),
                                   (52, "4:memory:/x.service\n1:name=systemd:/system.slice/altro.service\n0::/\n"),
                                   (53, "0::/user.slice/user-1000.slice/session-3.scope\n"),
                                   (54, "4:memory:/altro.service\n")):
                (Path(radice) / str(numero)).mkdir()
                (Path(radice) / str(numero) / "cgroup").write_text(gruppo)
            sistema = {n: limite_tempo._acceso_dal_sistema(n) for n in (51, 52, 53, 54, 55)}
        self.assertEqual(sistema, {51: False, 52: True, 53: False, 54: False, 55: False})

    def test_sessioni_salta_chi_e_finito(self):
        with mock.patch.object(limite_tempo.os, "getsid", side_effect=[8, ProcessLookupError, 9]):
            self.assertEqual(limite_tempo._sessioni([1, 2, 3]), {8, 9})


class GiroDeiDubbiTest(unittest.TestCase):
    """Ogni voce di `giri` è quello che succede in un giro: candidati, dubbi, finiti, di altri."""

    def _dubbi(self, *giri):
        vuoti = [([], {}, {}, set())] * (limite_tempo.GIRI_DI_CONTROLLO - len(giri))
        risposte = iter([giro for giro in giri if giro[0]])
        self.guardati = []

        def scegli(candidati, _prima, di_altri):
            _, dubbi, finiti, altri = next(risposte)
            self.guardati.append(candidati)
            di_altri |= altri
            return dubbi, {n: nome for n, nome in finiti.items() if n in candidati}

        with mock.patch.object(limite_tempo, "_orfani_nuovi", side_effect=[g[0] for g in [*giri, *vuoti]]) as orfani, \
                mock.patch.object(limite_tempo.time, "sleep") as pausa, \
                mock.patch.object(limite_tempo, "_scegli", side_effect=scegli):
            dubbi = limite_tempo._dubbi({})
        self.attesa = sum(chiamata.args[0] for chiamata in pausa.call_args_list)
        return dubbi, orfani.call_count

    def test_un_dubbio_ferma_subito_la_ricerca(self):
        self.assertEqual(self._dubbi(([51, 52], {52: "a"}, {}, {51})), ({52: "a"}, 1))

    def test_nessun_dubbio_solo_dopo_dieci_giri_con_una_pausa(self):
        self.assertEqual(self._dubbi(), ({}, 10))
        self.assertGreaterEqual(self.attesa, 0.4)
        self.assertEqual(self._dubbi(*[([], {}, {}, set())] * 9, ([51], {51: "a"}, {}, set())), ({51: "a"}, 10))

    def test_chi_finisce_in_uno_o_due_giri_non_e_un_dubbio(self):
        tanti = {51: "a", 52: "b", 53: "c"}  # tre finiti, ma nello stesso giro
        self.assertEqual(self._dubbi(([51, 52, 53], {}, tanti, set()), ([54], {}, {54: "d"}, set())), ({}, 10))

    def test_chi_finisce_in_tre_giri_e_un_pezzo_che_si_riaccende(self):
        self.assertEqual(self._dubbi(([51], {}, {51: "a"}, set()), ([], {}, {}, set()), ([52], {}, {52: "b"}, set()),
                                     ([53], {}, {53: "c"}, set())), ({51: "a", 52: "b", 53: "c"}, 4))

    def test_chi_e_risultato_di_altri_non_si_guarda_piu(self):
        # Nei giri dopo il 51 finisce mentre lo si guarda: si sa già che è di altri, non conta.
        finito = ([51, 52], {}, {51: "a"}, set())
        self.assertEqual(self._dubbi(([51], {}, {}, {51}), finito, finito, finito), ({}, 10))
        self.assertEqual(self.guardati, [[51], [52], [52], [52]])


class GruppoTest(unittest.TestCase):
    """G92: il gruppo si legge insieme all'elenco, così si sa di chi è anche un programma che finisce subito dopo."""

    def _orfani(self, gruppo, testo_adesso="di prima"):
        adesso = limite_tempo._Elenco()
        adesso.update({40: (1, testo_adesso), 51: (1, "nuovo")} if testo_adesso else {51: (1, "nuovo")})
        adesso.gruppi.update({40: 400, 51: gruppo} if testo_adesso else {51: gruppo})
        with mock.patch.object(limite_tempo, "_processi", return_value=adesso), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=1):
            return limite_tempo._orfani_nuovi({40: (1, "di prima")})

    def test_chi_finisce_subito_dopo_l_elenco_a_ogni_giro(self):
        for gruppo, atteso in ((400, {}), (51, {51: "prova"})):  # di altri; un pezzo che si riaccende
            adesso = type("Elenco", (dict,), {})({40: (1, "di prima"), 51: (1, "nuovo")})
            adesso.gruppi = {40: 400, 51: gruppo}
            with self.subTest(gruppo=gruppo), \
                    mock.patch.object(limite_tempo, "_processi", return_value=adesso), \
                    mock.patch.object(limite_tempo, "_raccoglitore", return_value=1), \
                    mock.patch.object(limite_tempo, "_nome", return_value="prova"), \
                    mock.patch.object(limite_tempo, "PAUSA_FRA_I_GIRI", 0), \
                    mock.patch.object(limite_tempo.os, "getsid", side_effect=ProcessLookupError):
                self.assertEqual(limite_tempo._dubbi({40: (1, "di prima")}), atteso)

    def test_nel_gruppo_di_un_processo_di_prima_e_di_altri(self):
        self.assertEqual(self._orfani(400), [])

    def test_in_un_gruppo_nuovo_resta_un_candidato(self):
        self.assertEqual(self._orfani(51), [51])

    def test_gruppo_di_prima_senza_piu_un_processo_di_prima_non_e_una_prova(self):
        self.assertEqual(self._orfani(400, testo_adesso=None), [51])  # finito
        self.assertEqual(self._orfani(400, testo_adesso="un altro"), [51])  # numero preso da un altro

    def test_senza_gruppo_resta_un_candidato(self):
        with mock.patch.object(limite_tempo, "_processi", return_value={40: (1, "di prima"), 51: (1, "nuovo")}), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=1):
            self.assertEqual(limite_tempo._orfani_nuovi({40: (1, "di prima")}), [51])


class NumeroRiusatoTest(unittest.TestCase):
    """Un processo si riconosce dal numero e da quando è nato: un numero tornato libero può prenderlo un altro."""

    def _elenco(self, nascita, testo="stesso testo"):
        elenco = limite_tempo._Elenco()
        elenco[51] = (1, testo)
        if nascita is not None:
            elenco.nascite[51] = nascita
        return elenco

    def test_numero_di_prima_preso_da_un_processo_nuovo(self):
        for prima, adesso, nuovi in (("100", "200", [51]), ("100", "100", []),
                                     # dove la nascita non si sa (sul Mac, o finito mentre si legge) conta il numero
                                     ("", "200", []), ("100", "", []), (None, "200", []), ("100", None, [])):
            with self.subTest(prima=prima, adesso=adesso), \
                    mock.patch.object(limite_tempo, "_processi", return_value=self._elenco(adesso)), \
                    mock.patch.object(limite_tempo, "_raccoglitore", return_value=1):
                self.assertEqual(limite_tempo._orfani_nuovi(self._elenco(prima)), nuovi)
                self.assertEqual(limite_tempo._ancora_accesi(self._elenco(prima), self._elenco(adesso)),
                                 [] if nuovi else [51])

    def test_chi_cambia_programma_resta_lo_stesso_processo(self):
        with mock.patch.object(limite_tempo, "_processi", return_value=self._elenco("100", "un altro testo")), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=1):
            self.assertEqual(limite_tempo._orfani_nuovi(self._elenco("100")), [])


class RaccoglitoreTest(unittest.TestCase):
    def test_orfano_di_chi_raccoglie_e_un_dubbio_anche_se_non_e_un_antenato_visibile(self):
        io = os.getpid()
        adesso = {io: (40, "io"), 51: (900, "pezzo adottato"), 53: (99, "nuovo con un padre vivo")}
        with mock.patch.object(limite_tempo, "_processi", return_value=adesso), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=900):
            self.assertEqual(limite_tempo._orfani_nuovi({}), [51])

    def test_adottato_dal_processo_1_e_un_dubbio_anche_se_oggi_raccoglie_un_altro(self):
        # Fa un antenato solo (40), così il processo 1 non entra per altra strada.
        adesso = {os.getpid(): (40, "io"), 51: (1, "pezzo adottato dal processo 1")}
        with mock.patch.object(limite_tempo, "_processi", return_value=adesso), \
                mock.patch.object(limite_tempo, "_raccoglitore", return_value=900), \
                mock.patch.object(limite_tempo.os, "getsid", return_value=51), \
                mock.patch.object(limite_tempo, "_nome", return_value="prova"), \
                mock.patch.object(limite_tempo, "_acceso_dal_sistema", return_value=False):
            self.assertEqual(limite_tempo._orfani_nuovi({}), [51])
            self.assertEqual(limite_tempo._scegli([51], {}, set()), ({51: "prova"}, {}))

    def test_se_la_risposta_su_chi_raccoglie_arriva_tardi_l_elenco_si_rifa(self):
        # Fra l'elenco e il primo sguardo non deve passare tempo: chi è di altri potrebbe finire.
        for ritardo, elenchi, atteso in ((0, [{51: (1, "a")}], [51]),
                                         (0.02, [{51: (1, "a")}, {52: (1, "b")}], [52])):
            with self.subTest(ritardo=ritardo), \
                    mock.patch.object(limite_tempo, "ELENCO_VECCHIO", 0.01), \
                    mock.patch.object(limite_tempo, "_processi", side_effect=elenchi), \
                    mock.patch.object(limite_tempo, "_raccoglitore", side_effect=lambda r=ritardo: time.sleep(r) or 1):
                self.assertEqual(limite_tempo._orfani_nuovi({}), atteso)

    def test_l_orfano_di_prova_si_accende_una_volta_ogni_pochi_secondi(self):
        with mock.patch.object(limite_tempo, "_orfano_di_prova", return_value=1) as prova, \
                mock.patch.object(limite_tempo.time, "monotonic", side_effect=[100, 104.9, 105]):
            for _ in range(3):
                self.assertEqual(limite_tempo._raccoglitore(), 1)
        self.assertEqual([c.args for c in prova.call_args_list], [(20,), (20,), (21,)])
        limite_tempo._orfano_di_prova.cache_clear()
        with mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = "7\n"
            self.assertEqual([limite_tempo._orfano_di_prova(20) for _ in range(3)], [7, 7, 7])
        limite_tempo._orfano_di_prova.cache_clear()
        run.assert_called_once()

    def test_orfano_di_prova_finito_male_non_vale(self):
        limite_tempo._orfano_di_prova.cache_clear()
        with mock.patch.object(limite_tempo, "ORFANO_DI_PROVA", "print(7); raise SystemExit(1)"):
            with self.assertRaises(subprocess.CalledProcessError):
                limite_tempo._orfano_di_prova()

    def test_risposta_che_non_si_capisce_non_vale_come_nessun_dubbio(self):
        limite_tempo._orfano_di_prova.cache_clear()
        with mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = ""
            with self.assertRaises(OSError):
                limite_tempo._orfano_di_prova()

    def _scena(self, nipote):
        with tempfile.TemporaryDirectory() as cartella:
            utente = _utente_qualunque(cartella)
            file_pid = os.path.join(cartella, "pid")
            uscita = Path(cartella) / "uscita"  # un file, non un tubo: il nipote acceso terrebbe aperto il tubo
            with uscita.open("w") as dove:
                codice = subprocess.run(
                    [sys.executable, "-c", CODICE_RACCOGLITORE, sys.executable, "-c", CODICE_LIMITE,
                     CODICE_NIPOTE, file_pid, nipote], stdout=dove, stderr=subprocess.STDOUT,
                    timeout=60, check=False, cwd=PROGETTO, **utente).returncode
            scritto = uscita.read_text()
            if codice == 77:
                self.skipTest(f"qui la scena non si può preparare: {scritto.strip()}")
            pid = _leggi_numero(file_pid)
            vivo = _spegni(pid)
        self.assertTrue(vivo)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO, scritto)
        self.assertIn(f"{pid} = ", scritto)

    @unittest.skipUnless(sys.platform.startswith("linux"), "solo Linux ha un raccoglitore diverso dal processo 1")
    def test_linux_pezzo_adottato_da_un_raccoglitore_che_non_si_vede(self):
        self._scena(NIPOTE_DORME)

    @unittest.skipUnless(sys.platform.startswith("linux"), "altrove l'elenco dice sempre tutti i processi dell'utente")
    def test_linux_pezzo_che_non_si_lascia_leggere(self):
        self._scena("import ctypes\nctypes.CDLL(None).prctl(4, 0, 0, 0, 0)\n" + NIPOTE_DORME)  # PR_SET_DUMPABLE

    def test_se_l_utente_qualunque_non_puo_lavorare_la_scena_si_salta(self):
        for guasto in (PermissionError("interprete chiuso"), subprocess.CalledProcessError(1, "cartella chiusa")):
            with self.subTest(guasto=guasto), mock.patch.object(os, "getuid", return_value=0), \
                    mock.patch.object(os, "chown"), mock.patch.object(subprocess, "run", side_effect=guasto), \
                    self.assertRaisesRegex(unittest.SkipTest, "qui la scena non si può preparare"):
                _utente_qualunque("x")

    def test_se_l_utente_qualunque_puo_lavorare_la_scena_si_fa_con_lui(self):
        with mock.patch.object(os, "getuid", return_value=0), mock.patch.object(os, "chown") as chown, \
                mock.patch.object(subprocess, "run") as run:
            utente = _utente_qualunque("x")
        self.assertEqual(utente, {"user": 65534, "group": 65534, "extra_groups": []})
        chown.assert_called_once_with("x", 65534, 65534)
        self.assertEqual({nome: run.call_args.kwargs[nome] for nome in utente}, utente)
        with mock.patch.object(os, "getuid", return_value=1000):
            self.assertEqual(_utente_qualunque("x"), {})


PROGETTO = Path(__file__).resolve().parent.parent


def _utente_qualunque(cartella: str) -> dict:
    """Chi fa la scena. Un amministratore legge tutto, quindi la passa a un utente qualunque; ma se quello non può
    usare questo Python, il progetto o la cartella provvisoria, la prova si salta."""
    if os.getuid() != 0:
        return {}
    os.chown(cartella, 65534, 65534)
    utente = {"user": 65534, "group": 65534, "extra_groups": []}
    prova = "import sys; from tools import limite_tempo; open(sys.argv[1] + '/prova', 'w').close()"
    try:
        subprocess.run([sys.executable, "-c", prova, cartella], cwd=PROGETTO, check=True, capture_output=True,
                       timeout=60, **utente)
    except (OSError, subprocess.CalledProcessError) as errore:
        raise unittest.SkipTest("qui la scena non si può preparare: un utente qualunque non può usare questo Python, "
                                "il progetto o la cartella provvisoria") from errore
    return utente


# G92, solo Linux. Tre processi in fila: il primo raccoglie gli orfani (PR_SET_CHILD_SUBREAPER, 36); il terzo è il
# limite di tempo, e non vede il secondo, come se fosse di un altro utente: così chi segue i padri non trova il primo.
CODICE_RACCOGLITORE = (
    "import ctypes,os,subprocess,sys\n"
    "if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:\n"
    "    print('il sistema non lascia raccogliere gli orfani'); sys.exit(77)\n"
    "figlio = os.fork()\n"
    "if figlio == 0:\n"
    "    os._exit(subprocess.run(sys.argv[1:]).returncode)\n"
    "sys.exit(os.waitstatus_to_exitcode(os.waitpid(figlio, 0)[1]))\n"
)
CODICE_LIMITE = (
    "import os,sys\n"
    "from tools import limite_tempo\n"
    "secondo, leggi = str(os.getppid()), limite_tempo._leggi_proc\n"
    "limite_tempo._leggi_proc = lambda cartella: None if cartella.name == secondo else leggi(cartella)\n"
    "limite_tempo.INTERVALLO_ELENCO = 100\n"  # nessuno vede il nipote mentre il comando lavora
    "sys.exit(limite_tempo.esegui_con_limite([sys.executable, '-c', sys.argv[1], sys.argv[2], '0', sys.argv[3]], 3))\n"
)


# G92: un programma di altri, nato durante il lavoro e rimasto senza padre, ma nella sessione di chi lancia le prove.
CODICE_DI_ALTRI = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    open(sys.argv[1],'w').write(str(os.getpid()))\n"
    "    time.sleep(30)\n"
    "os._exit(0)\n"
)
# Un programma di altri che accende di continuo orfani che durano 5 centesimi di secondo. Scrive «pronto» quando ha
# acceso il primo, e va avanti finché c'è chi l'ha lanciato: un tempo fisso non basta se il computer è carico.
CODICE_BREVI_DI_ALTRI = (
    "import os,time\n"
    "padre, pronto = os.getppid(), False\n"
    "while os.getppid() == padre:\n"
    "    figlio = os.fork()\n"
    "    if figlio == 0:\n"
    "        if os.fork() == 0:\n"
    "            time.sleep(0.05)\n"
    "        os._exit(0)\n"
    "    os.waitpid(figlio, 0)\n"
    "    if not pronto:\n"
    "        print('pronto', flush=True); pronto = True\n"
    "    time.sleep(0.05)\n"
)
# Il modo classico di mettersi da parte: sessione nuova, poi un altro figlio, e il capo della sessione muore. Il
# pezzo che resta sta quindi in una sessione nuova che ha il numero di un altro.
CODICE_DUE_VOLTE_STACCATO = (
    "import os,sys,time\n"
    "if os.fork()==0:\n"
    "    os.setsid()\n"
    "    if os.fork()==0:\n"
    "        os.chdir('/')\n"
    "        os.execve(sys.executable, [sys.executable, '-c', sys.argv[2], sys.argv[1]], {})\n"
    "    os._exit(0)\n"
    "time.sleep(30)\n"
)


# Un programma che lavora ancora con un altro filo quando il primo è già finito.
SENZA_PRIMO_FILO = (
    "import ctypes,os,sys,threading,time\n"
    "threading.Thread(target=time.sleep, args=(30,)).start()\n"
    "open(sys.argv[1],'w').write(str(os.getpid()))\n"
    "ctypes.CDLL(None).pthread_exit(None)\n"
)


# Un pezzo staccato che si riaccende di continuo: ogni volta accende una copia di sé, con un numero nuovo, e finisce.
# Smette quando la prova scrive «.basta»; il minuto serve solo a non lasciarlo acceso se la prova si rompe.
STAFFETTA = (
    "import os,sys,time\n"
    "fine = time.time() + 60\n"
    "while time.time() < fine and not os.path.exists(sys.argv[1] + '.basta'):\n"
    "    if os.fork(): os._exit(0)\n"
    "    time.sleep(0.02)\n"
    "    open(sys.argv[1],'w').write(str(os.getpid()))\n"
    "open(sys.argv[1] + '.finita','w').close()\n"
)


@serve_fuori_dal_recinto("ps")
class LavoroVeroTest(unittest.TestCase):
    def _scade(self, cartella, comando):
        file_pid, aspetta = os.path.join(cartella, "pid"), limite_tempo._aspetta

        def aspetta_il_pezzo(p, secondi, noti):
            _aspetta_che_nasca(file_pid)
            return aspetta(p, secondi, noti)

        with mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 100), mock.patch("sys.stderr") as errore, \
                mock.patch.object(limite_tempo, "_aspetta", side_effect=aspetta_il_pezzo):
            codice = limite_tempo.esegui_con_limite(comando, 2)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        pid = _leggi_numero(file_pid)
        return codice, pid, _spegni(pid), scritto

    def test_programma_di_altri_nato_durante_il_lavoro_non_e_un_dubbio(self):
        with tempfile.TemporaryDirectory() as cartella:
            altro = [sys.executable, "-c", CODICE_DI_ALTRI, os.path.join(cartella, "pid")]
            avvio = threading.Timer(0.5, subprocess.run, [altro])
            avvio.start()
            with _conta_solo_i_gruppi({os.getpgid(0)}):  # quello della prova, dove sta anche il programma di altri
                codice, pid, vivo, scritto = self._scade(cartella, ["sleep", "30"])
            avvio.join()
        self.assertTrue(vivo, "il programma di altri doveva essere acceso: la prova non guarda niente")
        self.assertNotIn(str(pid), scritto)
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO, scritto)

    def test_programmi_di_altri_che_finiscono_subito_dopo_un_elenco_lento_non_sono_un_dubbio(self):
        # Come sul Mac, dove l'elenco è più lento: quando si guarda, il programma di altri è già finito.
        vero = limite_tempo._processi

        def lento():
            elenco = vero()
            time.sleep(0.06)
            return elenco

        with mock.patch.object(limite_tempo, "_processi", side_effect=lento):
            self.test_programmi_di_altri_che_nascono_e_finiscono_di_continuo_non_sono_un_dubbio()

    def test_programmi_di_altri_che_nascono_e_finiscono_di_continuo_non_sono_un_dubbio(self):
        with subprocess.Popen([sys.executable, "-c", CODICE_BREVI_DI_ALTRI], start_new_session=True,
                              stdout=subprocess.PIPE, text=True) as altri:
            try:
                # Deve essere già partito davvero: sul Mac Python si rilancia da solo appena acceso e cambia testo.
                self.assertEqual(altri.stdout.readline(), "pronto\n")
                with mock.patch("sys.stderr") as errore, _conta_solo_i_gruppi({altri.pid}):
                    codici = [limite_tempo.esegui_con_limite(["sleep", "30"], 1) for _ in range(2)]
                self.assertIsNone(altri.poll(), "i programmi di altri dovevano essere accesi")
            finally:
                altri.kill()
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        self.assertEqual(codici, [limite_tempo.CODICE_SCADUTO] * 2, scritto)

    def test_pezzo_staccato_due_volte_e_un_dubbio(self):
        with tempfile.TemporaryDirectory() as cartella:
            codice, pid, vivo, scritto = self._scade(cartella, [
                sys.executable, "-c", CODICE_DUE_VOLTE_STACCATO, os.path.join(cartella, "pid"), NIPOTE_DORME])
        self.assertTrue(vivo)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
        self.assertRegex(scritto, rf"{pid} = \w")

    @unittest.skipUnless(sys.platform.startswith("linux"), "solo Linux nasconde un programma senza il primo filo")
    def test_linux_pezzo_con_il_primo_filo_finito_e_un_dubbio(self):
        with tempfile.TemporaryDirectory() as cartella:
            codice, pid, vivo, scritto = self._scade(cartella, [
                sys.executable, "-c", CODICE_DUE_VOLTE_STACCATO, os.path.join(cartella, "pid"), SENZA_PRIMO_FILO])
        self.assertTrue(vivo)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO, scritto)
        self.assertIn(f"{pid} = ", scritto)

    @unittest.skipUnless(sys.platform.startswith("linux"), "sul Mac non si sa quando è nato un processo")
    def test_linux_pezzo_che_ha_preso_il_numero_di_un_processo_di_prima_e_un_dubbio(self):
        # Il pezzo è vero; che il suo numero fosse già di un processo di prima si finge nell'elenco preso all'inizio.
        vero = limite_tempo._orfani_nuovi
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")

            def con_quel_numero(prima):
                pid = _leggi_numero(file_pid)
                prima[pid], prima.nascite[pid] = (1, "finito durante il lavoro"), "1"
                return vero(prima)

            with mock.patch.object(limite_tempo, "_orfani_nuovi", side_effect=con_quel_numero):
                codice, pid, vivo, scritto = self._scade(cartella, [
                    sys.executable, "-c", CODICE_DUE_VOLTE_STACCATO, file_pid, NIPOTE_DORME])
        self.assertTrue(vivo)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO, scritto)
        self.assertIn(f"{pid} = ", scritto)

    def test_pezzo_che_si_riaccende_di_continuo_e_un_dubbio(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            with mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 100), mock.patch("sys.stderr"):
                codice = limite_tempo.esegui_con_limite(
                    [sys.executable, "-c", CODICE_DUE_VOLTE_STACCATO, file_pid, STAFFETTA], 2)
            finita = Path(file_pid + ".finita")
            accesa = not finita.exists()
            Path(file_pid + ".basta").touch()
            for _ in range(100):  # non lasciarla accesa
                if finita.exists():
                    break
                time.sleep(0.05)
        self.assertTrue(accesa)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)

    def test_pezzo_nella_sessione_che_ha_preso_un_numero_tornato_libero_e_un_dubbio(self):
        # Una sessione di prima finisce durante il lavoro. Il pezzo, vero, sta in una sessione nuova con lo stesso
        # numero: la coincidenza si finge, perché solo un amministratore può scegliere il numero.
        vero = os.getsid
        with tempfile.TemporaryDirectory() as cartella, \
                subprocess.Popen(["sleep", "1"], start_new_session=True) as vecchio:
            file_pid = Path(cartella) / "pid"
            for _ in range(50):  # aspetta che la sessione di prima ci sia davvero
                if vero(vecchio.pid) == vecchio.pid:
                    break
                time.sleep(0.02)

            def sessione(numero):
                pezzo = file_pid.read_text() if file_pid.exists() else ""
                return vecchio.pid if str(numero) == pezzo else vero(numero)

            with mock.patch.object(limite_tempo.os, "getsid", side_effect=sessione):
                codice, pid, vivo, scritto = self._scade(cartella, [
                    sys.executable, "-c", CODICE_DUE_VOLTE_STACCATO, str(file_pid), NIPOTE_DORME])
        self.assertTrue(vivo)
        self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO, scritto)
        self.assertIn(f"{pid} = ", scritto)


class NomeTest(unittest.TestCase):
    @serve_fuori_dal_recinto("ps")
    def test_nome_di_un_processo_vero_senza_argomenti(self):
        with subprocess.Popen(["cat", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
            try:
                p.stdin.write(b"x\n")
                p.stdin.flush()
                self.assertEqual(p.stdout.readline(), b"x\n")  # risponde: il programma nuovo è partito davvero
                scritto = limite_tempo._nomi({p.pid: limite_tempo._nome(p.pid)})
            finally:
                p.kill()
        self.assertEqual(scritto, f"{p.pid} ({p.pid} = cat)")

    def test_nome_che_non_si_lascia_leggere(self):
        with tempfile.TemporaryDirectory() as radice, mock.patch.object(limite_tempo, "PROC", Path(radice)):
            (Path(radice) / "5").mkdir()
            (Path(radice) / "5" / "comm").write_bytes(b"\xff\xfe\n")
            self.assertEqual(limite_tempo._nome(5), "nome sconosciuto")

    def test_nome_da_ps_senza_cartella_e_senza_segni_strani(self):
        with mock.patch.object(limite_tempo, "PROC", Path("/non/esiste")), \
                mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = "/usr/libexec/un nome\x1b[31m\n"
            self.assertEqual(limite_tempo._nome(5), "un nome[31m")
            run.side_effect = subprocess.CalledProcessError(1, "ps")
            self.assertEqual(limite_tempo._nome(5), "nome sconosciuto")


# G92c: Linux taglia i nomi a 15 byte, e il taglio può cadere in mezzo a una lettera accentata.
NOME_TAGLIATO = "un programma pò".encode()[:15]
# Un programma di altri con quel nome: scrive «pronto» quando l'ha preso e resta acceso finché c'è chi l'ha lanciato.
CODICE_NOME_TAGLIATO = (
    "import os,sys,time\n"
    "padre = os.getppid()\n"
    "open('/proc/self/comm','wb').write(bytes.fromhex(sys.argv[1]))\n"
    "print('pronto', flush=True)\n"
    "while os.getppid() == padre:\n"
    "    time.sleep(0.05)\n"
)
# Come CODICE_STACCATO, ma il pezzo che si stacca prende quel nome prima di scrivere il suo numero.
CODICE_STACCATO_NOME_TAGLIATO = CODICE_STACCATO.replace(
    "    os.setsid()\n", "    os.setsid()\n    open('/proc/self/comm','wb').write(bytes.fromhex(sys.argv[2]))\n")


class NomeTagliatoTest(unittest.TestCase):
    """Un nome che non si legge per intero non ferma il limite di tempo, di chiunque sia quel programma."""

    def _scade(self, processi, appena_parte=lambda: None):
        """Lancia un comando che supera il tempo; dice codice, avviso e se il comando è rimasto acceso."""
        lanciati, aspetta = [], limite_tempo._aspetta

        def segna(p, secondi, noti):
            lanciati.append(p)
            appena_parte()
            return aspetta(p, secondi, noti)

        try:
            with mock.patch.object(limite_tempo, "_processi", side_effect=processi), \
                    mock.patch.object(limite_tempo, "_aspetta", side_effect=segna), \
                    mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 0.1), mock.patch("sys.stderr") as errore:
                codice = limite_tempo.esegui_con_limite(["sleep", "30"], 1)
            acceso = lanciati[0].poll() is None
        finally:
            for p in lanciati:  # non lasciarlo acceso nemmeno se la prova è rossa
                p.kill()
                p.wait()
        return codice, "".join(c.args[0] for c in errore.write.call_args_list), acceso

    def _con_un_nome_tagliato(self, prima_di_partire: bool):
        with tempfile.TemporaryDirectory() as radice:
            def nasce():
                cartella = _finto_processo(radice, 30, "", ambiente=b"A=1\0")
                (cartella / "stat").write_bytes(b"30 (" + NOME_TAGLIATO + b") S 77 9 5")

            if prima_di_partire:
                nasce()
            esito = self._scade(lambda: limite_tempo._elenco_proc(Path(radice)),
                                (lambda: None) if prima_di_partire else nasce)
            self.assertEqual(limite_tempo._elenco_proc(Path(radice)), {30: (77, "x  A=1 ")})
        self.assertEqual(esito, (limite_tempo.CODICE_SCADUTO, "Fermato dopo 1 secondi: tempo massimo superato\n", False))

    def test_il_nome_e_tagliato_davvero_a_meta_di_una_lettera(self):
        with self.assertRaises(UnicodeDecodeError):
            NOME_TAGLIATO.decode()

    def test_nome_tagliato_durante_il_lavoro(self):
        self._con_un_nome_tagliato(prima_di_partire=False)

    def test_nome_tagliato_prima_di_partire(self):
        self._con_un_nome_tagliato(prima_di_partire=True)

    @unittest.skipUnless(sys.platform.startswith("linux"), "solo Linux taglia i nomi dei programmi così")
    def test_linux_programma_vero_di_altri_acceso_prima_di_partire(self):
        with subprocess.Popen([sys.executable, "-c", CODICE_NOME_TAGLIATO, NOME_TAGLIATO.hex()],
                              start_new_session=True, stdout=subprocess.PIPE, text=True) as altro:
            try:
                self.assertEqual(altro.stdout.readline(), "pronto\n")
                self.assertEqual(Path(f"/proc/{altro.pid}/comm").read_bytes(), NOME_TAGLIATO + b"\n")
                self.assertIn(altro.pid, limite_tempo._processi())
                with mock.patch("sys.stderr"), _conta_solo_il_lavoro():
                    codice = limite_tempo.esegui_con_limite(["sleep", "30"], 1)
                self.assertIsNone(altro.poll(), "il programma di altri non andava fermato")
            finally:
                altro.kill()
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)

    @unittest.skipUnless(sys.platform.startswith("linux"), "solo Linux taglia i nomi dei programmi così")
    def test_linux_pezzo_vero_del_lavoro_viene_fermato(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            comando = [sys.executable, "-c", CODICE_STACCATO_NOME_TAGLIATO, file_pid, NOME_TAGLIATO.hex()]
            try:
                with mock.patch.object(limite_tempo, "INTERVALLO_ELENCO", 0.1), mock.patch("sys.stderr"), \
                        _conta_solo_il_lavoro(file_pid):
                    codice = limite_tempo.esegui_con_limite(comando, 1)
            finally:
                vivo = _spegni(_leggi_numero(file_pid))
        self.assertFalse(vivo, "il pezzo con il nome tagliato è ancora acceso")
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)

    def test_elenco_ps_con_un_testo_che_non_si_legge_per_intero(self):
        riga = b"10 1 10 " + NOME_TAGLIATO + b" A=1\n11 10 10 sleep 30\n"
        vero = subprocess.run

        def finto_ps(argv, **opzioni):
            return vero([sys.executable, "-c", f"import sys; sys.stdout.buffer.write({riga!r})"], **opzioni)

        with mock.patch.object(limite_tempo.subprocess, "run", side_effect=finto_ps):
            processi = limite_tempo._elenco_ps()
        self.assertEqual(processi, {10: (1, "un programma p\ufffd A=1"), 11: (10, "sleep 30")})

    def test_servizio_con_un_nome_che_non_si_legge_per_intero(self):
        with tempfile.TemporaryDirectory() as radice, mock.patch.object(limite_tempo, "PROC", Path(radice)):
            (Path(radice) / "5").mkdir()
            (Path(radice) / "5" / "cgroup").write_bytes(b"1:x:/" + NOME_TAGLIATO + b"\n0::/system.slice/a.service\n")
            self.assertEqual(limite_tempo._servizio(5), "/system.slice/a.service")

    def test_se_l_elenco_si_rompe_per_un_motivo_mai_visto_il_comando_si_ferma_lo_stesso(self):
        for errore in (ValueError("numero strano"), RuntimeError("mai visto")):
            with self.subTest(errore=errore):
                codice, scritto, acceso = self._scade(errore)
                self.assertFalse(acceso)
                self.assertEqual(codice, limite_tempo.CODICE_RESTA_ACCESO)
                self.assertIn(f"non riesco a controllare se resta acceso un processo: {errore}", scritto)

    def test_se_l_elenco_si_rompe_a_lavoro_finito_resta_il_codice_del_comando_e_si_dice(self):
        with mock.patch.object(limite_tempo, "_rimasti", side_effect=RuntimeError("mai visto")), \
                mock.patch("sys.stderr") as errore:
            self.assertEqual(limite_tempo._finito(3, 5, "s", {}), 3)
        scritto = "".join(c.args[0] for c in errore.write.call_args_list)
        self.assertIn("Non riesco a cercare i pezzi staccati rimasti accesi: mai visto", scritto)


class SpentoTest(unittest.TestCase):
    def test_finito_e_non_raccolto_non_e_acceso(self):
        def campi(stato, fili):
            return [stato, "1"] + ["0"] * 15 + [fili]
        self.assertTrue(limite_tempo._spento(campi("Z", "1")))
        self.assertTrue(limite_tempo._spento(campi("Z", "0")))
        self.assertFalse(limite_tempo._spento(campi("Z", "3")))  # finito solo il primo filo: lavora ancora
        self.assertFalse(limite_tempo._spento(campi("S", "1")))
        self.assertTrue(limite_tempo._spento(["Z", "1"]))

    def test_elenco_proc_salta_chi_e_finito(self):
        with tempfile.TemporaryDirectory() as radice:
            for numero, stato in (("20", "S 1 20"), ("21", "Z 1 20"), ("22", "S 1")):  # l'ultimo è una riga tronca
                cartella = Path(radice) / numero
                cartella.mkdir()
                (cartella / "stat").write_text(f"{numero} (x) {stato}")
                (cartella / "cmdline").write_bytes(b"x")
                (cartella / "environ").write_bytes(b"")
            self.assertEqual(sorted(limite_tempo._elenco_proc(Path(radice))), [20])


if __name__ == "__main__":
    unittest.main()
