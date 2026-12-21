import os
import subprocess
import sys
import tempfile
import time
import signal
import unittest
from pathlib import Path
from unittest import mock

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
    return bool(dopo) and dopo[0] == "Z"


def _senza_dubbi():
    # K99: allo scadere un orfano nato durante il lavoro è un dubbio (codice 125). Sul Mac il sistema accende di
    # continuo processi suoi senza padre: dove la prova guarda altro, il dubbio si spegne (ha prove sue, sotto).
    return mock.patch.object(limite_tempo, "_orfani_nuovi", return_value=[])


class LimiteTempoTest(unittest.TestCase):
    def test_finisce_subito(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "pass"], 20), 0)

    def test_codice_di_uscita(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "raise SystemExit(3)"], 20), 3)

    def test_scaduto(self):
        inizio = time.time()
        with _senza_dubbi():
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
            with _senza_dubbi():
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


class FiglioStaccatoTest(unittest.TestCase):
    def test_figlio_staccato_non_resta_acceso(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            inizio = time.time()
            with _senza_dubbi():
                codice = limite_tempo.esegui_con_limite([sys.executable, "-c", CODICE_STACCATO, file_pid], 1)
            pid = _leggi_numero(file_pid)
            vivo = _esiste(pid)
            if vivo:  # non lasciarlo acceso nemmeno se la prova è rossa
                os.kill(pid, signal.SIGKILL)
            self.assertFalse(vivo, "il figlio staccato è ancora acceso")
            self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
            self.assertLess(time.time() - inizio, 8)

    def test_figlio_staccato_trovato_anche_solo_col_segno(self):
        # Senza l'elenco preso allo scadere resta il segno nell'ambiente, che il figlio eredita.
        with tempfile.TemporaryDirectory() as cartella, _senza_dubbi(), \
                mock.patch.object(limite_tempo, "_discendenti", side_effect=OSError("niente elenco")):
            file_pid = os.path.join(cartella, "pid")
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


class ElenchiProcessiTest(unittest.TestCase):
    def test_elenco_ps(self):
        uscita = "  10     1 /bin/sh -c x A=1\n  11    10 sleep 30 ASH_LIMITE_TEMPO_SEGNO=abc\n  12 1\nrotta\n"
        with mock.patch.object(limite_tempo.subprocess, "run") as run:
            run.return_value.stdout = uscita
            processi = limite_tempo._elenco_ps()
        self.assertEqual(processi, {10: (1, "/bin/sh -c x A=1"), 11: (10, "sleep 30 ASH_LIMITE_TEMPO_SEGNO=abc"),
                                    12: (1, "")})
        self.assertIn("-E", run.call_args.args[0])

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

    def _finito(self, **finti):
        with mock.patch.object(limite_tempo, "_rimasti", **finti), \
                mock.patch.object(limite_tempo, "_ferma_rimasti", return_value=[66]), \
                mock.patch("sys.stderr") as errore:
            codice = limite_tempo._finito(0, 5, "s", {5: "x"})
        return codice, "".join(c.args[0] for c in errore.write.call_args_list)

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


if __name__ == "__main__":
    unittest.main()
