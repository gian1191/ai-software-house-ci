"""Un modulo con un altro nome ma lo stesso lavoro si riconosce; uno diverso no."""
import subprocess
import unittest

from tools import doppione_contenuto, sessioni_superate

SBLOCCO = '''"""Toglie il blocco di Sonar quando il giro su main è verde o dopo sei ore."""
def leggi_blocco(percorso):
    testo = percorso.read_text()
    return testo.strip()
def sonar_verde_su_main(esegui):
    risposta = esegui(["gh", "run", "list", "--branch", "main", "--json", "conclusion"])
    return "success" in risposta.stdout
def sblocca_dopo_sei_ore(blocco, adesso):
    return adesso - blocco.creato > 6 * 3600
def togli_blocco(percorso, esegui, adesso):
    if sonar_verde_su_main(esegui) or sblocca_dopo_sei_ore(leggi_blocco(percorso), adesso):
        percorso.unlink()
        return True
    return False
def registra_sblocco(percorso, motivo):
    percorso.with_suffix(".log").write_text(motivo)
'''
SBLOCCO_ALTRO_NOME = SBLOCCO.replace("togli_blocco", "rimuovi_blocco_sonar").replace("leggi_blocco", "leggi_file_blocco")
DIVERSO = '''"""Disegna una palette di colori per la pagina."""
def scegli_colore(tema, contrasto):
    return tema.base if contrasto > 4 else tema.alternativo
def mescola_colori(a, b, quanto):
    return tuple(x * (1 - quanto) + y * quanto for x, y in zip(a, b))
def stampa_palette(tema):
    for nome, valore in tema.items():
        print(nome, valore)
def arrotonda_luminosita(valore):
    return round(valore, 2)
def converti_esadecimale(r, g, b):
    return "#%02x%02x%02x" % (r, g, b)
'''


class Gemello(unittest.TestCase):
    def test_stesso_lavoro_altro_nome(self):
        trovato = doppione_contenuto.gemello(SBLOCCO_ALTRO_NOME, {"tools/sonar_blocco_notte.py": SBLOCCO, "tools/colori.py": DIVERSO})
        self.assertIsNotNone(trovato)
        self.assertEqual(trovato[0], "tools/sonar_blocco_notte.py")

    def test_lavoro_diverso_non_e_doppione(self):
        self.assertIsNone(doppione_contenuto.gemello(DIVERSO, {"tools/sonar_blocco_notte.py": SBLOCCO}))

    def test_file_piccolo_o_rotto_non_si_giudica(self):
        self.assertIsNone(doppione_contenuto.gemello("def a():\n    pass\n", {"x.py": "def a():\n    pass\n"}))
        self.assertIsNone(doppione_contenuto.gemello("def (", {"x.py": SBLOCCO}))


class RamoConGemello(unittest.TestCase):
    def _esegui(self, diff, testi):
        def esegui(args, **_):
            if args[:2] == ["git", "diff"]:
                return subprocess.CompletedProcess(args, 0, diff, "")
            if args[:2] == ["git", "ls-tree"]:
                return subprocess.CompletedProcess(args, 0, "tools/sonar_blocco_notte.py\n", "")
            if args[:2] == ["git", "show"]:
                testo = testi.get(args[2])
                return subprocess.CompletedProcess(args, 0 if testo is not None else 1, testo or "", "")
            return subprocess.CompletedProcess(args, 1, "", "")
        return esegui

    def test_modulo_nuovo_con_gemello(self):
        testi = {"origin/sviluppo:tools/sonar_blocco_notte.py": SBLOCCO, "ramo:tools/sonar_blocco.py": SBLOCCO_ALTRO_NOME}
        esegui = self._esegui("A\ttools/sonar_blocco.py\nA\ttests/test_sonar_blocco.py\n", testi)
        self.assertTrue(sessioni_superate._file_nuovi_con_gemello("ramo", esegui, "origin/sviluppo"))

    def test_modulo_diverso_resta(self):
        testi = {"origin/sviluppo:tools/sonar_blocco_notte.py": SBLOCCO, "ramo:tools/colori.py": DIVERSO}
        esegui = self._esegui("A\ttools/colori.py\n", testi)
        self.assertFalse(sessioni_superate._file_nuovi_con_gemello("ramo", esegui, "origin/sviluppo"))

    def test_file_di_altro_tipo_nel_ramo_lo_tiene(self):
        testi = {"origin/sviluppo:tools/sonar_blocco_notte.py": SBLOCCO, "ramo:tools/sonar_blocco.py": SBLOCCO_ALTRO_NOME}
        esegui = self._esegui("A\ttools/sonar_blocco.py\nA\ttemplates/office/x.js\n", testi)
        self.assertFalse(sessioni_superate._file_nuovi_con_gemello("ramo", esegui, "origin/sviluppo"))


if __name__ == "__main__":
    unittest.main()
