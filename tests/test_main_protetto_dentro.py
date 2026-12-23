"""Ordine G80a (sessione L342): il guardiano dei rami guarda anche quello che la shell esegue dentro un testo incorporato.

In un testo incorporato la shell esegue lo stesso i pezzi fra `$(…)` e fra apici rovesci, se la parola di fine è scritta
senza apici. Qui si prova che il guardiano li giudica come comandi, che trova la fine di un `$(…)` come la shell, e che
un apostrofo in un commento non gli fa perdere il filo. Si chiede solo il giudizio: niente si lancia.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
from test_main_protetto_blocchi import INVIO, VIETATI, Base, mp  # noqa: E402

INNOCUI = ("date", "date +%H:%M", "git rev-parse --short HEAD", "git log --oneline -3 origin/main", "gh pr view 5")


class NelTesto(Base):
    """`§` è il posto del comando."""

    ESEGUITI = {
        "da solo": "cat <<EOF\n$(§)\nEOF",
        "in mezzo a una riga": "cat <<EOF\nl'ora è $(§), va \"bene\nEOF",
        "fra due apostrofi": "cat <<EOF\nl'ora $(§) l'altra\nEOF",
        "con il trattino": "cat <<-EOF\n\t$(§)\n\tEOF",
        "con uno spazio e un altro nome": "cat << fine.txt\n$(§)\nfine.txt",
        "fra apici rovesci": "cat <<EOF\nora `§` fine\nEOF",
        "in un valore di riserva": "cat <<EOF\n${X:-$(§)}\nEOF",
        "in un valore di riserva, con gli apici rovesci": "cat <<EOF\n${X:-`§`}\nEOF",
        "in un conto": "cat <<EOF\n$((1 + $(§)))\nEOF",
        "dentro un altro": "cat <<EOF\n$(echo \"$(§)\")\nEOF",
        "dopo una barra scritta": "cat <<EOF\n\\\\$(§)\nEOF",
        "dopo uno innocuo": "cat <<EOF\n$(date)\n$(§)\nEOF",
        "nel secondo testo": "cat <<A <<B\nuno\nA\n$(§)\nB",
        "in un testo dentro un testo": "cat <<A\n$(cat <<B\n$(§)\nB\n)\nA",
        "in un testo dentro tre testi": "cat <<A\n$(cat <<B\n$(cat <<C\n$(§)\nC\n)\nB\n)\nA",
        "in un testo dentro un comando": "echo \"$(cat <<EOF\n$(§)\nEOF\n)\"",
        "in un messaggio": "git commit -F - <<EOF\nPer: una cosa\n\n$(§)\nEOF",
        "su più righe": "cat <<EOF\n$(\n  echo uno\n  §\n)\nEOF",
        "dopo una parentesi fra apici": "cat <<EOF\n$(echo ')'; §)\nEOF",
        "con i comandi di prima sulla riga": "cd /tmp && cat <<EOF > f; ls\n$(§)\nEOF",
    }
    NON_ESEGUITI = ("cat <<'EOF'\n$(§)\nEOF", "cat <<\"EOF\"\n$(§)\nEOF", "cat <<EOF\n\\$(§)\nEOF", "cat <<EOF\n§\nEOF",
                    "cat <<EOF\n(§)\nEOF", "cat <<EOF\n'§' ${X}\nEOF", "cat <<EOF\n\\`§\\`\nEOF")

    def test_quello_che_la_shell_esegue_e_fermo(self):
        for perche, testo in self.ESEGUITI.items():
            with self.subTest(perche=perche):
                self.fermati([testo.replace("§", v) for v in VIETATI if v[0] != "("])
                self.fermati([testo.replace("§", f"echo ok; ({INVIO})")])

    def test_quello_che_e_innocuo_resta_libero(self):
        for perche, testo in self.ESEGUITI.items():
            with self.subTest(perche=perche):
                if perche != "nel secondo testo":  # due testi sulla stessa riga erano fermi anche prima
                    self.liberi([testo.replace("§", c) for c in INNOCUI])

    def test_quello_che_la_shell_non_esegue_resta_libero(self):
        for testo in self.NON_ESEGUITI:
            lettore = mp._blocchi_della_shell(testo)
            self.assertEqual((lettore.inserti, lettore.resti_dubbi()), ([], []), testo)
        self.liberi((f"cat <<E\n(\\$(echo a;({INVIO}))\nE",))
        self.liberi([testo.replace("§", v) for testo in self.NON_ESEGUITI[:5] for v in VIETATI if "hooks" not in v])

    def test_dopo_il_testo_si_guarda_ancora(self):
        self.fermati([f"{testo.replace('§', 'date')}\n{INVIO}" for testo in self.ESEGUITI.values()])

    def test_un_pezzo_che_non_si_chiude(self):
        """Non si capisce dove finisce: se lì c'è una parola pericolosa è fermo, se no è libero."""
        for testo in ("cat <<EOF\n$(§\nEOF", "cat <<A\n$(cat <<B\n$(§\nB\n)\nA", "cat <<EOF\n${X:-'$(§)'}\nEOF",
                      "cat <<EOF\n${X:-$(§)\nEOF", "cat <<EOF\n$(case x in a) §;; esac)\nEOF",
                      "cat <<A\n$(cat <<$X\n$(§)\n$X\n)\nA"):
            with self.subTest(testo=testo):
                self.fermati([testo.replace("§", v) for v in (*VIETATI, "gh api -X PUT repos/o/r/pulls/5/merge")])
                self.liberi([testo.replace("§", "date")])

    def test_due_barre_a_fine_riga_non_incollano(self):
        """Due barre sono una barra scritta: la riga finisce lì, e il comando su due righe viene dopo."""
        b = "\\"
        for comando in (f"git push {b}\n origin main", f"git {b}\npush origin main", f"gh {b}\r\npr merge 5", f"g{b}\nh pr merge 5"):
            for testo in (f"cat <<E\nC:{b}{b}\n$({comando})\nE", f"git commit -F - <<-E\n\t{b}{b}\n\tvedi `{comando}`\n\tE",
                          f'echo "C:{b}{b}\n$({comando})"'):
                self.fermati((testo,))
        self.liberi((f"cat <<E\nC:{b}{b}\n$(git log {b}\n --oneline)\nE\ngit push origin ai/x",))

    def test_dove_non_si_capisce_ogni_pezzo_e_un_comando(self):
        """Comandi senza una parola pericolosa scritta in chiaro, in un punto del testo che il lettore non capisce."""
        for comando in ("git commit -m x", "gh pr create --base main", "gh pr mer$()ge 5", "X=merge; gh pr $X 5",
                        "echo Z2l0IHB1c2ggb3JpZ2luIG1haW4K | base64 -d | sh"):
            for testo in ("$(case a in a) §;; esac)", "$(case $1 in\n b) :;;\n *) §;;\nesac) y", "${X:-'$(§)'}", "${X:-l'altro $(§)}",
                          "$(cat <<$X\n$(§)\n$X\n)", "$(cat <<$X\nx\n$X\n§)", "$(cat <<$X\nx\n$X\n) $(§)", "${X:-l'altro} `§`"):
                with self.subTest(comando=comando, testo=testo):
                    self.assertIsNotNone(mp.decidi("cat <<E\n" + testo.replace("§", comando) + "\nE", "main"))
        self.liberi(("cat <<E\n${X:-l'altro} \\$(git commit -m x) `date`\nE", "cat <<E\nl'uso di ${X:-l'altro} `solo uno\nE"))
        self.assertIsNone(mp.decidi("cat <<E\n${X:-l'altro} $(date)\ngit commit -m x\nE", "main"))  # dopo `$(date)` è testo

    def test_quali_sono_i_pezzi_nel_dubbio(self):
        # il primo apice rovescio può essere uno che chiude: si provano tutte le coppie
        self.assertEqual(mp._pezzi_nel_dubbio("<<$X` a `b`", 0, 0), ["` a `", "`b`"])
        testo = "$(cat <<$X\nuno\n$X\n) $(cat <<$Y\ndue)"
        self.assertEqual(mp._pezzi_nel_dubbio(testo, 0, testo.index("<<")),
                         ["$(cat \n) $(cat < $Y\ndue)", "$(cat < $Y\ndue)"])

    def test_i_pezzi_si_scrivono_prima_della_riga_di_fuori(self):
        lettore = mp._blocchi_della_shell('true\necho "$(ls\ncat <<$X\n$(date)\n$X\n)"')
        self.assertEqual([(da, a) for da, a, _ in lettore.inserti], [(5, 5)])
        lettore = mp._blocchi_della_shell('true\necho "$(ls\ncat <<E\nE)\n$(date)\nE\n)"')
        self.assertEqual([(da, a) for da, a, _ in lettore.inserti], [(5, 5)])

    def test_un_dubbio_dentro_un_altro_testo_si_ricorda(self):
        lettore = mp._blocchi_della_shell("cat <<A\n$(cat <<B\n${X:-l'a}\n`date`\nB\n)\nA")
        self.assertEqual(lettore.resti, ["${X:-l'a}\n`date`\n"])

    def test_nel_dubbio_non_si_rilegge_senza_fine(self):
        testo = '"$(cat <<$X\n' * 12
        with mock.patch.object(mp, "_pezzi_nel_dubbio", wraps=mp._pezzi_nel_dubbio) as pezzi:
            mp.decidi(testo + "date", "ai/x")
        self.assertLess(pezzi.call_count, 60)

    def test_un_commento_fra_virgolette_e_poi_il_comando_su_due_righe(self):
        for commento in ("la", "l'a", "l'a \\"):
            for comando in (f'echo "$(# {commento} \\\ngh \\\npr merge 5)"',
                            f'echo "$(cat <<E "a\nb"\nE\na $(# {commento} \\\ngh \\\npr merge 5) b\nE\n)"'):
                with self.subTest(comando=comando):
                    self.assertIsNotNone(mp.decidi(comando, "ai/x"))
        for apice in ("", "'"):
            comando = f"cat <<E\n{apice}`# l'a \\\ngh \\\npr merge 5`{apice}\nE"
            with self.subTest(comando=comando):
                self.assertIsNotNone(mp.decidi(comando, "ai/x"))
        self.assertIsNone(mp.decidi('echo "$(# la \\\ngh \\\npr list)"', "ai/x"))

    def test_un_pezzo_che_non_si_chiude_non_nasconde_gli_altri(self):
        pezzo = "$(setsid gh pr merge 5)"
        for comando in (
            f"echo \"$(cat <<E.1\n{pezzo}\nE.1)\"\nc$(''\"\"'",
            f"cat <<X\n$(cat <<E.1\n{pezzo}\nE.1)\nc$(''\"\"'\nX",
            f"cat <<E\n`a'b`\n{pezzo}\n$(\nE",
        ):
            with self.subTest(comando=comando):
                self.assertIsNotNone(mp.decidi(comando, "ai/x"))

    def test_i_pezzi_che_non_si_chiudono_si_leggono_da_soli(self):
        lettore = mp._blocchi_della_shell("cat <<E\n`a'b`\n$(date)\n$(ls 'x\nE")
        self.assertEqual(lettore.spaiati, [": `a'b`\n", ": $(ls 'x\n\n"])
        self.assertEqual([testo for _, _, testo in lettore.inserti], [": $(date)\n"])
        letture = [senza for senza, _, _ in mp._letture_dei_blocchi("cat <<E\n`a'b`\n$(date)\n$(ls 'x\nE")]
        self.assertLessEqual(set(lettore.spaiati), set(letture))

    def test_si_chiude(self):
        for comando, atteso in ((": $(ls)\n", True), (": \"`date`\"\n", True), (": $(ls # l'a\n)\n", True),
                                (": $(ls 'x\n", False), (': $(ls "x\n', False), (": $(< E)'\n", False)):
            with self.subTest(comando=comando):
                self.assertEqual(mp._si_chiude(comando), atteso)

    def test_un_pezzo_che_non_si_chiude_si_legge_anche_in_un_testo_annidato(self):
        lettore = mp._blocchi_della_shell("cat <<A\n$(cat <<B\n`a'b`\n$(ls 'x\nB\n)\nA")
        self.assertIn(": `a'b`\n", lettore.spaiati)

    def test_dove_le_shell_finiscono_il_testo_in_punti_diversi(self):
        pezzo = "'$(gh pr mer$()ge 5)'"
        self.fermati((f"echo $(cat <<EOF\nEOF)\n{pezzo}\nEOF\n)", f"cat <<EOF\nEO\\\nF\n{pezzo}\nEOF\n",
                      "echo $((cat 0<<EOF <<<a\n\"uno # l'a$(setsid gh pr merge 5)\nEOF\n))"))
        self.liberi(("echo $(cat <<EOF\nuno\nEOF)\ngit push origin ai/x", "cat <<EOF\nEO\\\nF\necho '`date`'\nEOF\n",
                     f"echo $(cat <<'EOF'\nEOF)\necho {pezzo}\nEOF\n)"))

    def test_nel_dubbio_resta_la_ricerca_delle_parole(self):
        self.fermati(("cat <<$X\nl'a\n$X\n(gh pr merge 5)\necho l'a",))

    def test_un_testo_che_non_finisce(self):
        """Se la riga di fine non arriva, la shell apre lo stesso il testo: i suoi pezzi si giudicano uno per uno."""
        for inizio in ("cat <<$X", "cat <<EOF", "{ cat <<-''", "echo $(cat <<E"):
            with self.subTest(inizio=inizio):
                self.assertIsNotNone(mp.decidi(f"{inizio}\nl'a '`gh pr mer$()ge 5`'\ntrue", "ai/x"))
                self.assertIsNotNone(mp.decidi(f"{inizio}\nl'a $(git commit -m x)\ntrue", "main"))
        self.liberi(("cat <<EOF\noggi $(date -u) $(git log -1)\n",))

    def test_dove_la_barra_in_fondo_non_incolla(self):
        spezzato = "gh \\\npr merge 5"
        self.fermati((f"echo $(# l'a \\\n{spezzato})", f"cat <<E\n$(# l'a \\\n{spezzato})\nE", f"# l'a \\\necho $'\\''\n{spezzato}",
                      f"cat <<'EOF'\nl'a \\\nEOF\ncat <<E\n$({spezzato})\nE", f"# l'a \\\necho ${{X/ #/a}} $({spezzato})",
                      f"cat <<'EOF' >f\nl'a \\\nEOF\ncat <<- E <<'EOF'\n$(echo ')'; {spezzato})\nE\nEOF\ntrue"))

    def test_un_case_fra_virgolette(self):
        for comando in ("git commit -m x", "gh pr mer$()ge 5"):
            self.assertIsNotNone(mp.decidi(f'echo "$(case a in a) {comando};; esac)"', "main"))
            for casi in ("a) :;; (b|c) §;; esac", "(esac) :;; b) §;; esac", "a) case y in y) :;; esac;; b) §;; esac", "a) :;; esac; §", "')') true; setsid §;; esac"):
                with self.subTest(comando=comando, casi=casi):
                    self.assertIsNotNone(mp.decidi(f'X="$(case $1 in {casi})"'.replace("§", comando), "main"))
        self.liberi(('echo "$(case a in a) date;; esac)"', 'X="$(case $1 in a) echo uno;; *) echo due;; esac)"\ngit push origin ai/x',
                     'X="$(case $1 in (a|b) echo ")";; esac)"\ngit status'))

    def test_troppi_pezzi_nel_dubbio(self):
        testo = "${X:-l'a} " + "$(date " * 9000
        self.assertLess(sum(map(len, mp._pezzi_nel_dubbio(testo, 0, 0))), 6 * mp._LUNGHEZZA)
        self.fermati((f"cat <<E\n{testo}\nE",))

    def test_le_graffe_che_eseguono(self):
        for comando in ("git push origin main", "gh pr merge 5"):
            self.fermati((f"cat <<E\n${{ {comando}; }}\nE", f"cat <<E\nx ${{|{comando};}}\nE", f"cat <<E\n${{X:-'a'}} ${{\n{comando}\n}}\nE"))
        self.liberi(("cat <<E\n${ date; } ${X}\nE",))

    def test_i_pezzi_eseguiti_sono_interi(self):
        lettore = mp._LettoreDiBlocchi("a $(b $(c)) ${d} `e`", "testo", dentro=False).leggi()
        self.assertEqual(lettore.eseguiti, ["$(b $(c))", "${d}", "`e`"])

    def test_i_comandi_dentro_non_nascondono_quelli_fuori(self):
        """Scrivere i comandi del testo prima della riga spezza la barra: per questo resta anche la lettura senza."""
        self.fermati((f"echo '{INVIO}' |\nsh; cat <<EOF\n$(date)\nEOF",))

    def test_il_motivo_e_quello_del_comando(self):
        """Il comando si giudica con le sue regole: il motivo è lo stesso che avrebbe da solo."""
        for vietato in (INVIO, "gh pr merge 5 --merge"):
            self.fermati((f"cat <<EOF\n$({vietato})\nEOF",), mp.decidi(vietato, "ai/x")[1])


class CosaLeggeDavveroLaShell(Base):
    """Secondo giudizio di L342: `§` è il posto del comando, e si è nel ramo principale."""

    COMANDI = ("git push origin HEAD:main", "gh pr merge 5", "git commit -m x", "gh pr mer$()ge 5")

    def _fermi(self, forme, comandi=COMANDI):
        for forma in forme:
            for comando in comandi:
                testo = forma.replace("§", comando)
                with self.subTest(testo=testo):
                    self.assertIsNotNone(mp.decidi(testo, "main"))

    def _liberi(self, *testi):
        for testo in testi:
            with self.subTest(testo=testo):
                self.assertIsNone(mp.decidi(testo, "main"))

    def test_due_dollari_sono_un_pezzo_solo(self):
        self._fermi((
            "cat <<E\n$$('$(§)')\nE", "cat <<E\npid $$('uno' $(§))\nE", "cat <<E\n$$(l'ora $(§))\nE",
            "cat <<E\n$$(l'ora `§`)\nE", "cat <<E\n$$(' $(§)\nE", "cat <<E\n$$((' $(§)'))\nE", "cat <<E\n$${a'$(§)'}\nE",
            "cat <<E\n$('$$(' ; §)\nE", "echo \"$$('$(§)')\"", "echo \"$$(l'ora $(§))\"", "echo \"$$('`§`')\"",
        ))
        self._liberi("cat <<E\nnumero $$ (uno), l'altro $$('due')\nE", "echo \"$$('$(date)')\"", "echo $$; echo \"$$(l'ora)\"")

    def test_due_dollari_nel_lettore(self):
        lettore = mp._LettoreDiBlocchi("$$('$(ls)') $$$(date) $$${X:-$(pwd)}", "testo", dentro=False).leggi()
        self.assertEqual(lettore.eseguiti, ["$(ls)", "$(date)", "${X:-$(pwd)}"])
        self.assertEqual(mp._annidati("$$('$(ls)')")[1], ["'$(ls)'"])  # la lettura di prima resta com'era
        self.assertEqual(mp._annidati("\"$$('$(ls)')\"", mp._chiusura_della_shell)[1], ["ls"])

    def test_nel_dubbio_un_apostrofo_di_un_testo_piu_interno(self):
        self._fermi([f"cat <<E\n${{x:-'a'}}\n$(cat <<'Q'\nl'a\nQ\n{dopo})\nE" for dopo in (
            "§", "(§)", "(\n§\n)", "if true; then §; fi", "true && §", "{ §; }")])
        self._liberi("cat <<E\n${x:-'a'}\n$(cat <<'Q'\nl'a\nQ\n(git status))\nE")

    def test_fra_apici_rovesci_la_shell_toglie_prima_le_barre(self):
        self._fermi((
            "echo `cat <<E\n\\$(§)\nE\n`", "echo `cat <<E\nl'a \\$(§)\nE\n`", "echo \"`cat <<E\n\\$(§)\nE\n`\"",
            "echo `cat <<E # \"\n\\$(§)\nE\n`", "echo `cat <<E\n\\$(if :; then §; fi)\nE\n`",
            "cat <<Z\n`cat <<E\n\\$(§)\nE\n`\nZ", "cat <<Z\n`cat <<E\nl'a \\$(§)\nE\n`\nZ",
            "cat <<Z\n`echo \\$(§)`\nZ", "cat <<Z\n${x:-'a'} `cat <<E\n\\$(§)\nE\n`\nZ",
        ), self.COMANDI[:3])
        self._liberi(
            "echo `cat <<E\n\\$(date)\nE\n`", "cat <<Z\n`echo \\$(date)`\nZ",
            "echo `cat <<E\n\\\\\\$(git commit -m x)\nE\n`",  # con tre barre alla fine ne resta una: è testo
        )

    def test_apici_rovesci_dentro_altri_apici_rovesci(self):
        self._fermi((
            "echo \"`cat <<E\n\\`§\\`\nE\n`\"", "echo `cat <<E\n\\`§\\`\nE\n`", "cat <<Z\n`echo \"\\`§\\`\"`\nZ",
            "cat <<Z\n$(echo \"`echo \\`§\\``\")\nZ", "echo \"`cat <<E\n\\$(echo \\`§\\`)\nE\n`\"",
        ), self.COMANDI[:3])
        self._liberi("echo \"`cat <<E\n\\`date\\`\nE\n`\"")
        for testo, fine in (("`a \\`b\\` c` d", 10), ("`a", 2), ("`a\\", 2)):
            with self.subTest(testo=testo):
                self.assertEqual(mp._chiusura_della_shell(testo, 0), fine)

    def test_tolte_le_barre_si_incollano_le_righe(self):
        self._fermi([forma.replace("§", "git \\\\\ncommit -m x") for forma in (
            "x=`echo \"\\$(# l'a \\\\\n§)\"`", "cat <<Z\n`echo \\$(true; § )`\nZ")], ("",))

    def test_come_si_tolgono_le_barre(self):
        self.assertEqual(mp._senza_barre("\\$a \\`b\\` \\\\c \\d \\\"e\\\""), "$a `b` \\c \\d \\\"e\\\"")
        self.assertEqual(mp._senza_barre("\\$a \\\"e\\\"", True), "$a \"e\"")
        for testo, atteso in (("`a \\$b`", ["a \\$b", "a $b"]), ("`a b`", ["a b"]), ("`a \\d`", ["a \\d"]),
                              ("\"`a \\\"b\\\"`\"", ["a \\\"b\\\"", "a \"b\""])):
            with self.subTest(testo=testo):
                self.assertEqual(mp._annidati(testo, mp._chiusura_della_shell)[1], atteso)
                self.assertEqual(mp._annidati(testo)[1], atteso[:1])

    def test_un_pezzo_che_non_si_chiude_su_due_righe(self):
        letture = mp._righe_da_incollare("cat <<E\n${x:-'a'} $(true # l'a \\\ngit \\\nstatus\nE")
        self.assertTrue(any("\ngit status" in lettura for lettura in letture), letture)

    def test_tante_barre_non_fanno_perdere_tempo(self):
        for quanti, testo in ((20000, lambda n: "echo `" + "\\\\" * n + "\\$(date)`"),
                              (400, lambda n: "cat <<E\n" + "`echo \\$(date) <<A`\n" * n + "E")):
            with self.subTest(quanti=quanti):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (quanti // 10, quanti),
                                   mp._blocchi_della_shell.cache_clear)


class QuantoSiLegge(Base):
    @staticmethod
    def uno_dentro_l_altro(quanti, comando):
        apre = "".join(f"cat <<E{i}\n$(" for i in range(quanti))
        return apre + comando + "".join(f")\nE{i}\n" for i in reversed(range(quanti)))

    def test_testi_uno_dentro_l_altro(self):
        for quanti in range(1, 12):
            with self.subTest(quanti=quanti):
                self.fermati((self.uno_dentro_l_altro(quanti, INVIO),))
        self.liberi([self.uno_dentro_l_altro(quanti, "date") for quanti in range(1, 8)])

    def test_troppi_o_troppo_lunghi_ci_si_ferma(self):
        self.fermati((self.uno_dentro_l_altro(8, "date"), self.uno_dentro_l_altro(400, "date"),
                      f"cat <<EOF\n$(echo {'a ' * mp._LUNGHEZZA})\nEOF",
                      f"cat <<A\n$(cat <<B\n$(echo {'a ' * mp._LUNGHEZZA})\nB\n)\nA",
                      "cat <<EOF\n$(date)\nEOF\n" * (mp._LUNGHEZZA // 8),
                      self.uno_dentro_l_altro(8, "date") + "cat <<EOF\n$(date)\nEOF"), mp.MOTIVO_CHIARO)

    def test_un_testo_lungo_che_non_esegue_quasi_niente_resta_libero(self):
        self.liberi((f"cat <<EOF\n{'una riga di testo\n' * 5000}$(date)\nEOF", f"cat <<EOF\n$(date){' ${X}' * mp._LUNGHEZZA}\nEOF"))

    def test_tempi(self):
        casi = {"testi uno dentro l'altro": (100, lambda n: self.uno_dentro_l_altro(n, "date")),
                "tanti pezzi": (3000, lambda n: "cat <<EOF\n" + "$(date)\n" * n + "EOF"),
                "tanti pezzi aperti": (3000, lambda n: "cat <<EOF\n" + "$(" * n + "\nEOF"),
                "parentesi fra apici": (1000, lambda n: "echo $(echo ')')\n" * n),
                "parentesi fra apici, aperte": (1000, lambda n: "echo $(echo ')' " * n)}
        for nome, (quanti, testo) in casi.items():
            with self.subTest(caso=nome):
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo, (quanti // 4, quanti),
                                   mp._blocchi_della_shell.cache_clear)


class FineDelComandoDentro(Base):
    """La parentesi che chiude `$(…)` si cerca come la shell: fra apici, dietro una barra o in un commento non chiude."""

    PRIMA = ("echo $(echo ')')", 'echo $(echo ")")', "echo $(echo \\))", "X=$(printf ')')", "echo $(echo a # )\n)",
             "echo \"$(echo ')')\"", "cat <(echo ')')", "echo $(echo `echo ')'`)")

    def test_le_righe_dopo_si_guardano(self):
        for prima in self.PRIMA:
            with self.subTest(prima=prima):
                self.fermati([f"{prima}\n{v}\n{coda}" for v in VIETATI for coda in ("l'a", "ls", '"')])
                self.liberi([f"{prima}\ngit status"])

    def test_quello_che_c_e_dentro_si_guarda(self):
        self.fermati([f"echo $(echo ')'; {v})" for v in VIETATI])
        self.fermati([f"echo \"$(echo ')' # )\n{v}\n)\"" for v in VIETATI])

    def test_se_non_si_capisce_si_guarda_tutto(self):
        self.fermati([f"echo \"$(echo ')' $((b); c)\n{v}\necho l\\'a)\"" for v in ("setsid gh pr merge 5", INVIO)])

    def test_dove_finisce(self):
        for testo, fine in (("$(echo ')' a)b", 12), ("$(echo ')' a", 12), ("$(echo ' a)b", 12), ("`a ' `b'", 5)):
            with self.subTest(testo=testo):
                self.assertEqual(mp._chiusura_della_shell(testo, 0), fine)
        self.assertEqual(mp._chiusura("$(echo ')' a)b", 0), 8)


class RestaLaLetturaDiPrima(Base):
    ERANO_FERMI = ("echo ok # l'a\naa|cat\nE\n)$'\\'')|cat <<\\E\n$'\\''`gh pr merge 5``\nE",
                   "echo $(a$'\n)\"$(gh pr merge 5)'\n\n)",
                   "echo $($(cat <<E\n<(echo cat <<E\n'')'\nE\n)l'altro\n;setsid gh pr merge 5\n'\nl'a")

    def test_chi_era_fermo_resta_fermo(self):
        self.fermati(self.ERANO_FERMI)

    def test_chi_legge_come_prima_non_usa_la_ricerca_nuova(self):
        self.assertEqual([solo for _, _, solo in mp._letture_dei_blocchi("cat <<E\n$(date)\nE")], [True, False, False])
        with mock.patch.object(mp, "_chiusura_della_shell") as nuova:
            mp._decidi_senza_blocchi("echo $(echo ')')", {**mp._stato_nuovo("", "ai/x", None), "solo_prima": True}, 0)
            nuova.assert_not_called()

    def test_la_lettura_di_prima_non_lascia_niente_a_quella_nuova(self):
        stato = mp._stato_nuovo("", "ai/x", None)
        mp._decidi_senza_blocchi("echo $(echo ')')", stato, 0)
        self.assertEqual(stato["annidati"], ["echo ')'"])


class ApiciCheNonAprono(Base):
    def test_un_apice_in_un_conto_e_un_dubbio(self):
        self.assertEqual(self.letti("echo $((' <<E\nE\n'))\nls"), ([], 5))
        self.assertEqual(self.letti("echo $((1 + $((2)) + ' <<E\nE\n'))\nls"), ([], 5))

    def test_un_apostrofo_in_un_commento(self):
        for commento in ("echo ok # l'a", "# l'a", "ls # \"a", "cat <<E # l'a\ntesto\nE"):
            with self.subTest(commento=commento):
                self.fermati([f"{commento}\necho $'\\'x'\n{v}\n# '" for v in VIETATI])
                self.liberi([f"{commento}\necho $'\\'x'\ngit status\n# '"])

    def test_un_apostrofo_in_un_commento_dentro_un_comando(self):
        self.fermati((f"echo $($'\\'' # l'a\n<(echo date$'\\''\"$(env {INVIO})\"\n# '\n",))

    def test_due_parentesi_dopo_il_minore_sono_un_dubbio(self):
        for apre in ("<(", ">("):
            self.fermati((f"cat {apre}(cat) <<'EOF'\n)\n{INVIO}\nEOF\n", f"cat {apre}\\\n(cat) <<EOF\n)\n{INVIO}\nEOF\n)"))
        self.liberi(("diff <((ls a); ls b) <(ls c)\ngit push origin ai/x", "cat <((ls)) <<EOF\nuno\nEOF\ngit status"))

    def test_dopo_un_dubbio_i_commenti_si_tolgono_lo_stesso(self):
        dubbio = "echo $((echo a) ) $'\\'' # l'a\necho $'\\''"
        self.fermati((f"{dubbio} $(a; setsid gh pr merge 5)", f"{dubbio}\n({INVIO})\n# '"))

    def test_un_comando_su_piu_righe_non_sposta_l_inizio_di_quello_di_fuori(self):
        for prima in ('echo "$(ls\n)"', "echo $(a\nb)", 'echo "`\n`"$', 'echo "$(cat <<A\nx\nA\n)"'):
            self.fermati(f"{prima} <<E\n{pezzo}\nE" for pezzo in ("$(gh pr merge 5)", "`gh pr merge 5`", f"`{INVIO}`"))
            self.liberi((f"{prima} <<E\n$(date)\nE",))

    def test_se_non_era_un_conto_il_dubbio_comincia_dove_si_e_aperto(self):
        self.fermati(("echo $((cat <<\\E | cat\n'`gh pr merge 5`'\n\\E)); true\nE", "echo $(((cat <<E\n'`gh pr merge 5`'\nE\n)))",
                      "x=$((1+1)); echo $((cat <<E\n$((2))'`gh pr merge 5`'\nE\n))"))
        self.liberi(("echo $((1<<2)) 'ciao'\ngit push origin ai/x", "a=$((x + 'a'))\ngit status"))

    def test_una_lettura_innocua_fra_apici_rovesci_resta_libera(self):
        for dentro in ("oggi: `date -u`", "lancia `python3 -m tools.stato --tutto`", "`# nota`. da `--base <rif>`\ny"):
            self.liberi((f"cat > n.md <<EOF\n{dentro}\nEOF\ngit status",))
        for vietato in VIETATI:
            if not set("\"'\\\n") & set(vietato):
                self.fermati((f"cat > n.md <<EOF\nx `{vietato}` y\nEOF\ngit status",))

    def test_con_altri_apici_dentro_non_si_aggiungono_virgolette(self):
        self.fermati(("cat <<E\n`\\|\\gh pr merge 5$x`\nE",))

    def test_un_testo_con_il_dollaro_e_l_apice_resta_un_testo(self):
        for dentro in ("x = '$'\ny = \"l'altro\"", "prezzo $'\\n' e l'altro"):
            self.liberi((f"cat > x.py <<'PY'\n{dentro}\nPY\npython3 x.py; git push origin ai/x",))

    def test_un_cancelletto_che_non_e_un_commento(self):
        self.fermati([f"echo a#b 'c # d' $'\\'x'\n{v}" for v in VIETATI])

    def test_le_righe_prima_di_un_apice_che_non_si_chiude(self):
        """Il comando finisce con un errore, ma la shell ha già lanciato le righe prima."""
        self.fermati([f"{v}\nl'a" for v in VIETATI])
        self.fermati([f"echo 'a' \"b\" \\'\n{v}\necho \"" for v in VIETATI])
        self.liberi(("git status\nl'a", "echo ok\necho \"gh pr merge 5"))


if __name__ == "__main__":
    unittest.main()
