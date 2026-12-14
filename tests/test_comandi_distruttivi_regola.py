import unittest

from tools.comandi_distruttivi_regola import decidi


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
                        "git commit -F - <<EOF\ngit reset --hard\nEOF", "echo ok\ngit reset --soft HEAD~1",
                        "printf 'bash -c' ; ls", "cat <<'FINE'\npkill -f casa\nFINE\nls"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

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
        for comando in ("git commit -F - <<'EOF'\nmessaggio $(git reset --hard)\nEOF",
                        "git commit -F - <<\"EOF\"\nmessaggio `git reset --hard`\nEOF",
                        "git commit -F - <<\\EOF\nmessaggio $(git reset --hard)\nEOF",
                        "git commit -F - <<EOF\nNon usare git reset --hard\nkill del vecchio processo\nEOF",
                        "gh pr create --body-file - <<EOF\nCosta ${PREZZO} e $HOME\ngit clean -fd no\nEOF"):
            with self.subTest(comando=comando):
                self.assertIsNone(decidi(comando))

    def test_dollaro_spezzato_con_la_barra_dentro_il_testo(self):
        """Quarto giro 945, nota 1: bash e zsh riuniscono «$\\» + a capo + «(…)» in «$(…)» e lo eseguono."""
        self.assertEqual(decidi("git commit -F - <<EOF\nmsg $\\\n(git reset --hard)\nEOF")[0], "blocca")
        self.assertEqual(decidi("git commit -F - <<EOF\nmsg $\\\n(git clean -fdx)\nEOF")[0], "chiedi")
        self.assertEqual(decidi("cat <<EOF\n`git re\\\nset --hard`\nEOF")[0], "blocca")
        # Fuori dal testo la shell riunisce le righe senza spazio: «re\\» + a capo + «set» è «reset».
        self.assertEqual(decidi("git re\\\nset --hard")[0], "blocca")
        # Con la parola di fine tra apici la barra resta una barra: è solo testo.
        self.assertIsNone(decidi("git commit -F - <<'EOF'\nmsg $\\\n(git reset --hard)\nEOF"))


class ParolaDiFineDelTestoIncorporato(unittest.TestCase):
    """Quarto giro 945, nota 2: il guardiano legge la parola di fine come la legge la shell (provato con bash e zsh)."""

    def test_parola_con_trattino_o_punto(self):
        self.assertEqual(decidi("cat <<E-OF\nx\nE-OF\ngit reset --hard\nE")[0], "blocca")
        self.assertEqual(decidi("cat <<A.B\nx\nA.B\nkill 3\nA")[0], "chiedi")
        self.assertIsNone(decidi("cat <<E-OF\ngit reset --hard\nE-OF"))

    def test_apici_o_barra_a_meta_parola(self):
        self.assertEqual(decidi("cat <<E'OF'\nx\nEOF\ngit reset --hard\nE")[0], "blocca")
        self.assertEqual(decidi("cat <<E\\OF\nx\nEOF\ngit reset --hard\nE")[0], "blocca")
        # A metà parola un apice rende il testo «tra apici»: $(…) lì dentro è solo testo.
        self.assertIsNone(decidi("git commit -F - <<E'OF'\nmsg $(git reset --hard)\nEOF"))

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
        # Il testo comincia dopo la riga intera: quello che c'è dentro resta testo.
        self.assertIsNone(decidi("cat <<'EOF' \\\n> f.txt\ngit reset --hard\nEOF"))

    def test_riga_di_fine_spezzata_dentro_un_testo_senza_apici(self):
        """Dentro un testo senza apici «EO\\» + a capo + «F» chiude il testo per bash e zsh (anche con <<-)."""
        self.assertEqual(decidi("cat <<EOF\nx\nEO\\\nF\ngit reset --hard\nEOF")[0], "blocca")
        self.assertEqual(decidi("cat <<-EOF\nx\n\tEO\\\nF\nkill 3\nEOF")[0], "chiedi")
        # Con la parola di fine tra apici la barra resta una barra: il testo non si chiude lì.
        self.assertIsNone(decidi("cat <<'EOF'\nx\nEO\\\nF\ngit reset --hard\nEOF"))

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
        # Dentro $(…) messo in un ${…} il testo si apre davvero.
        self.assertIsNone(decidi("echo ${x:-$(cat <<'EOF'\ngit reset --hard\nEOF\n)}"))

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
        # Dopo la «)» che chiude si è ancora nel conto, e dopo il conto un «<<» apre di nuovo un testo.
        self.assertIsNone(decidi("echo $(( (1<<2) + 1 ))\ncat <<'EOF'\ngit reset --hard\nEOF"))
        # Un $( dentro la tonda del conto apre davvero un comando, e lì il testo si apre.
        self.assertIsNone(decidi("echo $(( ($(cat <<'EOF'\ngit reset --hard\nEOF\n)) ))"))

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
