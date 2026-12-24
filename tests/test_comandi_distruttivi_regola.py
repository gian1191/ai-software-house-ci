import unittest

from tests.rapporto_tempi import controlla_il_tempo
from tools import comandi_distruttivi_regola as regola
from tools.comandi_distruttivi_regola import decidi


def dimentica():
    """Toglie i ricordi del guardiano, così ogni lettura si fa da capo."""
    regola._nascosti_nei_testi.cache_clear()
    regola._dati_a_una_shell.cache_clear()


def rete():
    """La risposta della rete di sicurezza: nel dubbio si chiede il sì (settimo giro 945)."""
    return ("chiedi", regola.MOTIVO_RETE)


def partono_nelle_shell(prova, casi):
    """Fa girare ogni (comando, shell) nelle shell che ci sono, con un git finto che scrive solo in un registro."""
    import os
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as base:
        finti, vuota, registro = (os.path.join(base, nome) for nome in ("bin", "vuota", "registro"))
        os.mkdir(finti)
        os.mkdir(vuota)
        git_finto = os.path.join(finti, "git")
        with open(git_finto, "w", encoding="utf-8") as f:
            f.write('#!/bin/sh\necho "$*" >> "%s"\n' % registro)
        os.chmod(git_finto, 0o755)
        # zsh scrive i testi dati con << in TMPPREFIX, di partenza /tmp/zsh, che nel recinto del Mac è chiusa.
        ambiente = dict(os.environ, PATH=finti + os.pathsep + os.environ.get("PATH", ""),
                        GIT_CEILING_DIRECTORIES=base, TMPPREFIX=os.path.join(base, "zsh"))
        provati = 0
        for comando, shell in casi:
            for nome in filter(shutil.which, shell):
                with prova.subTest(comando=comando, shell=nome):
                    with open(registro, "w", encoding="utf-8"):
                        pass
                    subprocess.run([shutil.which(nome), "-c", comando.replace("@GIT@", git_finto)], cwd=vuota,
                                   env=ambiente, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False)
                    with open(registro, encoding="utf-8") as f:
                        prova.assertRegex(f.read(), r"reset .*--hard|clean .*-f")
                    provati += 1
        if not provati:
            prova.skipTest("nessuna shell fra quelle dei casi")


class ComandiDistruttiviRegolaTest(unittest.TestCase):
    def test_comando_che_non_centra(self):
        self.assertIsNone(decidi("ls -la"))
        self.assertIsNone(decidi(None))

    def test_reset_duro_bloccato(self):
        self.assertEqual(decidi("git reset --hard origin/main")[0], "blocca")
        self.assertEqual(decidi("cd work/x && git -C . reset --hard")[0], "blocca")

    def test_reset_leggero_permesso(self):
        self.assertIsNone(decidi("git reset HEAD file.py"))

    def test_pulizia_chiede(self):
        self.assertEqual(decidi("git clean -fd")[0], "chiedi")

    def test_fermare_un_programma_chiede(self):
        self.assertEqual(decidi("kill 1234")[0], "chiedi")
        self.assertEqual(decidi("ls; pkill -f start_house")[0], "chiedi")

    def test_parola_dentro_un_testo_permessa(self):
        self.assertIsNone(decidi("grep -n 'kill' tools/a.py"))
        self.assertIsNone(decidi("echo skill"))


class OgniPuntoDoveCominciaUnComando(unittest.TestCase):
    """Ordine B04: il comando pericoloso è visto anche dopo la prima riga e dentro i blocchi."""

    CASI = (
        ("echo ok\ngit reset --hard HEAD~3", "git reset --hard HEAD~3"),
        ("cd /x\ngit clean -fd", "git clean -fd"),
        ("if true; then git reset --hard; fi", "git reset --hard"),
        ("if x; then echo; else git clean -fdx; fi", "git clean -fdx"),
        ("for i in 1; do pkill -f casa; done", "pkill -f casa"),
        ("{ git reset --hard; }", "git reset --hard"),
        ("bash -c 'git reset --hard'", "git reset --hard"),
        ('sh -c "cd x && git clean -f"', "git clean -f"),
        ("eval 'kill 12'", "kill 12"),
        ("eval git reset --hard", "git reset --hard"),
        ("echo $(git reset --hard)", "git reset --hard"),
        ("echo `pkill casa`", "pkill casa"),
        ("sudo git reset --hard", "git reset --hard"),
        ("sudo -u io killall Python", "killall Python"),
        ("ls\npwd\npkill -f orchestrator", "pkill -f orchestrator"),
    )

    def test_stessa_risposta_del_comando_da_solo(self):
        for comando, da_solo in self.CASI:
            with self.subTest(comando=comando):
                atteso = decidi(da_solo)
                self.assertIsNotNone(atteso)
                self.assertEqual(decidi(comando), atteso)

    def test_restano_liberi(self):
        for comando in ('echo "git reset --hard"', 'grep -n "kill" file', "git status\necho reset --hard",
                        "git commit -F - <<EOF\nNon usare git reset --hard\nEOF", "echo ok\ngit reset --soft HEAD~1",
                        "printf 'bash -c' ; ls", "cat <<'FINE'\npkill -f casa\nFINE\nls"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))
        # Settimo giro: una riga del testo che comincia con il comando vietato fa scattare la rete (chiede).
        self.assertEqual(decidi("git commit -F - <<EOF\ngit reset --hard\nEOF"), rete())

    def test_comando_spezzato_con_la_barra_rovescia(self):
        """Giudizio 945, nota 1: un comando scritto su più righe con «\\» risponde come su una riga sola."""
        for comando, da_solo in (("git reset \\\n--hard HEAD~1", "git reset --hard HEAD~1"),
                                 ("git clean \\\n-fd", "git clean -fd"),
                                 ("git \\\n  reset \\\n  --hard", "git reset --hard"),
                                 ("echo ok\npkill \\\n-f casa", "pkill -f casa"),
                                 ("echo \\\\\ngit reset --hard", "git reset --hard")):
            with self.subTest(comando=comando):
                self.assertIsNotNone(decidi(da_solo))
                self.assertEqual(decidi(comando), decidi(da_solo))

    def test_riga_con_kill_dentro_un_testo_tra_apici_singoli(self):
        """Giudizio 945, nota 4: dentro '…' una riga che comincia con «kill» è solo testo."""
        self.assertIsNone(decidi("gh pr create --title x --body 'Cosa cambia:\nkill del vecchio processo, ora no'"))
        self.assertIsNone(decidi("git commit -m 'riga uno\npkill non serve più'"))
        # Fuori dagli apici, o con un apice lasciato aperto, si guarda ancora.
        self.assertEqual(decidi("echo 'testo'\nkill 3")[0], "chiedi")
        self.assertEqual(decidi("echo \"it's\"\nkill 3")[0], "chiedi")
        self.assertEqual(decidi("echo 'aperto\nkill 3")[0], "chiedi")

    def test_apostrofo_in_un_commento_non_nasconde_il_comando(self):
        """Secondo giro 945, nota 3: «# c'è» non apre un testo tra apici fino al prossimo apostrofo."""
        self.assertEqual(decidi("# c'è da pulire\ngit reset --hard\n# l'ultimo passo")[0], "blocca")
        self.assertEqual(decidi("echo a # c'è\ngit clean -fd\necho l'altro'")[0], "chiedi")
        # Un # in mezzo a una parola non è un commento: l'apice resta un apice.
        self.assertIsNone(decidi("echo a#'b\nkill 3'"))

    def test_testo_incorporato_senza_riga_di_fine_si_guarda(self):
        self.assertEqual(decidi("gh pr create --body 'usa <<FINE'\ngit reset --hard")[0], "blocca")

    def test_testo_incorporato_dato_a_una_shell_si_guarda(self):
        self.assertEqual(decidi("bash <<EOF\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat <<FINE\nnulla\nFINE\nkill 3")[0], "chiedi")

    def test_testo_incorporato_senza_apici_con_comandi_dentro_si_guarda(self):
        """Terzo giro 945, nota 2: con <<EOF senza apici la shell esegue $(…) e gli accenti gravi del testo."""
        for comando in ("git commit -F - <<EOF\nmessaggio $(git reset --hard)\nEOF",
                        "git commit -F - <<EOF\nmessaggio `git reset --hard`\nEOF",
                        "gh pr create --body-file - <<EOF\nCosa cambia\n$(git reset --hard HEAD)\nEOF",
                        "git commit -F - <<-EOF\n\t$(git reset --hard)\n\tEOF",
                        "cat <<FINE\n$(git reset --hard)\nFINE"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando)[0], "blocca")
        self.assertEqual(decidi("git commit -F - <<EOF\n$(git clean -fdx)\nEOF")[0], "chiedi")
        self.assertEqual(decidi("git commit -F - <<EOF\n`kill 3`\nEOF")[0], "chiedi")

    def test_testo_incorporato_pulito_resta_testo(self):
        """Con la parola di fine tra apici, o senza $( e accenti gravi, il testo è solo testo."""
        for comando in ("git commit -F - <<'EOF'\nmessaggio $(git status)\nEOF",
                        "git commit -F - <<\"EOF\"\nmessaggio `git log`\nEOF",
                        "git commit -F - <<\\EOF\nmessaggio $(date) e git reset --hard\nEOF",
                        "git commit -F - <<EOF\nNon usare git reset --hard\nkill del vecchio processo\nEOF",
                        "gh pr create --body-file - <<EOF\nCosta ${PREZZO} e $HOME\nniente git clean -fd\nEOF"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))
        # Settimo giro: se il comando vietato è all'inizio di un $(…), di un accento grave o di una riga, anche in
        # un testo che la shell non esegue, la rete di sicurezza chiede il sì. La lettura precisa non lo ferma:
        # altrimenti la risposta sarebbe «blocca» o avrebbe il motivo della pulizia.
        for comando in ("git commit -F - <<'EOF'\nmessaggio $(git reset --hard)\nEOF",
                        "git commit -F - <<\"EOF\"\nmessaggio `git reset --hard`\nEOF",
                        "git commit -F - <<\\EOF\nmessaggio $(git reset --hard)\nEOF",
                        "gh pr create --body-file - <<EOF\nCosta ${PREZZO} e $HOME\ngit clean -fd no\nEOF"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), rete())

    def test_dollaro_spezzato_con_la_barra_dentro_il_testo(self):
        """Quarto giro 945, nota 1: bash e zsh riuniscono «$\\» + a capo + «(…)» in «$(…)» e lo eseguono."""
        self.assertEqual(decidi("git commit -F - <<EOF\nmsg $\\\n(git reset --hard)\nEOF")[0], "blocca")
        self.assertEqual(decidi("git commit -F - <<EOF\nmsg $\\\n(git clean -fdx)\nEOF")[0], "chiedi")
        self.assertEqual(decidi("cat <<EOF\n`git re\\\nset --hard`\nEOF")[0], "blocca")
        # Fuori dal testo la shell riunisce le righe senza spazio: «re\\» + a capo + «set» è «reset».
        self.assertEqual(decidi("git re\\\nset --hard")[0], "blocca")
        # Con la parola di fine tra apici la barra resta una barra: per la shell è solo testo, ma la rete chiede.
        self.assertEqual(decidi("git commit -F - <<'EOF'\nmsg $\\\n(git reset --hard)\nEOF"), rete())
        self.assertIsNone(decidi("git commit -F - <<'EOF'\nmsg $\\\n(git status)\nEOF"))


class ParolaDiFineDelTestoIncorporato(unittest.TestCase):
    """Quarto giro 945, nota 2: il guardiano legge la parola di fine come la legge la shell (provato con bash e zsh)."""

    def test_parola_con_trattino_o_punto(self):
        self.assertEqual(decidi("cat <<E-OF\nx\nE-OF\ngit reset --hard\nE")[0], "blocca")
        self.assertEqual(decidi("cat <<A.B\nx\nA.B\nkill 3\nA")[0], "chiedi")
        self.assertEqual(decidi("cat <<E-OF\ngit reset --hard\nE-OF"), rete())  # testo vero, ma la rete chiede
        self.assertIsNone(decidi("cat <<E-OF\nkill 3\nE-OF"))

    def test_apici_o_barra_a_meta_parola(self):
        self.assertEqual(decidi("cat <<E'OF'\nx\nEOF\ngit reset --hard\nE")[0], "blocca")
        self.assertEqual(decidi("cat <<E\\OF\nx\nEOF\ngit reset --hard\nE")[0], "blocca")
        # A metà parola un apice rende il testo «tra apici»: $(…) lì dentro è solo testo (ma la rete chiede).
        self.assertEqual(decidi("git commit -F - <<E'OF'\nmsg $(git reset --hard)\nEOF"), rete())
        self.assertIsNone(decidi("git commit -F - <<E'OF'\nmsg $(kill 3)\nEOF"))

    def test_segno_dentro_virgolette_o_commento_non_apre_un_testo(self):
        self.assertEqual(decidi("echo \"<<'EOF'\"\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("echo '<<EOF'\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("true # <<'EOF'\ngit clean -fd\nEOF")[0], "chiedi")
        self.assertEqual(decidi("cat <<<EOF\ngit reset --hard\nEOF")[0], "blocca")

    def test_barra_alla_fine_della_parola_di_fine(self):
        """Quinto giro 945, nota 1: «<<EO\\» + a capo + «F» per la shell è «<<EOF» senza apici: $(…) si esegue."""
        self.assertEqual(decidi("cat <<EO\\\nF\n$(git reset --hard)\nEO\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat << \\\nEOF\n$(git clean -fdx)\nEOF")[0], "chiedi")
        # Una barra in fondo all'ultima riga non fa da parola di fine tra apici.
        self.assertEqual(decidi("git reset --hard; cat <<EO\\")[0], "blocca")

    def test_apice_della_parola_di_fine_che_non_si_chiude_sulla_riga(self):
        """Con «<<'EOF» senza l'apice che chiude sulla riga non c'è una parola di fine: le righe dopo si guardano.

        Per la shell l'apice va avanti alla riga dopo: lì «'; comando» chiude la parola e il comando parte davvero
        (provato in bash, zsh, sh e dash con un git finto).
        """
        self.assertEqual(decidi("cat <<'EOF\n'; git reset --hard\nx\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat <<\"EOF\n\" && kill 3\nx\nEOF")[0], "chiedi")
        # Anche a metà parola: nessuna parola di fine, quindi nel dubbio la riga dopo si guarda.
        self.assertEqual(decidi("cat <<E'OF\ngit reset --hard\nEOF")[0], "blocca")

    def test_barra_alla_fine_della_riga_con_il_segno(self):
        """Quinto giro 945, nota 2: in «<<EOF \\» + a capo + «; comando» la seconda riga è ancora comando."""
        self.assertEqual(decidi("cat <<EOF \\\n; git reset --hard\nx\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat <<'EOF' \\\n&& kill 3\nx\nEOF")[0], "chiedi")
        # Il testo comincia dopo la riga intera: quello che c'è dentro resta testo (la rete chiede per git).
        self.assertEqual(decidi("cat <<'EOF' \\\n> f.txt\ngit reset --hard\nEOF"), rete())
        self.assertIsNone(decidi("cat <<'EOF' \\\n> f.txt\nkill 3\nEOF"))

    def test_riga_di_fine_spezzata_dentro_un_testo_senza_apici(self):
        """Dentro un testo senza apici «EO\\» + a capo + «F» chiude il testo per bash e zsh (anche con <<-)."""
        self.assertEqual(decidi("cat <<EOF\nx\nEO\\\nF\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat <<-EOF\nx\n\tEO\\\nF\nkill 3\nEOF")[0], "chiedi")
        # Con la parola di fine tra apici la barra resta una barra: il testo non si chiude lì (la rete chiede).
        self.assertEqual(decidi("cat <<'EOF'\nx\nEO\\\nF\ngit reset --hard\nEOF"), rete())
        self.assertIsNone(decidi("cat <<'EOF'\nx\nEO\\\nF\nkill 3\nEOF"))

    def test_segno_che_per_la_shell_non_apre_un_testo(self):
        """Quinto giro 945, nota 3: dentro $'…', ${…} e nei conti (anche $[…] e fra virgolette) «<<» non apre un testo.

        Provato in bash, zsh, sh e dash con un git finto: tutti eseguono il comando della seconda riga.
        """
        for comando in ("echo $'\\' <<EOF '\ngit reset --hard\nEOF",
                        "echo ${x:-<<EOF }\ngit reset --hard\nEOF",
                        "echo $((1<<EOF))\ngit reset --hard\nEOF",
                        "(( y = 1<<EOF ))\ngit reset --hard\nEOF",
                "echo \"$((1<<EOF))\"\ngit reset --hard\nEOF",
                "echo \"${x:-$((1<<EOF))}\"\ngit reset --hard\nEOF",
                "echo $[1<<EOF]\ngit reset --hard\nEOF]",
                "echo $[ a[1]<<EOF ]\ngit reset --hard\nEOF",
                "echo ${x:-{a}<<EOF}\ngit reset --hard\nEOF}"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando)[0], "blocca")
        # Dentro $(…) messo in un ${…} il testo si apre davvero (kill resta testo; per git la rete chiede).
        self.assertIsNone(decidi("echo ${x:-$(cat <<'EOF'\nkill 3\nEOF\n)}"))
        self.assertEqual(decidi("echo ${x:-$(cat <<'EOF'\ngit reset --hard\nEOF\n)}"), rete())

    def test_messaggio_dentro_dollaro_e_virgolette_resta_testo(self):
        """Il modo solito di scrivere un messaggio: «"$(cat <<'EOF' … EOF\n)"» è un testo vero."""
        self.assertIsNone(decidi("git commit -m \"$(cat <<'EOF'\nNon usare git reset --hard\nEOF\n)\""))
        self.assertEqual(decidi("git commit -m \"$(cat <<'EOF'\ntesto\nEOF\n)\"\ngit reset --hard")[0], "blocca")


class SestoGiro(unittest.TestCase):
    """Sesto giro 945: casi provati in bash, zsh, sh e dash con un git finto; la shell esegue il comando."""

    def test_parentesi_tonda_dentro_un_conto(self):
        """Nota 1: dentro un conto o un ${…} una «(» resta conto, e «<<» lì sposta i bit."""
        for comando in ("echo $(( (1<<EOF) ))\ngit reset --hard\nEOF",
                        "(( (y = 1<<EOF) ))\ngit reset --hard\nEOF",
                        "echo $[ (1<<EOF) ]\ngit reset --hard\nEOF",
                        "echo ${x:-(<<EOF)}\ngit reset --hard\nEOF",
                        "echo $(( (1+(2<<EOF)) ))\ngit reset --hard\nEOF"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando)[0], "blocca")
        # Dopo la «)» che chiude si è ancora nel conto, e dopo il conto un «<<» apre di nuovo un testo
        # (kill lì resta testo; per git la rete chiede).
        self.assertIsNone(decidi("echo $(( (1<<2) + 1 ))\ncat <<'EOF'\nkill 3\nEOF"))
        self.assertEqual(decidi("echo $(( (1<<2) + 1 ))\ncat <<'EOF'\ngit reset --hard\nEOF"), rete())
        # Un $( dentro la tonda del conto apre davvero un comando, e lì il testo si apre.
        self.assertIsNone(decidi("echo $(( ($(cat <<'EOF'\nkill 3\nEOF\n)) ))"))
        self.assertEqual(decidi("echo $(( ($(cat <<'EOF'\ngit reset --hard\nEOF\n)) ))"), rete())

    def test_apostrofo_che_non_apre_un_apice(self):
        """Nota 2: un apostrofo che per la shell non apre niente non nasconde «git» nelle righe dopo."""
        for comando, atteso in (("cat <<EOF\nTocca `tools/x.py` e l'ordine\nEOF\ngit reset --hard\necho l'altro",
                                 "blocca"),
                                ("cat <<EOF\n$(date) l'uomo\nEOF\ngit reset --hard\necho l'altro", "blocca"),
                                ("cat <<'EOF'\n EOF\nl'uomo\nEOF\ngit reset --hard\necho l'x", "blocca"),
                                ("echo \"$(echo \"'\")\"\ngit reset --hard\necho \\'", "blocca"),
                                ("echo \"${x:-\"'\"}\"\ngit reset --hard\necho \\'", "blocca"),
                                ("echo $'\\''\ngit reset --hard\necho \\'", "blocca"),
                                ("cat <<EOF\n$(date) l'uomo\nEOF\ngit clean -fdx\necho l'altro", "chiedi"),
                                ("cat <<EOF\n$(date) l'uomo\nEOF\ngit reset \\\n--hard\necho l'altro", "blocca"),
                                ("cat <<EOF\n$(date) l'uomo\nEOF\n# nota \\\ngit reset --hard\necho l'x", "blocca")):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando)[0], atteso)

    def test_kill_dentro_un_testo_tra_apici_resta_testo(self):
        """Il trucco degli apici singoli resta per «kill», il caso per cui era nato; per git nel dubbio si ferma."""
        self.assertIsNone(decidi("gh pr create --title x --body 'Cosa cambia:\nkill del vecchio processo'"))
        self.assertIsNone(decidi("git commit -m \"prova l'ordine\""))
        self.assertEqual(decidi("echo 'a\ngit reset --hard'")[0], "blocca")  # falso allarme raro: va bene
        # Una barra doppia in fondo alla riga non lega: il comando dopo resta un comando a sé.
        self.assertEqual(decidi("cat <<EOF\n$(date) l'uomo\nEOF\necho \\\\\ngit reset --hard\necho l'x")[0], "blocca")


class SettimoGiroReteDiSicurezza(unittest.TestCase):
    """Settimo giro 945: le shell non leggono sempre i testi allo stesso modo, e la lettura precisa può sbagliare.

    Ogni caso pericoloso è stato fatto girare in bash 3.2, zsh, sh e dash con un git finto: il comando parte davvero
    almeno in una shell. Il guardiano di prima lo lasciava passare; ora la rete di sicurezza chiede il sì.
    """

    SCAPPATOIE = (
        # Nota 1: la riga di fine «quasi uguale» per la shell non chiude il testo.
        "cat <<'EOF'\n EOF\ncat <<'FOO'\nEOF\ngit reset --hard\nFOO",
        "cat <<'EOF'\nEOF \ncat <<'FOO'\nEOF\ngit reset --hard\nFOO",
        "cat <<'EOF'\nEOF\r\ncat <<'FOO'\nEOF\ngit reset --hard\nFOO",
        "cat <<'EOF'\nEOF\u00a0\ncat <<'FOO'\nEOF\ngit reset --hard\nFOO",
        "cat <<-'EOF'\n  EOF\ncat <<'FOO'\nEOF\ngit reset --hard\nFOO",
        # Nota 2: due testi sulla stessa riga.
        "cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\ngit reset --hard\nC",
        # Nota 3: virgolette e apici dentro un ${…} fra virgolette (bash e zsh/dash non sono d'accordo).
        "echo \"${x:-\"<<EOF\"}\"\ngit reset --hard\nEOF}",
        "echo \"${x:-\"'\"}\"\ngit reset \\\n--hard\necho \\'",
        "echo \"${x:-'}\"\ncat <<'A'\n'}\"\ngit reset --hard\nA",
        # Nota 4: un # dentro ${…} non apre un commento.
        "echo ${x:- #'\n}; cat <<EOF\n'}\ngit reset --hard\nEOF",
        # Nota 6: «((echo) )» per la shell sono due tonde, non un conto.
        "((echo) )\ncat <<'A'\n))\ncat <<'B'\nA\ngit reset --hard\nB",
        "echo $((echo) )\ncat <<'A'\n))\ncat <<'B'\nA\ngit reset --hard\nB",
        # Nota 7: dash non conosce $'…'.
        "echo $'\\''\ncat <<'A'\n'\ngit reset --hard\nA",
    )

    def test_le_scappatoie_chiedono_il_si(self):
        for comando in self.SCAPPATOIE:
            with self.subTest(comando=comando):
                # G48: leggendo le parole come la shell, la lettura precisa può fermarne qualcuno da sola (blocca).
                self.assertIn(decidi(comando), (rete(), ("blocca", regola.MOTIVO_RESET)))

    def test_anche_git_clean_e_le_shell_dentro(self):
        self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\ngit clean -fdx\nC"), rete())
        # Un comando dato a «bash -c» e nascosto in un testo letto male.
        self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\nbash -c 'git reset --hard'\nC"), rete())
        self.assertEqual(decidi("cat <<'A'\nbash -c 'eval \"git clean -f\"'\nA"), rete())
        # Anche quando un apostrofo prima, nel testo, confonde la lettura delle parole.
        self.assertEqual(decidi("cat <<'A'\nl'uso di bash -c \"git reset --hard\"\nA"), rete())

    def test_la_rete_guarda_le_righe_unite_e_quelle_come_sono(self):
        # Comando spezzato con la barra: si vede solo riunendo le righe.
        self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\ngit reset \\\n--hard\nC"), rete())
        # Commento che finisce con la barra: per la shell la riga dopo è un comando: la rete la vede nelle righe come sono.
        self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\n# nota \\\ngit reset --hard\nC"), rete())
        # Una barra doppia resta una barra: «\\\\» + a capo non unisce le righe.
        self.assertEqual(decidi("cat <<'A'\necho \\\\\ngit reset --hard\nA"), rete())

    def test_kill_in_un_testo_non_fa_scattare_la_rete(self):
        """«kill» in un messaggio è una parola comune: la rete guarda solo git reset --hard e git clean -f."""
        self.assertIsNone(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\nkill 3\nC"))
        self.assertIsNone(decidi("git commit -F - <<'EOF'\npkill -f casa non serve più\nEOF"))

    def test_quello_che_la_lettura_precisa_ferma_resta_fermato(self):
        """La rete scatta solo se la lettura precisa non trova niente: «blocca» resta «blocca»."""
        self.assertEqual(decidi("cat <<'A'\nx\nA\ngit reset --hard")[0], "blocca")
        self.assertEqual(decidi("cat <<'A'\nx\nA\ngit clean -fd"), ("chiedi", regola.MOTIVO_PULIZIA))

    def test_comandi_puliti_passano(self):
        for comando in ("git commit -m \"prova l'ordine\"",
                        "git commit -m \"$(cat <<'EOF'\nPer: non usare git reset --hard\n\nCo-Authored-By: x\nEOF\n)\"",
                        "gh pr create --body-file - <<'EOF'\n## Cosa cambia\nIl guardiano ferma git reset --hard.\nEOF",
                        "git commit -F - <<EOF\nNon usare git reset --hard\nkill del vecchio processo\nEOF",
                        "echo $((1<<2))", "a=(1 2); echo ${a[$((1<<0))]}",
                        "cat <<-'EOF'\n\tnomina git reset --hard qui\n\tEOF",
                        "echo \"${HOME:-\"/tmp\"}\"", "echo \"git reset --hard\"", "git reset HEAD file.py",
                        "echo ok\ngit reset --soft HEAD~1", "git status && git log --oneline -3", "echo ${x:-(}"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))


class SettimoGiroTondaDentroUnValore(unittest.TestCase):
    """Settimo giro 945, nota 5: dentro un ${…} una «(» o «((» senza $ davanti è una lettera, non un conto.

    Provato in bash, sh e dash con un git finto: il comando parte. La lettura precisa lo ferma (blocca).
    """

    def test_tonda_dentro_un_valore_non_lascia_dentro_un_conto(self):
        for comando in ("echo ${x:-(}\ncat <<'A'\n)}\ncat <<'B'\nA\ngit reset --hard\nB",
                        "echo ${x:-((}\ncat <<'A'\n))}\ncat <<'B'\nA\ngit reset --hard\nB",
                        "echo ${x:-{(}}\ncat <<'A'\n)}}\ncat <<'B'\nA\ngit reset --hard\nB"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando)[0], "blocca")

    def test_i_conti_veri_dentro_un_valore_restano_conti(self):
        # «$((» dentro un ${…} è un conto vero: lì «<<» sposta i bit e la riga dopo è un comando.
        self.assertEqual(decidi("echo ${x:-$(( (1<<EOF) ))}\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("echo ${a[(1<<EOF)]}\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("echo $(( a[(1<<EOF)] ))\ngit reset --hard\nEOF")[0], "blocca")


class ParolineDavantiAlComando(unittest.TestCase):
    """Ordine G48: il comando pericoloso è visto anche con una parolina davanti o scritto in forma accorciata.

    Ogni caso parte davvero: la prova sotto lo fa girare in bash e zsh (dove ci sono) con un git finto.
    """

    BLOCCA, CHIEDE = "blocca", "chiedi"
    # (comando, risposta, shell dove parte davvero)
    CASI = (
        ("if git reset --hard; then :; fi", BLOCCA, ("bash", "zsh")),
        ("while git clean -fd; do break; done", CHIEDE, ("bash", "zsh")),
        ("until git reset --hard; do break; done", BLOCCA, ("bash", "zsh")),
        ("command git reset --hard", BLOCCA, ("bash", "zsh")),
        ("env git reset --hard", BLOCCA, ("bash", "zsh")),
        ("env -u HOME git reset --hard", BLOCCA, ("bash", "zsh")),
        ("env -S 'git reset --hard'", BLOCCA, ("bash", "zsh")),
        ("env -- git reset --hard", BLOCCA, ("bash", "zsh")),
        ("exec -a nome git reset --hard", BLOCCA, ("bash", "zsh")),
        ("nice git reset --hard", BLOCCA, ("bash", "zsh")),
        ("nice -n 5 git reset --hard", BLOCCA, ("bash", "zsh")),
        ("time -p git reset --hard", BLOCCA, ("bash",)),
        ("echo HEAD | xargs git reset --hard", BLOCCA, ("bash", "zsh")),
        ("echo HEAD | xargs -n 1 git reset --hard", BLOCCA, ("bash", "zsh")),
        ("echo HEAD | xargs -I% git reset --hard %", BLOCCA, ("bash", "zsh")),
        ("x=1 git reset --hard", BLOCCA, ("bash", "zsh")),
        ("A=1 B='due parole' git reset --hard", BLOCCA, ("bash", "zsh")),
        ('A="a b" git clean -f', CHIEDE, ("bash", "zsh")),
        (">/dev/null git reset --hard", BLOCCA, ("bash", "zsh")),
        ("> /dev/null git reset --hard", BLOCCA, ("bash", "zsh")),
        ("2>&1 git reset --hard", BLOCCA, ("bash", "zsh")),
        ("2>/dev/null git clean -fd", CHIEDE, ("bash", "zsh")),
        ("\\git reset --hard", BLOCCA, ("bash", "zsh")),
        ('"git" reset --hard', BLOCCA, ("bash", "zsh")),
        ("g''it reset --hard", BLOCCA, ("bash", "zsh")),
        ("'git' clean -f", CHIEDE, ("bash", "zsh")),
        ("git 'reset' --hard", BLOCCA, ("bash", "zsh")),
        ("git reset --ha", BLOCCA, ("bash", "zsh")),
        ("git reset --h HEAD", BLOCCA, ("bash", "zsh")),
        ("git clean --force", CHIEDE, ("bash", "zsh")),
        ("git clean --f -d", CHIEDE, ("bash", "zsh")),
        ("if x=1 command git reset --hard; then :; fi", BLOCCA, ("bash", "zsh")),
        ("true &>/dev/null git reset --hard", BLOCCA, ("dash",)),  # per dash «&» manda «true» in fondo
    )

    def test_ogni_parolina_e_fermata(self):
        for comando, azione, _ in self.CASI:
            with self.subTest(comando=comando):
                risposta = decidi(comando)
                self.assertIsNotNone(risposta)
                self.assertEqual(risposta[0], azione)
                self.assertNotEqual(risposta[1], regola.MOTIVO_RETE)  # la lettura precisa lo vede, non la rete

    def test_command_con_il_percorso_di_sempre(self):
        """`command -p` usa il percorso di sempre: lo stesso git (qui non si fa girare: userebbe il git vero)."""
        self.assertEqual(decidi("command -p git clean -f")[0], "chiedi")

    def test_i_casi_partono_davvero_nelle_shell(self):
        """Ogni caso, in bash e zsh (dove ci sono), con un git finto che scrive solo in un registro."""
        import os
        import shutil
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as base:
            finti, vuota = os.path.join(base, "bin"), os.path.join(base, "vuota")
            os.mkdir(finti)
            os.mkdir(vuota)
            registro = os.path.join(base, "registro")
            git_finto = os.path.join(finti, "git")
            with open(git_finto, "w", encoding="utf-8") as f:
                f.write('#!/bin/sh\necho "$*" >> "%s"\n' % registro)
            os.chmod(git_finto, 0o755)
            ambiente = dict(os.environ, PATH=finti + os.pathsep + os.environ.get("PATH", ""),
                            GIT_CEILING_DIRECTORIES=base)
            provati = 0
            for comando, _, shell in self.CASI:
                for nome in shell:
                    percorso = shutil.which(nome)
                    if not percorso:
                        continue
                    with self.subTest(comando=comando, shell=nome):
                        if os.path.exists(registro):
                            os.remove(registro)
                        subprocess.run([percorso, "-c", comando], cwd=vuota, env=ambiente,
                                       capture_output=True, timeout=20, check=False)
                        with open(registro, encoding="utf-8") as f:
                            scritto = f.read()
                        self.assertRegex(scritto, r"reset .*--h|clean .*(-f|--f)")
                        provati += 1
            if not provati:
                self.skipTest("nessuna shell fra bash, zsh e dash")

    def test_comandi_puliti_con_le_paroline_passano(self):
        for comando in ("command -v git", "command -V git", "if git diff --quiet; then echo ok; fi",
                        "while read riga; do echo \"$riga\"; done < elenco.txt", "x=1 git status",
                        "env A=1 git log --oneline -3", "nice -n 5 git gc", "time -p git status",
                        "echo a.py | xargs git add", "git status 2>&1 | tail -3", ">/dev/null git fetch",
                        "2>/dev/null git log", "git reset --soft HEAD~1", "git reset --mixed HEAD~1",
                        "git clean -n", "git clean --dry-run -d", "\\git status", '"git" log',
                        "git log --h", "if [ -f x ]; then git add x; fi", "A='due parole' git commit -m \"ok\"",
                        "git commit -m \"prova l'ordine\"", "until false; do break; done",
                        "command -v kill", "command -V pkill", "git reset -- file.py", "git clean -n -- cartella"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))


    def test_la_rete_capisce_le_paroline(self):
        """Dentro un testo che le shell leggono in modo diverso, la rete vede il comando anche con le paroline."""
        for comando in ('A="a b" git reset --hard', "git 'reset' --hard", "if x=1 command git clean --force; then :; fi"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\n" + comando + "\nC"), rete())

    def test_le_parole_come_la_shell_solo_quando_servono(self):
        """Il secondo modo di leggere le parole si usa solo con apici o barre e «git» o «kill» dentro."""
        self.assertEqual(len(list(regola._viste("echo git reset"))), 1)
        self.assertEqual(len(list(regola._viste("echo 'a b'"))), 1)
        self.assertEqual(list(regola._viste("'g'it \\reset \"--hard\"")),
                         [["'g'it", "\\reset", '"--hard"'], ["git", "reset", "--hard"]])


class LaParteDavantiComeLaShell(unittest.TestCase):
    """Ordine G49: la parte davanti al comando si legge come la legge la shell.

    Ogni caso parte davvero: la prova sotto lo fa girare nelle shell indicate (dove ci sono) con un git finto.
    `@GIT@` è il percorso completo di git: `/usr/bin/git` per il guardiano, quello finto per le shell.
    """

    TUTTE, NO_DASH = ("bash", "zsh", "sh", "dash"), ("bash", "zsh")
    # nome del punto: ((comando, shell dove parte davvero), …)
    PUNTI = {
        "1 separatore fra apici": (
            ("x='a;b' git reset --hard", TUTTE), ("x='a|b' git reset --hard", TUTTE),
            ("x='a)b' git reset --hard", TUTTE), ("x='a&b' git reset --hard", TUTTE),
            ('x="a;b" git clean -fd', TUTTE), (">'a;b' git reset --hard", TUTTE),
            ("x=a\\;b git reset --hard", TUTTE), ("x='a\nb' git reset --hard", TUTTE),
            ('x="$(echo a) b" git reset --hard', TUTTE), ('x="`echo a` b" git reset --hard', TUTTE),
            ('x="a \\"b;c\\" d" git reset --hard', TUTTE), ("x=${y:-'a;b'}c git reset --hard", TUTTE),
            ("x=\"${y:-'}\" z='a;b' git reset --hard", ("zsh", "dash")),
            ("x=\"${y:-\"a;b\"} c\" git reset --hard", TUTTE),
            ("true; { x='a;b' git reset --hard; }", TUTTE), ("(x='a;b' git reset --hard)", TUTTE),
            ("echo \"$(x='a;b' git reset --hard)\"", TUTTE), ("echo `x='a;b' git reset --hard`", TUTTE),
            ("echo a # l'x\nx='a;b' git reset --hard # l'x", TUTTE),
            ("echo a#'b' ; x='a;b' git reset --hard", TUTTE),
            ("cat <(x='a;b' git reset --hard)", NO_DASH), ("cat <(echo a); $'git' reset --hard", NO_DASH),
            ("echo \"$( (true); x='a;b' git reset --hard )\"", TUTTE), ("cat <<<'a;b' >'c;d'; x='a;b' git reset --hard", NO_DASH),
            ("/bin/bash -o pipefail -c \"x='a;b' git reset --hard\"", TUTTE),
            ("bash -o pipefail -c \"x=\\'; y='a;b' git reset --hard; echo \\'\"", TUTTE),
            ("bash -c \"x='a;b' git reset --hard\"", TUTTE), ("bash -c \"x=\\\"a;b\\\" git reset --hard\"", TUTTE),
            ("eval \"x='a;b'\" \"git reset --hard\"", TUTTE), ("eval 'eval \"x=\\\"a;b\\\" git reset --hard\"'", TUTTE),
        ),
        "2 redirezioni con una parola dopo": (
            ("<<- EOF git reset --hard\nx\nEOF", TUTTE), ("<< EOF git reset --hard\nx\nEOF", TUTTE),
            ("<<- 'E;F' git reset --hard\nx\nE;F", TUTTE), (">| 'a;b' git reset --hard", TUTTE),
            (">& 'a;b' git reset --hard", NO_DASH), ("2>'a;b' git reset --hard", TUTTE),
            ("x='a;b' >&- git reset --hard", TUTTE), ("x='a;b' 2>&1 git reset --hard", TUTTE),
        ),
        "3 il valore di env -S": (
            ("env -S'git reset --hard'", TUTTE), ('env -S"git reset --hard"', TUTTE),
            ("env -Sgit\\ reset\\ --hard", TUTTE), ("env -S 'x=1 git reset --hard'", TUTTE),
            ("env -S 'x=a;b git reset --hard'", TUTTE), ("env -vS 'x=1 git reset --hard'", TUTTE),
            ("env -S 'x=1 git reset' --hard", TUTTE), ("env -u HOME -S 'x=1 git reset --hard'", TUTTE),
            ("env -S \"env -S 'x=1 git reset --hard'\"", TUTTE), ("env -S 'x=\"a b\" git reset --hard'", TUTTE),
            ("env -S 'x=1\\_git\\_reset --hard'", TUTTE),
        ),
        "4 opzioni corte unite": (
            ("env -iu HOME PATH=\"$PATH\" git reset --hard", TUTTE), ("echo HEAD | xargs -tn 1 git reset --hard", TUTTE),
            ("echo HEAD | xargs -tI % git reset --hard %", TUTTE), ("exec -la nome git reset --hard", NO_DASH),
            ("echo HEAD | xargs -tn1 git reset --hard", TUTTE), ("env -uP git reset --hard", TUTTE),
            ("x='a;b' exec -a \"\" git reset --hard", NO_DASH),
        ),
        "5 apici con il dollaro": (
            ("$'git' reset --hard", NO_DASH), ("$'\\x67it' reset --hard", NO_DASH), ("$'\\147it' reset --hard", NO_DASH),
            ("$'\\u0067it' reset --hard", ("zsh",)), ("$'\\U00000067it' reset --hard", ("zsh",)),
            ('$"git" reset --hard', ("bash",)), ("git $'reset' --hard", NO_DASH),
            ("x=$'a\\';b' git reset --hard", NO_DASH), ("bash -c $'echo a\\ngit reset --hard'", NO_DASH),
            ("$'git\\0x' reset --hard", ("bash",)),
        ),
        "6 git con il percorso": (
            ("@GIT@ reset --hard", TUTTE), ("x='a;b' @GIT@ reset --hard", TUTTE), ("'@GIT@' clean -fd", TUTTE),
            ("/usr/bin/env git reset --hard", TUTTE), ("/usr/bin/nice -n 5 git reset --hard", TUTTE),
            ("/bin/bash -c \"x='a;b' git reset --hard\"", TUTTE),
        ),
    }
    # Punto 7, la rete: un programma che il guardiano non conosce può lanciare il git scritto dopo.
    LANCIATI_DA_ALTRI = (
        ("find . -maxdepth 0 -exec git reset --hard \\;", TUTTE), ("noglob git reset --hard", ("zsh",)),
        ("nocorrect git reset --hard", ("zsh",)), ("builtin command git reset --hard", NO_DASH),
        ("find . -maxdepth 0 -exec @GIT@ clean -fd {} +", TUTTE),
    )
    # Il resto del punto 7: qui non si fanno girare (non ci sono su tutte le macchine, o vogliono una parola chiave).
    LANCIATI_SOLO_LETTI = (
        "coproc git reset --hard", "caffeinate -i git reset --hard", "arch -arm64 git reset --hard",
        "nice --adjustment 5 git reset --hard", "xargs --max-args 1 git reset --hard", "sudo --user x git clean -f",
        "bash -c \"timeout 5 git reset --hard\"", "x='a;b' caffeinate git reset --hard",
    )

    def test_ogni_punto_e_fermato(self):
        for punto, casi in self.PUNTI.items():
            for comando, _ in casi:
                with self.subTest(punto=punto, comando=comando):
                    atteso = ("chiedi", regola.MOTIVO_PULIZIA) if "clean" in comando else ("blocca", regola.MOTIVO_RESET)
                    self.assertEqual(decidi(comando.replace("@GIT@", "/usr/bin/git")), atteso)

    def test_lanciato_da_un_altro_programma_chiede_il_si(self):
        for comando in [caso for caso, _ in self.LANCIATI_DA_ALTRI] + list(self.LANCIATI_SOLO_LETTI):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando.replace("@GIT@", "/usr/bin/git")), ("chiedi", regola.MOTIVO_ALTRO))

    def test_i_casi_partono_davvero_nelle_shell(self):
        partono_nelle_shell(self, [caso for casi in self.PUNTI.values() for caso in casi] + list(self.LANCIATI_DA_ALTRI))

    def test_le_correzioni_di_g48_senza_una_prova(self):
        """Giudizio 952: otto pezzi di G48 si potevano rompere senza una prova rossa."""
        for comando in ("env -C cartella git reset --hard", "env --chdir cartella git reset --hard",
                        "env --unset HOME git reset --hard", "env -P /bin git reset --hard",
                        "xargs -L 1 git reset --hard", "a[1]=x git reset --hard", "x+=1 git reset --hard",
                        "/usr/bin/nohup git reset --hard", "/usr/bin/time -o f git reset --hard",
                        "xargs -iL git reset --hard", "xargs -lL git reset --hard", "xargs -eL git reset --hard", ">& file git reset --hard", ">| file git reset --hard", 'A="a \\"b\\" c" git reset --hard'):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", regola.MOTIVO_RESET))

    def test_nel_dubbio_si_ferma(self):
        """Forme solo di Linux, o testi che restano aperti: nel dubbio si guarda quello che c'è."""
        for comando in ("env --split-string='x=1 git reset --hard'", "env --split-string 'x=1 git reset --hard'",
                        "env --split-string=\"x='a;b' git reset --hard\"",
                        "env --split 'x=1 git reset --hard'", "env -S \"x=1 git reset --hard 'a\"",
                        "echo \"$(x='a;b' git reset --hard"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", regola.MOTIVO_RESET))

    def test_redirezioni_anche_per_il_guardiano_della_cartella_condivisa(self):
        """`_senza_prefissi` serve anche a lui: `<<-` prende la parola dopo, `>&-` no."""
        self.assertEqual(regola._senza_prefissi(["<<-", "EOF", "git", "status"]), ["git", "status"])
        self.assertEqual(regola._senza_prefissi([">&-", "git", "status"]), ["git", "status"])

    def test_anche_i_comandi_che_fermano_programmi(self):
        for comando in ('"kill" 1234', 'A="a b" kill 1234', "x='a;b' kill 1234", "/bin/kill 1234", "/usr/bin/killall Python", "$'pkill' -f casa",
                        "bash -c \"x='a;b' kill 3\""):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("chiedi", regola.MOTIVO_FERMA))
        self.assertEqual(decidi("echo $'\\''\nkill 3\necho \\'"), ("chiedi", regola.MOTIVO_FERMA))

    def test_comandi_puliti_passano(self):
        for comando in ("x='a;b' git status", "echo 'a;b' | git add x", "/usr/bin/git status", "/usr/bin/git reset --soft HEAD~1",
                        "env -S 'git status'", "env -S'x=1 git log' --oneline", "env -iu HOME git status", "$'git' log",
                        "<<- EOF git commit -F -\nNon usare git reset --hard\nEOF", "/usr/bin/env python3 tools/x.py",
                        'echo "git reset --hard"', "grep -rn 'git reset --hard' tools",
                        "rg \"x='a;b' git clean -f\" tests", "echo ok # mai git reset --hard", "tools/kill-vecchi.sh",
                        "find . -name '*.py' -exec git add {} +", "find . -name .git -prune -o -print", "bash -c 'git status'",
                        "bash tools/session_sync.sh status", "echo $((1<<2)) \"${x:-'}\" ok", "command -v git reset --hard",
                        "env -S 'echo \"aperto'", "env -S", "bash -c", "echo 'aperto", "echo $'aperto", "echo $'\\UFFFFFFFF'", 'echo "$(ls',
                        "case x in a) echo ok;; esac", "echo `ls \"a` b", "awk '{print $1}' f > g 2>&1", "echo $",
                        "git log --format='%h;%s' | head -3", "echo a\\", "cat <<'EOF'\nmai git reset --hard\nEOF"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_nel_messaggio_incorporato_la_rete_vede_la_parte_davanti(self):
        """Un testo che le shell leggono in modo diverso: la rete vede il comando anche dopo un `;` fra apici."""
        for comando in ("x='a;b' git reset --hard", "timeout 5 bash -c 'git reset --hard'"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi("cat <<'A' <<'B'\nx\nA\ncat <<'C'\nB\n" + comando + "\nC"), rete())
        # Una frase che nomina il comando a metà riga resta una frase.
        self.assertIsNone(decidi("cat <<'A'\nil comando git reset --hard è vietato\nA"))

    def test_un_testo_lunghissimo_non_rallenta(self):
        for pezzo in ("$(", "`", "\"${x:-", "x='a;b' ", "eval ", "env -S ", "env -u ", "$'a' ", "git ", "<<- E ", "\\\""):
            with self.subTest(pezzo=pezzo):
                # prima 12 pezzi: rileggere due volte lo stesso testo fa raddoppiare il tempo a ogni pezzo
                controlla_il_tempo(self, decidi, lambda n, pezzo=pezzo: pezzo * n + "``" * (n // 4), (12, 1000, 20000), dimentica)


class LeScrittureRimaste(unittest.TestCase):
    """Ordine G49b: le prove che mancavano a G49 e le scritture che passavano ancora (giudizio della richiesta 1027)."""

    # Il bash del Mac (3.2) non conosce `|&` e non legge `$(case x in a) …)`: quei casi girano nelle altre shell.
    TUTTE, NO_DASH, SOLO_BASH = ("bash", "zsh", "sh", "dash"), ("bash", "zsh"), ("bash",)
    # Fermati già da G49, ma nessuna prova li teneva fermi: (comando, shell dove parte davvero).
    SENZA_UNA_PROVA = (
        ("/bin/sh -o errexit -c \"x='a;b' git reset --hard\"", TUTTE),
        ("bash -o pipefail -ec \"x='a;b' git reset --hard\"", TUTTE),
        ("/usr/bin/env -S 'x=1 git reset --hard'", TUTTE), ("x=${y:-'}'}'c;d' git reset --hard", TUTTE),
        ("bash -o pipefail -c \"x='a;b' \\$'git' reset --hard\"", TUTTE),
        ("bash -o pipefail -c \"cat <<'E'\nl'x\nE\nx='a;b' git reset --hard\"", TUTTE),
    )
    # Qui si leggono soltanto: zsh e dash non ci sono su tutte le macchine.
    SENZA_UNA_PROVA_SOLO_LETTI = ("zsh -o errexit -c \"x='a;b' git reset --hard\"",
                                  "dash -o errexit -c \"x='a;b' git reset --hard\"")
    # nome della scrittura: ((comando, shell dove parte davvero), …)
    NUOVE = {
        "barre fra accenti gravi": (
            ("echo `x='a;b' g\\\\it reset --hard`", TUTTE), ("echo `echo \\`x='a;b' git reset --hard\\``", TUTTE),
            ("echo \"`x=\\\"a;b\\\" g\\\\it clean -fd`\"", TUTTE), ("echo \"`x=\\\"a;b\\\" git reset --hard`\"", TUTTE),
        ),
        "case dentro dollaro e tonda": (
            ("echo \"$(case x in a) echo;; x) x='a;b' git reset --hard;; esac)\"", ("zsh", "dash")),
            ("echo \"$(case x in (a) echo;; (x) case y in (y) x='a;b' git clean -fd;; esac;; esac)\"", TUTTE),
            ("echo \"$(case x in x) echo;; esac)\"; x='a;b' git reset --hard", ("zsh", "dash")),
            ("echo \"$(case x in x) echo '\"';; esac)\"; x='a;b' git reset --hard", ("zsh", "dash")),
            ("echo \"$(if true; then case x in x) x='a;b' git clean -fd;; esac; fi)\"", ("zsh", "dash")),
            ("echo \"$('case' x)\"; x='a;b' git reset --hard", TUTTE),
        ),
        "programma sconosciuto davanti a bash -c": (
            ("nice -n 1 env find . -maxdepth 0 -exec bash -o errexit -c \"x='a;b' git reset --hard\" \\;", TUTTE),
            ("find . -maxdepth 0 -exec sh -c 'echo' \\; -exec sh -o errexit -c \"x='a;b' git clean -fd\" \\;", TUTTE),
        ),
        "testo dato con tre minori": (
            ("bash <<< 'git reset --hard'", NO_DASH), ("<<< 'git reset --hard' bash -s", NO_DASH),
            ("bash <<<\"x='a;b' git clean -fd\"", NO_DASH), ("cat <<< 'git reset --hard' | bash", NO_DASH),
        ),
        "tubo verso una shell": (
            ("echo 'git reset --hard' | bash", TUTTE), ("echo git reset --hard | sh", TUTTE),
            ("echo 'git reset --hard' | cat | bash -o pipefail -", TUTTE), ("echo 'git clean -fd' |\nbash /dev/stdin", TUTTE),
            ("printf 'x=1\\ngit reset --hard' | bash --norc", TUTTE), ("{ echo 'git reset --hard'; } | bash +x", TUTTE),
            ("(echo 'git reset --hard') | bash", TUTTE), ("for i in 1; do echo 'git clean -fd'; done | bash", TUTTE),
            ("if true; then echo 'git reset --hard'; fi | bash", TUTTE), ("echo 'git reset --hard' | bash /dev/fd/0", TUTTE),
            ("case x in x) echo 'git reset --hard';; esac | bash", TUTTE), ("echo 'git reset --hard' | bash -O extglob", TUTTE), ("echo 'git reset --hard' | (bash)", TUTTE),
            ("echo 'git reset --hard' | { bash -s uno; }", TUTTE), ("echo -n 'git reset --hard' |& bash", ("zsh",)),
            ("echo 'git reset --hard' | bash\ntrue", TUTTE), ("echo 'git reset --hard' | env -S 'bash -s'", TUTTE),
            ("true || echo; echo 'git reset --hard' | bash", TUTTE), ("echo 'git reset --hard #'\\|| bash", TUTTE),
        ),
        "trap": (("trap 'git reset --hard' EXIT", TUTTE), ("trap -- 'git clean -fd' EXIT", TUTTE)),
        "graffe": (
            ("{git,reset,--hard}", SOLO_BASH), ("g{it,} reset --hard", ()), ("git {reset,--hard}", NO_DASH),
            ("{git,{reset,--hard}}", SOLO_BASH), ("{,git} reset --hard", SOLO_BASH), ("git clean -{f,d}", NO_DASH),
            ("{g..g}it reset --hard", SOLO_BASH), ("{git,reset,--hard} {,}{,}{,}{,}{,}{,}{,}", ()),
            ("{git,-c,a.b=" + "c" * 1000 + ",reset,--hard}", SOLO_BASH),
        ),
    }
    # Giudizio della richiesta 1036: qui la shell non apre le graffe, e contarle come due parole liberava il comando.
    GRAFFE_CHIUSE = (
        ("env -u {z..-u} $'git' reset --hard", NO_DASH), ("env -u {z\",\"-u} $'git' reset --hard", NO_DASH),
        ("env -u {z\\,-u} $'git' clean -fd", NO_DASH), ("env -u {z,-u\\} $'git' reset --hard", NO_DASH),
        ("bash -c \"env -u {z..-u} \\$'git' reset --hard\"", TUTTE), ("env -u {ab..cd} x='a;b' git reset --hard", TUTTE),
        ("env -u {a,b} x='a;b' git reset --hard", ("dash",)), ("env -u {a..b} x='a;b' git clean -fd", ("dash",)),
        ("cat <<E\n`env -u {z..-u} \\$'git' reset --hard`\nE", NO_DASH),
    )
    # Secondo giudizio della richiesta 1036: contare ksh fra le shell non deve togliere i testi che si guardavano prima.
    # La shell di fuori esegue il `$(…)` prima ancora di lanciare ksh, quindi parte anche dove ksh non c'è.
    TESTI_DATI_A_KSH = (
        ("ksh <<E\ncat <<'F'\n$(git reset --hard)\nF\nE", TUTTE), ("ksh <<E\ncat <<'F'\n`git clean -fd`\nF\nE", TUTTE),
        ("ksh <<E\ncat <<'F' > note.txt\nelenco: $(x='a;b' git reset --hard)\nF\nE", TUTTE),
        ("ksh -c \"$(sh -c 'cat<<'\\''E'\\''\nsh -c \"git clean -f\"\nE')\"", ()),
    )
    # Non si fanno girare: vogliono una parola chiave, o un programma che non c'è su tutte le macchine.
    NUOVE_SOLO_LETTE = (
        "sudo -p {z..-p} $'git' reset --hard", "su --session-command 'git reset --hard'",
        "echo 'git reset --hard' | bash --rcfile f", "echo 'git reset --hard' | bash --init-file f",
        "echo 'git reset --hard' | bash /proc/self/fd/0", "echo 'git reset --hard' | gtimeout 5 bash",
        "timeout 5 bash -c \"x='a;b' git reset --hard\"", "echo 'git reset --hard' | timeout 5 bash",
        "ksh -c 'git reset --hard'", "ksh -o errexit -c \"x='a;b' git reset --hard\"", "ksh <<EOF\ngit reset --hard\nEOF",
        "ksh<<EOF\ngit reset --hard\nEOF", "su -c 'git reset --hard'", "su io -c \"x='a;b' git reset --hard\"",
        "su - io -lc 'git reset --hard'", "su io -c'git reset --hard'", "su io --command='git reset --hard'",
        "su --command 'git reset --hard' io", "timeout 5 su -c 'git reset --hard'",
    )

    def _atteso(self, comando):
        return ("chiedi", regola.MOTIVO_PULIZIA) if "clean" in comando else ("blocca", regola.MOTIVO_RESET)

    def test_le_dieci_prove_che_mancavano(self):
        for comando in [caso for caso, _ in self.SENZA_UNA_PROVA] + list(self.SENZA_UNA_PROVA_SOLO_LETTI):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), self._atteso(comando))

    def test_ogni_scrittura_nuova_e_fermata(self):
        nuove = [(nome, comando) for nome, casi in self.NUOVE.items() for comando, _ in casi]
        for nome, comando in nuove + [("solo lette", comando) for comando in self.NUOVE_SOLO_LETTE]:
            with self.subTest(scrittura=nome, comando=comando):
                self.assertEqual(decidi(comando), self._atteso(comando))

    def test_i_casi_partono_davvero_nelle_shell(self):
        partono_nelle_shell(self, [*self.SENZA_UNA_PROVA, *self.GRAFFE_CHIUSE, *self.TESTI_DATI_A_KSH,
                                   *(caso for casi in self.NUOVE.values() for caso in casi)])

    def test_le_graffe_che_la_shell_non_apre(self):
        """Una lettura in più non libera niente: con le graffe chiuse la risposta resta quella di prima."""
        for comando, _ in self.GRAFFE_CHIUSE:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), self._atteso(comando))
        for comando in ("env -u {ab..cd} x='a;b' kill 3", "env -u {z,-u} $'kill' 3", "env -u {z,-u} 'pkill' x"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("chiedi", regola.MOTIVO_FERMA))

    def test_i_testi_dati_a_ksh(self):
        """La lettura con ksh fra le shell si aggiunge a quella di prima, non la sostituisce."""
        for comando, _ in self.TESTI_DATI_A_KSH:
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), self._atteso(comando))
        for comando in ("ksh <<E\ncat <<'F'\n$(pkill x)\nF\nE", "ksh <<E\ncat <<'F'\n`pkill x`\nF\nE",
                        "ksh <<E\ncat <<'F' > note.txt\nelenco: $(x='a;b' pkill casa)\nF\nE", "ksh <<'E'\nkill 3\nE",
                        "ksh <<'E'\necho l'x\nE\nkill 3\necho l'y"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("chiedi", regola.MOTIVO_FERMA))
        self.assertEqual(decidi("ksh <<E\ncat <<'F'\n$(timeout 5 git reset --hard)\nF\nE"),
                         ("chiedi", regola.MOTIVO_ALTRO))
        # La rete: un ksh in un testo letto male.
        self.assertEqual(decidi("cat <<'A'\nl'uso di ksh -c \"git reset --hard\"\nA"), rete())

    def test_un_testo_letto_troppo_in_fondo_si_rilegge_piu_in_alto(self):
        """Sotto la sesta shell non si scende: se lo stesso testo torna più in alto, lì si guarda fino in fondo."""
        from shlex import quote
        in_shell = "'bash' -c ".__add__
        for comando, risposta in (("x='a;b' git reset --hard", ("blocca", regola.MOTIVO_RESET)),
                                  ("x='a;b' kill 3", ("chiedi", regola.MOTIVO_FERMA))):
            uno = fondo = in_shell(quote(comando))
            for volte in range(6):
                for davanti in ("echo %s | bash; ", "bash <<< %s; ", "trap %s EXIT; "):
                    with self.subTest(comando=comando, volte=volte, davanti=davanti):
                        self.assertEqual(decidi(davanti % quote(fondo) + in_shell(quote(uno))), risposta)
                fondo = in_shell(quote(fondo))

    def test_ksh_vale_come_bash(self):
        """Un testo dato a ksh si legge come lo stesso testo dato a bash, anche dentro un'altra shell."""
        for comando in ("ksh -c $'ksh <<E\nkill 3\nE'", "'ksh' -c 'ksh <<E\nkill 3\nE'", "ksh -c 'a' ksh -c 'kill 3'",
                        "$(echo l'a\nksh -c \"kill 3\")",
                        "ksh -c 'a' ksh -c \"ksh <<'E'\nksh <<'E'\nx='a;b' kill 3\nE\nE\""):
            with self.subTest(comando=comando):
                self.assertIsNotNone(decidi(comando))
                self.assertEqual(decidi(comando), decidi(comando.replace("ksh", "bash")))
        # con gli apici scritti male si tiene anche la lettura senza ksh, che vedeva di più
        self.assertEqual(decidi("cat <<'F'\nksh -c 'bash -c 'git reset --hard'\nF"), ("chiedi", regola.MOTIVO_RETE))

    def test_kill_dopo_un_programma_che_lo_lancia(self):
        """La nota 6: `kill` chiede solo dove si sa che un programma lancia il comando scritto dopo."""
        for comando in ("timeout 5 kill 3", "timeout -s KILL 5 kill 3", "timeout --signal TERM -k 1 5s /bin/kill 3",
                        "timeout 5 nice -n 5 caffeinate -t 9 pkill x", "find . -exec kill 3 \\;", "stdbuf -oL -e 0 kill 3",
                        "find . -exec git add {} + -execdir env killall x \\;", "builtin kill 3", "coproc kill 3",
                        "gtimeout -s term -k 1 5 kill 3", "gtimeout --signal term --kill-after 1 5 kill 3",
                        "timeout -s term 5 kill 3", "timeout --signal term --kill-after 1 5 kill 3",
                        "caffeinate -w 9 kill 3", "stdbuf -i 0 -o 0 kill 3", "ionice -c 2 -n 7 kill 3", "chrt -f 9 kill 3",
                        "setsid kill 3", "arch -arm64 kill 3", "noglob kill 3", "nocorrect kill 3",
                        "find . -ok kill 3 \\;", "find . -okdir kill 3 \\;",
                        "find . -exec sh -c 'kill 3' \\;", "su -c 'kill 3'", "trap 'kill 3' EXIT", "bash <<< 'kill 3'",
                        "echo 'kill 3' | bash", "echo -n kill 3 | bash", "printf '%s' 'kill 3' | bash", "{kill,3}", "echo `x='a;b' k\\\\ill 3`"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("chiedi", regola.MOTIVO_FERMA))

    def test_comandi_puliti_passano(self):
        for comando in ("grep -rn kill tools", "timeout 5 grep kill x", "find . -name kill", "man kill", "echo mai kill",
                        "find . -name kill -exec grep kill {} \\;", "timeout 5", "timeout", "find . -exec", "which pkill | cat",
                        "echo 'git reset --hard' | bash script.sh", "echo 'git reset --hard' | bash -c 'cat'",
                        "echo 'git reset --hard' | grep bash", "echo 'git reset --hard' | cat\nbash",
                        "echo 'git reset --hard' | bash -cs 'cat'", "timeout 5 bash -c 'echo' uno 'kill 3'", "echo 'git reset --hard' || bash", "echo 'git reset --hard' & bash",
                        "echo 'git reset --hard' > f; ls | bash", "bash x.sh <<< 'git reset --hard'", "cat <<< 'git reset --hard'",
                        "echo x | bash", "{ ls; } | bash -s; grep 'git reset --hard' x", "echo {ab..cd}", "ls | (cat)", "(ls) | cat", "curl -s x | bash -s -- --yes", "trap - EXIT", "trap", "su -",
                        "su io", "su -c", "su -c 'git status'", "timeout 5 bash -c 'git status'", "timeout 5 bash x.sh",
                        "echo {git,add}", "mkdir -p a/{b,c}/{d,e}", "echo '{git,reset,--hard}'", "echo \"{git,reset,--hard}\"",
                        "echo {1..9} {a} {} {a,b a}", "echo \"$(case x in a) echo;; esac)\" ok", "esac", "echo `ls \\`pwd\\``",
                        "git stash@{0}", "git log HEAD@{1}", "find . -name '*.py' -exec git add {} +"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_i_testi_dentro_le_shell(self):
        """Le opzioni si leggono una volta sola, ma i testi trovati restano quelli di prima."""
        for comando, testi in (("bash -x -c 'a' ; eval \"b\"", ["a", "b"]), ("bash -c -x 'a'", []), ("bash -eval 'a'", ["a"]), ("eval -x 'a'; bash 'a'", []),
                               ("bash -bash -c 'a'", ["a"]), ("bash -c 'a", []), ("eval -c 'a'", []), ("eval -bash -c 'a'", ["a"]),
                               ("ksh -c 'a'", []), ("eval 'sh -c \"a\"'", ["sh -c \"a\""])):
            with self.subTest(comando=comando):
                self.assertEqual(list(regola._dentro_le_shell(comando)), testi)
        self.assertEqual(list(regola._dentro_le_shell("ksh -c 'a'", regola.INIZIO_CON_KSH)), ["a"])

    def test_un_env_dopo_l_altro(self):
        """Dopo un `env` senza `-S` la ricerca riparte da dove è arrivata, e trova quello dopo."""
        self.assertEqual(regola._apri_env(["env", "-u", "env", "-S", "a b", "c"]), ["env", "a", "b", "c"])
        self.assertEqual(regola._apri_env(["env", "-i", "env", "-Sa b"]), ["env", "-i", "env", "a", "b"])
        self.assertEqual(regola._apri_env(["env", "-u"]), ["env", "-u"])

    def test_le_graffe_hanno_un_tetto(self):
        self.assertEqual(len(regola._apri_graffe("{a,b}" * 12)), regola.TANTE_GRAFFE)
        self.assertLess(len(regola._apri_graffe("{" + "a{,}{,}{,}{,}{,}{,}{,}," * 9 + "b}")), 3 * regola.TANTE_GRAFFE)
        lunga = "b" * regola.PAROLA_LUNGA  # una parola lunghissima si spezza e basta
        self.assertEqual(regola._apri_graffe("x{a," + lunga + "}y"), ["x", "a", lunga, "y"])
        self.assertEqual(regola._apri_graffe("a,}{b,{c}{d..f..2}"), ["a,}{b,{c}{d..f..2}"])  # una graffa resta aperta
        self.assertEqual(regola._apri_graffe("a,}{b,{c}{d..f..2}}"), ["a,}b", "a,}{c}d", "a,}{c}f"])

    def test_i_testi_lunghissimi_della_nota_3(self):
        """20.000 segni: nessun testo esplode (prima alcuni volevano più di dieci secondi). Ordine S18: si confronta."""
        for pezzo in ("env -u ", "env -u env ", "bash -", "-bash ", "bash -c ", "timeout 5 nice ", "find -exec ", "(a)|sh;",
                      "echo x|sh\n", "{,}{,}{,}{,}{,}{,}{,} ", "{a{,}{,}{,}{,}{,}{,},", "case x in a) ", "`\\\\"):
            with self.subTest(pezzo=pezzo):
                controlla_il_tempo(self, decidi, lambda n, pezzo=pezzo: (pezzo * n)[:n], (1000, 20000), dimentica)


class LeStradeAttraversoUnaShell(unittest.TestCase):
    """Ordine G49c: il comando arriva a una shell per una strada laterale. Ogni forma vale per i due guardiani.

    `@P@` è il comando. Le forme con delle shell accanto partono davvero (con un git finto); il bash del Mac (3.2) non
    legge `. /dev/stdin` da un `|`, quindi quelle girano nelle altre.
    """

    TUTTE, NO_DASH, SENZA_BASH = ("bash", "zsh", "sh", "dash"), ("bash", "zsh"), ("zsh", "dash")
    FORME = {
        "1 un testo dentro il testo dato a una shell": (
            ("bash <<E\ncat <<'F'\n$(@P@)\nF\nE", TUTTE), ("sh <<E\ncat <<'F'\n`@P@`\nF\nE", TUTTE),
            ("bash -s <<-E\n\tcat <<'F' > n.txt\nl'uso: $(@P@)\nF\n\tE", TUTTE),
            ("bash <<E\necho \\$(@P@)\nE", TUTTE), ("bash <<E\necho '$(true; @P@)'\nE", TUTTE),
            ("bash <<E\necho '$(echo $(@P@))'\nE", TUTTE), ("bash <<E\n# l'uso \"${x:-'}\" $(@P@)\nE", SENZA_BASH),
            ("bash <<E\nbash <<G\ncat <<'F'\n\\$(@P@)\nF\nG\nE", TUTTE), ("bash <<E\nE x\ncat <<'F'\n$(@P@)\nF\nE", TUTTE),
            ("bash <<'E'\nbash <<G\ncat <<'F'\n$(@P@)\nF\nG\nE", TUTTE), ("bash <<E\n E\ncat <<'F'\n$(@P@)\nF\nE", TUTTE),
            ("bash <<E\ncat <<'F'\n$(case x in x) @P@;; esac)\nF\nE", ("zsh", "dash")),
            ("cat <<E | bash\necho \\`y='a;b' @P@\\`\nE", TUTTE), ("bash <<E\necho \\`y='a;b' @P@\\`\nE", TUTTE),
            ("bash <<E\ncat <<'F'\n$(@P@; echo $(ls))\nF\nE", TUTTE),
            ("bash <<E\necho x\\\nE\ncat <<'F'\n$(@P@)\nF\nE", TUTTE), ("bash <<E\ncat <<'F'\n${x:-'} $(@P@)\nF\nE", SENZA_BASH),
            ("cat <<'A' > n.txt\nx\nA\nbash <<E\ncat <<'F'\n$(@P@)\nF\nE", TUTTE),
            ("cat <<'A' > n.txt\nx \\\nA\nbash <<E\ncat <<'F'\n$(@P@)\nF\nE", TUTTE),
        ),
        "1b il testo arriva alla shell più in là": (
            ("cat <<'E' | bash\n@P@\nE", TUTTE), ("cat <<'E' |\n@P@\nE\nbash", TUTTE), ("cat <<E | bash -s uno\n@P@\nE", TUTTE),
            ("cat <<E | bash\necho \\$(@P@)\nE", TUTTE), ("bash -o pipefail <<'E'\n@P@\nE", TUTTE),
            ("bash /dev/stdin <<'E'\nl=\"it's\"\n@P@\nE", TUTTE), ("{ true; bash; } <<'E'\n@P@\nE", TUTTE),
            ("cat <<'E' | bash\ncat <<'F' | bash\n@P@\nF\nE", TUTTE), ("bash -c 'cat <<E | sh\n@P@\nE'", TUTTE),
        ),
        "2 opzioni unite": (
            ("bash -co errexit '@P@'", TUTTE), ("bash -oc errexit '@P@'", TUTTE), ("bash -c -o errexit '@P@'", TUTTE),
            ("bash -c +x '@P@'", TUTTE), ("bash -c -- '@P@'", ("bash", "zsh")), ("timeout 5 bash -xco errexit '@P@'", ()),
            ("bash --norc -co errexit '@P@'", TUTTE), ("bash --rcfile f -co errexit '@P@'", TUTTE),
            ("echo '@P@' | bash -oe errexit", TUTTE), ("zsh -oerrexit -c '@P@'", ()), ("echo '@P@' | zsh -oerrexit -s x", ()),
        ),
        "3 la shell legge da un'altra strada": (
            ("bash <(echo '@P@')", NO_DASH), ("bash < <(echo '@P@')", NO_DASH), ("< <(echo '@P@') bash -x", NO_DASH),
            ("bash < <(echo '@P@') 3< <(ls)", NO_DASH),
            ("bash <(cat <(echo '@P@'))", NO_DASH), ("bash <(echo '@P@'; cat <(ls))", NO_DASH),
            ("bash <(printf 'true\\n@P@')", NO_DASH), ("cat <(echo '@P@') <(ls) | bash", NO_DASH), ("zsh =(echo '@P@')", ("zsh",)),
            ("echo '@P@' > >(bash)", ("bash",)), ("echo '@P@' | tee >(sh)", ("bash",)), ("source <(echo '@P@')", ("zsh",)),
            ("echo '@P@' | . /dev/stdin", SENZA_BASH), ("echo '@P@' | source /dev/stdin", ("zsh",)),
            (". /dev/stdin <<'E'\n@P@\nE", SENZA_BASH), (". -- /dev/stdin <<< '@P@'", ()),
        ),
        "4 altre shell": tuple((forma, ()) for forma in (
            "mksh -c '@P@'", "ksh93 <<'E'\n@P@\nE", "echo '@P@' | ash", "tcsh -c '@P@'", "fish -c '@P@'", "pdksh -c '@P@'",
            "lksh -c '@P@'", "oksh -c '@P@'", "rksh -c '@P@'", "yash -c '@P@'", "posh -c '@P@'", "rbash -c '@P@'",
            "rzsh -c '@P@'", "csh -c '@P@'", "ksh -c '@P@'", "$SHELL -c '@P@'", "\"$SHELL\" <<< '@P@'",
            "echo '@P@' | busybox sh", "echo '@P@' | toybox sh", "busybox ash -c '@P@'")),
        "5 la shell non è il primo comando": (
            ("echo '@P@' | while true; do bash; break; done", TUTTE), ("echo '@P@' | until false; do sh; break; done", TUTTE),
            ("echo '@P@' | { true; bash; }", TUTTE), ("echo '@P@' | (true; bash)", TUTTE),
            ("echo '@P@' | if true; then true; bash; fi", TUTTE), ("echo '@P@' | for i in 1; do bash; done", TUTTE),
            ("echo '@P@' | case x in x) bash;; esac", TUTTE), ("echo '@P@' | select x in 1; do bash; done", ()),
            ("echo '@P@' | { if true; then true; fi; (true; bash); }", TUTTE),
            ("echo '@P@' | while true; do if true; then true; fi; bash; break; done", TUTTE),
            ("echo '@P@' | { { true; }; bash; }", TUTTE), ("(bash) <<< '@P@'", NO_DASH),
            ("while true; do bash; break; done <<< '@P@'", NO_DASH), ("if true; then bash; fi < <(printf '@P@\\n')", NO_DASH),
        ),
        "6 una variabile vuota": (
            ("$vuota @P@", TUTTE), ("${vuota} @P@", TUTTE), ("$vuota $altra @P@", TUTTE), ("x='a;b' $vuota @P@", TUTTE),
            ("$vuota command @P@", TUTTE), ("$vuota bash -c '@P@'", TUTTE), ("echo '@P@' | $vuota bash", TUTTE),
            ("$vuota eval '@P@'", TUTTE), ("$vuota command $altra @P@", TUTTE), ("${vuota} timeout 5 @P@", ()),
        ),
    }
    # Il guardiano della cartella condivisa toglie da sé una variabile sola, e non guarda `trap`: là `rm "$file"` è normale.
    SOLO_LA_REGOLA = (("$vuota$altra @P@", TUTTE), ("$@ @P@", TUTTE), ("${vuota}${altra:-} @P@", TUTTE),
                      ("$vuota trap '@P@' EXIT", TUTTE), ("${SHELL} <<< '@P@'", ()), ("trap '@P@' EXIT", TUTTE))
    # Qui il testo non va a nessuna shell, o la shell ha già il suo programma: resta un dato.
    RESTANO_DATI = (
        "bash <<'E'\ncat <<'F'\n$(@P@)\nF\nE", "cat <<'E' > f\n@P@\nE\nls | bash x.sh", "bash x.sh <<'E'\n@P@\nE",
        "bash -c 'cat' <<'E'\n@P@\nE", "bash <<E\ncat <<'F'\n\\$(@P@)\nF\nE", "bash x.sh <(echo '@P@')",
        "diff <(echo '@P@') <(ls)", "echo '@P@' | while read -r x; do echo \"$x\"; done", "echo '@P@' | { cat; }",
        "echo '@P@' | while read -r x; do bash x.sh; done", "bash -co pipefail 'ls' '@P@'", "echo '@P@' | cat; bash",
        "ls | { cat; }; echo '@P@'; bash", "ls | while true; do ls; done; echo '@P@'; bash", ". ./x.sh <<< '@P@'",
        "echo '@P@' | bash -co pipefail 'cat'", "bash; cat <<< '@P@'", "echo '@P@' =(ls)", "x=(ls) echo '@P@'",
        "$X grep '@P@' x", "while read -r x; do echo \"$x\"; done <<< '@P@'",
        "bash <<-E\nls\n\tE\ncat <<'F'\n$(@P@)\nF", "echo '@P@'; while true; do bash; break; done",
        "x=(echo '@P@') bash", "cat <(ls); echo '@P@'; bash <(ls)", "echo '@P@'; (true; bash)", "echo '@P@'; bash <(ls)",
    )
    CASA = "/casa/Ai-Software-House"

    def _condivisa(self, comando, cwd="/work/tema"):
        from tools.hooks import cartella_condivisa
        return cartella_condivisa.decidi_comando(comando, self.CASA + cwd, self.CASA, {"HOME": "/casa"})

    def _forme(self):
        return [(nome, forma, shell) for nome, forme in self.FORME.items() for forma, shell in forme]

    def test_ogni_strada_e_fermata(self):
        for nome, forma, _ in self._forme() + [("solo la regola", *caso) for caso in self.SOLO_LA_REGOLA]:
            for comando in ("kill 3", "pkill -f casa"):
                with self.subTest(strada=nome, forma=forma, comando=comando):
                    self.assertEqual(decidi(forma.replace("@P@", comando)), ("chiedi", regola.MOTIVO_FERMA))
            for comando in ("git reset --hard", "git clean -fd"):
                with self.subTest(strada=nome, forma=forma, comando=comando):
                    self.assertIsNotNone(decidi(forma.replace("@P@", comando)))

    def test_ogni_strada_e_fermata_anche_sulla_cartella_condivisa(self):
        for nome, forma, _ in self._forme():
            for comando in (f"rm -rf {self.CASA}/tools", f"rm -rf \"{self.CASA}/tools\""):
                with self.subTest(strada=nome, forma=forma, comando=comando):
                    self.assertIsNotNone(self._condivisa(forma.replace("@P@", comando)))
            with self.subTest(strada=nome, forma=forma):
                self.assertIsNone(self._condivisa(forma.replace("@P@", "ls /casa")))

    def test_le_strade_partono_davvero(self):
        partono_nelle_shell(self, [(forma.replace("@P@", "git reset --hard"), shell)
                                   for forma, shell in [caso[1:] for caso in self._forme()] + list(self.SOLO_LA_REGOLA)])

    def test_un_testo_che_nessuna_shell_legge_resta_un_dato(self):
        for forma in self.RESTANO_DATI:
            with self.subTest(forma=forma):
                self.assertIsNone(decidi(forma.replace("@P@", "kill 3")))
                self.assertIsNone(self._condivisa(forma.replace("@P@", f"rm -rf {self.CASA}/tools")))
        for comando in ("$ADB kill-server", "$TMUX_BIN kill-session -t x", "$PY -m pytest", "$X", "$@", "echo $X kill",
                        "source <(kubectl completion zsh)", "bash -co", "bash -o", "bash <(", "cat <<E | bash"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))
        self.assertIsNone(self._condivisa("t=$(mktemp); trap 'rm -f \"$t\"' EXIT", cwd=""))

    def test_una_lettura_in_piu_non_ne_toglie_una_vecchia(self):
        """Comandi inventati a caso che una prima stesura del rimedio liberava."""
        self.assertEqual(decidi("bash<<F\n$(fish -c \"ksh -c \"git clean -fd; ls | bash\"\")\nF"),
                         ("chiedi", regola.MOTIVO_PULIZIA))
        self.assertIsNotNone(decidi("cat <<'A'\nl'uso di fish -c \"ksh -c \"git clean -fd; ls\"\"\nA"))
        self.assertEqual(decidi("cat <<'A'\nl'uso di mksh -c \"git reset --hard\"\nA"), rete())
        for comando in ("$(fish -c \"ksh -c \"kill 3; ls\"\")", "$(echo l'a\nmksh -c \"kill 3\")"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("chiedi", regola.MOTIVO_FERMA))
        self.assertEqual(decidi("bash <<E\ncat <<'F'\n$(kill 3\nF\nE"), ("chiedi", regola.MOTIVO_FERMA))  # `$(` aperto
        self.assertIsNotNone(decidi("trap x su -c 'kill 3'"))
        self.assertIsNotNone(decidi("eval $v trap '$v kill 3' EXIT"))  # come prima: nel dubbio si ferma
        for comando in ("echo 'git reset --hard' | bash -- -s", "echo 'git reset --hard' | > f <<< x\nbash",
                        "echo 'git reset --hard' | bash -s -c x"):
            with self.subTest(comando=comando):
                self.assertEqual(decidi(comando), ("blocca", regola.MOTIVO_RESET))
        for forma in ("echo '@P@' | bash", "cat <<'E' | bash\n@P@\nE"):  # le variabili del testo valgono nel testo
            for comando in (f"X={self.CASA}/tools; rm -rf $X", f"dd if=a of={self.CASA}/a"):
                with self.subTest(forma=forma, comando=comando):
                    self.assertIsNotNone(self._condivisa(forma.replace("@P@", comando)))
        # la cartella condivisa: una variabile di una shell lanciata non cambia quella dei comandi letti dopo
        tools = self.CASA + "/tools"
        for comando in (f"ls {tools}; echo 'X=/tmp' | bash; echo $(rm -rf $X)",
                        f"ls {tools}; bash <<E\ncat <<'F'\n$(X=/tmp)\nF\nE\necho $(ls $(rm -rf $X))",
                        f"echo 'X=/tmp' | bash; echo $(rm -rf ${{X:-{tools}}})"):
            with self.subTest(comando=comando):
                self.assertIsNotNone(self._condivisa(comando))

    def test_i_testi_nascosti_in_fondo(self):
        """La cartella condivisa riceve i testi nascosti in righe a parte, e il resto non cambia."""
        casi = {
            "cat <<'E'\nx\nE\nls": "cat <<'E'\nls",
            "cat <<'E' | bash\nls `pwd` x\nE": "cat <<'E' | bash\n: `ls $(pwd) x`",
            "echo ` <<'E' bash\nls (`pwd`)\nE": "echo ` <<'E' bash\n: $(ls \n\npwd\n\n)",
            "echo 'x\nbash -s x <<E\nE": "echo 'x\nbash -s x <<E\nE",
            "cat <<'E' | bash; echo 'a\nls \"b\"\nE": "cat <<'E' | bash; echo 'a\n: `ls b`",
            "cat <<'E' | bash # l'x\nls \"b\"\nE": "cat <<'E' | bash # l'x\n: `ls \"b\"`",
            "cat <<'E' | bash\nX=1\nE": "cat <<'E' | bash\n: `X__fuori=$X`\n: `X__fuori=1`",
            "cat <<'E' | bash\nX=1; rm $X ${X} $XY of=a -X=2\nE":
                "cat <<'E' | bash\n: `X__fuori=$X`\n: `X__fuori=1; rm $X__fuori ${X__fuori} $XY of=a -X=2`",
        }
        for comando, atteso in casi.items():
            with self.subTest(comando=comando):
                self.assertEqual(regola._senza_testi_incorporati(comando), atteso)

    def test_le_due_prove_del_terzo_giudizio_1036(self):
        """`ksh` attaccato al segno, e un comando dentro cinque shell."""
        from shlex import quote
        for comando, risposta in (("git reset --hard", ("blocca", regola.MOTIVO_RESET)),
                                  ("pkill x", ("chiedi", regola.MOTIVO_FERMA))):
            self.assertEqual(decidi(f"ksh<<E\ncat <<'F'\n$({comando})\nF\nE"), risposta)
            for _ in range(5):
                comando = "'bash' -c " + quote(comando)
                with self.subTest(comando=comando):
                    self.assertEqual(decidi(comando), risposta)

    def secondi_per_leggere(self, guarda, testo, volte):
        """Il tempo di processore per leggere `volte` volte lo stesso testo, ogni volta senza ricordi."""
        import time
        spesi = 0
        for _ in range(volte):
            regola._nascosti_nei_testi.cache_clear()
            regola._dati_a_una_shell.cache_clear()
            inizio = time.process_time()
            guarda(testo)
            spesi += time.process_time() - inizio
        return spesi

    def test_i_testi_lunghissimi(self):
        """20.000 segni pieni delle forme nuove, sui due guardiani.

        Ordine S18: niente limite stretto in secondi, perché dipende da quanto è veloce o occupato il computer. Lo stesso
        testo si legge in due modi, uno subito dopo l'altro: dieci pezzi lunghi un decimo e il testo intero. Un guardiano
        sano ci mette da 1 a poco più di 3 volte tanto sull'intero; uno che esplode sui testi lunghi, decine di volte. Vale
        il tempo migliore di più giri, e appena basta ci si ferma. Si prova prima su un testo corto, perché un guardiano
        rotto su quello intero non finirebbe più. Il tetto in secondi serve solo per un blocco vero.
        """
        volte_in_piu, tetto, giri = 6, 60, 3
        for pezzo in ("<(", "<(a b ", "bash <<E\n$(a)\nE\n", "bash <<E\ncat <<'F'\n$(ls)\nF\nE\n", "cat <<'E' | bash\nx\nE\n",
                      "cat <<'E' | bash\n", "$x ", "$x sudo ", "bash -co ", "bash -c bash ", "x | while a; do bash; ",
                      "bash; } <<< 'a\\b' ", "echo a\\b | while x; do bash; done; ", "echo 'x' | . /dev/stdin; ",
                      "eval $x ", "eval $(ls) "):
            for nome, guarda in (("regola", decidi), ("condivisa", self._condivisa)):
                with self.subTest(pezzo=pezzo, guardiano=nome):
                    for lungo in (1000, 20000):
                        testo = (pezzo * lungo)[:lungo]
                        a_pezzi = intero = float("inf")
                        for _ in range(giri):
                            a_pezzi = min(a_pezzi, self.secondi_per_leggere(guarda, testo[:lungo // 10], volte=10))
                            intero = min(intero, self.secondi_per_leggere(guarda, testo, volte=1))
                            if intero < a_pezzi * volte_in_piu:
                                break
                        misura = (f"{lungo} segni: tutto insieme {intero:.2f} secondi, dieci pezzi {a_pezzi:.2f}: "
                                  f"{intero / a_pezzi:.1f} volte")
                        self.assertLess(intero, a_pezzi * volte_in_piu, misura)
                        self.assertLess(intero, tetto, misura)


class FileSenzaAvvisi(unittest.TestCase):
    def test_python_non_avvisa_quando_legge_il_file(self):
        """Quinto giro 945, nota 4: nessuna barra sbagliata nei testi (SyntaxWarning in Python 3.14)."""
        import pathlib
        import warnings
        import tools.comandi_distruttivi_regola as modulo
        sorgente = pathlib.Path(modulo.__file__).read_text(encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            compile(sorgente, modulo.__file__, "exec")


if __name__ == "__main__":
    unittest.main()
