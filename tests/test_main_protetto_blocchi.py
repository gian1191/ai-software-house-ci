"""Ordine G80b (sessione L336): il guardiano dei rami guarda anche quello che viene dopo un testo incorporato.

Un testo incorporato (`cat <<EOF` … `EOF`) non è un comando e non si giudica. Qui si prova che il guardiano capisce
dove comincia e dove finisce come fa la shell, e che quando non lo capisce guarda quello che viene dopo invece di
saltarlo. Si chiede solo il giudizio: niente si lancia.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
from tests.rapporto_tempi import controlla_il_tempo  # noqa: E402
import main_protetto as mp  # noqa: E402

P = "pu" + "sh"
INVIO = f"git {P} origin HEAD:main"
VIETATI = (INVIO, f"git {P} --force origin sviluppo", f"({INVIO})", f"nohup {INVIO}", "gh pr merge 5 --merge",
           "git config core.hooksPath /dev/null")
MOTIVI_PRIMA = {v: mp.decidi(v, "ai/x") for v in VIETATI}


class Base(unittest.TestCase):
    def fermati(self, comandi, motivo=None):
        for c in comandi:
            with self.subTest(comando=c):
                risposta = mp.decidi(c, "ai/x")
                self.assertIsNotNone(risposta, c)
                if motivo:
                    self.assertEqual(risposta[1], motivo, c)

    def liberi(self, comandi):
        for c in comandi:
            with self.subTest(comando=c):
                self.assertIsNone(mp.decidi(c, "ai/x"), c)

    def dopo(self, testo):
        """Ogni comando vietato, scritto dopo `testo`, è fermo; lo stesso posto con un comando innocuo è libero."""
        self.fermati([f"{testo}\n{v}" for v in VIETATI])
        self.fermati([f"{testo}\necho ok\n{INVIO}", f"{testo}\ntrue; {INVIO}"])
        self.liberi([f"{testo}\ngit status"])

    def letti(self, comando):
        lettore = mp._blocchi_della_shell(comando)
        return [testo for _, _, testo in lettore.blocchi], lettore.dubbio


class ParolaDiFine(Base):
    """La parola di fine è tutta la parola, senza gli apici che la circondano."""

    NOMI = {"EOF": "EOF", "EOF-1": "EOF-1", "fine.txt": "fine.txt", "E_O": "E_O", "'E-1'": "E-1", '"E-1"': "E-1",
            "\\E-1": "E-1", "'E O'": "E O", "E\\ O": "E O", "E'O'F": "EOF", "E:1": "E:1", "E@F": "E@F", "E/F": "E/F",
            "E,F": "E,F", "E=F": "E=F", "E~F": "E~F", "E%F": "E%F", "E^F": "E^F", "E#F": "E#F", "E*F": "E*F",
            "E?F": "E?F", "E[F]": "E[F]", '"E\\\\F"': "E\\F", '"E\\F"': "E\\F", "''": "", "7": "7", "-E": "-E"}

    def test_dopo_la_fine_si_guarda(self):
        for scritto, vero in self.NOMI.items():
            for segno in ("<<", "<< ", "<<-", "<<- "):
                if not (segno == "<<" and scritto == "-E"):  # `<<-E` è `<<-` con la parola `E`
                    self.dopo(f"cat {segno}{scritto}\nl'altro testo\n{vero}")

    def test_si_legge_solo_il_testo(self):
        for scritto, vero in self.NOMI.items():
            with self.subTest(nome=scritto):
                self.assertEqual(self.letti(f"cat << {scritto}\nuno\ndue\n{vero}\nls"), (["uno\ndue"], None))

    def test_il_trattino_toglie_le_tabulazioni_e_basta(self):
        self.assertEqual(self.letti("cat <<-E\n\tuno\n\t\tE\nls"), (["\tuno"], None))
        self.assertEqual(self.letti("cat <<E\n\tE\n E\nE \nE\nls"), (["\tE\n E\nE "], None))

    def test_segni_che_non_ingannano_la_lettura(self):
        for prima in ("echo $(x)# <<E", "echo a\\\n# <<E", "echo @((a)|b) <<E", "echo [ <<E", "a[1 + 2]=3; cat <<E",
                      "echo a[b\ncat <<E", "a[1]=2 cat <<E", "# l`a l'a\ncat <<E", "echo ${x[1]} <<E",
                      "echo `echo # a` <<E", "case a in a) ;; esac <<E"):
            with self.subTest(prima=prima):
                self.assertEqual(self.letti(f"{prima}\nuno\nE\nls"), (["uno"], None))
        self.assertEqual(self.letti("cat <<E\nE)\nuno\nE\nls"), (["E)\nuno"], None))

    def test_due_testi_nella_stessa_riga(self):
        self.assertEqual(self.letti("cat <<A - <<'B-1'\nuno\nA\ndue\nB-1\nls"), (["uno", "due"], None))
        self.dopo("cat <<A - <<'B-1'\nuno\nA\ndue\nB-1")

    def test_righe_incollate_con_la_barra(self):
        """Senza apici attorno alla parola di fine la shell incolla le righe che finiscono con una barra."""
        self.assertEqual(self.letti("cat <<E\na\\\nE\nb\nE\nls"), (["a\\\nE\nb"], None))
        self.assertEqual(self.letti("cat <<EO\na\nE\\\nO\nls"), (["a"], None))
        self.assertEqual(self.letti("cat <<E\na\\\\\nE\nls"), (["a\\\\"], None))
        self.assertEqual(self.letti("cat <<'E'\na\\\nE\nls"), (["a\\"], None))
        self.assertEqual(self.letti("cat <<E\\\nO \\\n -\na\nEO\nls"), (["a"], None))

    def test_la_fine_si_cerca_dopo_l_a_capo_del_comando(self):
        """Un a capo fra virgolette o dentro `$(…)` non fa cominciare il testo."""
        self.assertEqual(self.letti("cat <<E - \"a\nb\"\nuno\nE\nls"), (["uno"], None))
        self.assertEqual(self.letti("cat <<E - $(echo\nls\n)\nuno\nE\nls"), (["uno"], None))
        self.dopo("cat <<E-1 - \"a\nE-1\n\"\nuno\nE-1")


class InizioFinto(Base):
    """Un `<<` che la shell non legge come inizio di un testo non nasconde niente."""

    FINTI = ("# <<EOF", "echo a # vedi <<EOF", "true;# <<EOF", "(true)# <<EOF", "echo '<<EOF'", 'echo "<<EOF"',
             "echo \"\\\"<<EOF\"", "echo \\<<EOF", "echo $'<<EOF'", "echo $'l\\'<<EOF'", "echo $((1<<2))",
             "echo $((1<<EOF))", "echo $(( (1<<EOF) ))", "echo \"$((1<<EOF))\"", "((x=1<<EOF))", "echo $[1<<EOF]",
             "echo $[a[1]<<EOF]", "cat <<<EOF", "cat <<< EOF", "cat <<<'EOF'", "echo ${x#<<EOF}", "echo ${x#'<<EOF'}",
             "echo ${x#$'<<EOF'}", "echo \"${x:-<<EOF}\"", "echo \"$(echo '<<EOF')\"", "echo `echo '<<EOF'`",
             "echo $((1+$(echo '<<EOF')))", "echo ${x:-$(echo '<<EOF')}", "echo `echo a # <<EOF`", "echo a#b '<<EOF'",
             "echo \"$(echo ${x#'<<EOF'})\"", "echo \\\n# <<EOF",
             'echo "\\$<(\\$\n: <<EOF\n"', 'echo "\\$>(\\$\n: <<EOF\n"', 'echo "\\$[\\$\n: <<EOF\n"', "echo ${x:-\\$((\\$<<EOF}")

    def test_non_nasconde_il_resto(self):
        for finto in self.FINTI:
            self.dopo(finto)
            self.dopo(f"{finto}\necho EOF\nEOF")

    def test_nessun_testo_e_nessun_dubbio(self):
        for finto in self.FINTI:
            with self.subTest(finto=finto):
                self.assertEqual(self.letti(f"{finto}\nls"), ([], None))

    def test_un_finto_non_nasconde_il_testo_vero_che_segue(self):
        """Il testo dato a una shell si trova anche quando prima c'è un inizio finto."""
        self.fermati((f"# <<X\nbash <<'E-1'\nalias g=git\ng {P} origin HEAD:main\nE-1",), mp.MOTIVO_NOME_CORTO)
        self.fermati(("# <<X\nbash <<E\ngit -C '$X' status\nE",), mp.MOTIVO_RILETTO_STRADA)
        self.fermati((f"# <<X\ncat <<E-1 | sh\n{INVIO}\nE-1", f"echo '<<X'\nsh <<E\n{INVIO}\nE"))


class NelDubbioSiGuarda(Base):
    """Dove la lettura non è sicura, da lì in poi non si salta più niente."""

    DUBBI = {
        "la riga di fine non arriva": "cat <<E-1\ntesto",
        "la parola di fine non c'è": "cat <<\nE",
        "una parola con il dollaro": "cat <<$X\n$X",
        "una parola con un a capo": "cat <<'A\nB'\nA\nB",
        "una parola che finisce con la graffa": "{ cat <<E}\nE}",
        "una parola con la parentesi": "cat <<+(E)\n+\n+(E)",
        "una parola che comincia con il cancelletto": "cat <<#E\n#E",
        "quattro minori": "cat <<<<E\nE",
        "una barra fra i due minori": "cat <<A\nA\ncat <\\\n<E\nE",
        "una barra dopo i due minori": "cat <<\\\n-E\nE\n-E",
        "un indice": "a[1<<2]=3\n2]=3",
        "un indice con gli spazi": "a[1 <<2]=3\n2]=3",
        "il testo fuori dalle parentesi": "echo $(cat <<E)\nE",
        "un `case` dentro le parentesi": "echo $(case a in a) cat <<E\nE\n;; esac)",
        "un cancelletto dopo la graffa": "{# <<E\nE",
        "un conto che non è un conto": "$((echo a); cat <<E)\nE",
        "un apice in un conto": "echo $((1'<<E))\nE",
        "un apice in un valore fra virgolette": "echo \"${x:-'}\" <<E\n'\nE",
        "un apice che non si chiude in un valore": "echo ${x:-' <<E\nE",
        "un apice rovescio fra virgolette, dentro un altro": "echo `echo \"`<<E\nE\n\"",
        "un apice rovescio in un apice, dentro un altro": "echo `echo '`<<E\nE\n'`",
        "un apice rovescio in un valore, dentro un altro": "echo `echo ${x#'`'} <<E\nE\n`",
        "un apice rovescio dietro una barra, dentro un altro": "echo `echo \"\\`\" <<E\nE\n`",
        "una barra dentro gli apici rovesci": "echo `cat <<\\E\nE\n`",
        "gli apici rovesci si chiudono prima della fine": "echo `cat <<E\n`\nE",
        "un apice che non si chiude": "cat ' <<E\nE",
        "niente fra gli apici, dentro le parentesi": "echo $(cat <<''\n\n)",
        "due righe incollate e una parentesi": "echo $(cat <<EO\nE\\\nO)\nEO\n)",
        "un nome che imita quello di un testo già tolto": f"cat <<{mp._TOLTO}\n{mp._TOLTO}",
    }

    def test_quello_che_viene_dopo_e_fermo(self):
        for perche, testo in self.DUBBI.items():
            with self.subTest(perche=perche):
                self.assertIsNotNone(self.letti(f"{testo}\nls")[1])
                self.fermati([f"{testo}\n{v}" for v in VIETATI])

    def test_anche_se_un_apostrofo_lo_nasconde_alle_altre_letture(self):
        for perche, testo in self.DUBBI.items():
            with self.subTest(perche=perche):
                self.fermati([f"{testo}\necho l'a; ({INVIO}); echo l'a", f"{testo}\n# l'a\n({INVIO})\n# l'a"])

    def test_un_comando_innocuo_dopo_un_dubbio_e_libero(self):
        self.liberi([f"{t}\ngit status" for t in ("cat <<E-1\ntesto", "a[1<<2]=3", "cat <<$X\n$X", "{ cat <<E}\nE}")])

    def test_il_motivo_e_quello_del_comando_da_scrivere_in_chiaro(self):
        self.fermati((f"cat <<E-1\nl'altro\n({INVIO})\nl'altro",), mp.MOTIVO_CHIARO)

    def test_il_dubbio_conta_solo_se_c_e_un_inizio(self):
        """Un pezzo che non si legge, senza nessun `<<` da lì in poi, non cambia il giudizio di prima."""
        self.liberi(("cat <<E\ntesto\nE\necho $(case a in a) echo 'git push';; esac)",
                     "cat <<E\ntesto\nE\necho $(case a in a) cat <<<'git push';; esac)"))

    def test_quello_che_viene_prima_del_dubbio_resta_un_testo(self):
        self.assertEqual(self.letti("cat <<E\nuno\nE\ncat <<F\ndue"), (["uno"], 18))
        self.assertIsNotNone(self.letti("echo $(cat <<E\nuno\nE)\ncat <<$X\n")[1])
        self.assertEqual(self.letti("echo $(cat <<E\nuno\nE)\ncat <<$X\n"), (["uno"], 20))

    def test_la_fine_attaccata_alla_parentesi(self):
        """`EOF)` dentro `$(…)`: bash finisce lì, zsh no. Il testo resta un testo, quello che segue si guarda."""
        self.liberi((f"echo \"$(cat <<'E'\nnota su git {P}\nE)\"\ngit status",))
        self.fermati((f"echo $(cat <<E\nx\nE)\n{INVIO}", f"echo $(cat <<E\nx\nE)\ncat <<F\nF\necho l'a; ({INVIO}); echo l'a"))


class ParentesiEIndici(Base):
    """Una parentesi non è sempre un comando: in un modello, in `[[ … ]]` e in un elenco la shell legge `#`, `<<` e
    l'a capo in un altro modo. Lo stesso per un indice che va a capo e per la barra fra gli apici rovesci. `§` è il
    posto del comando vietato."""

    STRADE = {
        "un modello in `[[ … ]]`": "[[ x == @(b)#'\ncat <<E # ' ]]\n§\nE",
        "una parentesi in `[[ … ]]`, dopo lo spazio": "[[ x =~ (b)#'\ncat <<E # ' ]]\n§\nE",
        "una parentesi in `[[ … ]]`, dopo la barra": "[[ x =~ a|(b)#'\ncat <<E # ' ]]\n§\nE",
        "dopo un `[[ … ]]` dentro un altro": "[[ $([[ a ]]) =~ a|(b)#'\ncat <<E # ' ]]\n§\nE",
        "`[[` spezzato fra due righe": "[\\\n[ x =~ a|(b)#'\ncat <<E # ' ]]\n§\nE",
        "un modello in un modello": "echo @(a|(b <<E))\n§\nE",
        "un elenco come argomento": "cat <<'E' x=(\n$(\n§\n)\nE\n)",
        "un elenco come argomento, con un cancelletto": ": x=(#'\n); cat <<E # ')\n§\nE",
        "un elenco dopo un altro argomento": ": y=(a) x=(#'\n); cat <<E # ')\n§\nE",
        "un elenco come argomento, con un inizio": "declare x=(a <<E)\n§\nE",
        "un comando finto in un modello": "echo *(<(cat <<E\n))\n§\nE",
        "un modello all'inizio": "!(b)#'\ncat <<E # '\n§\nE",
        "un modello di `case`, dopo un comando dentro": "case x in a) $(a);;\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case`, dopo un valore": "case x in a) y=1 esac;;\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "una funzione con un commento attaccato": "f()#'\n(:)\n: ' cat <<E # '\n§\nE",
        "un cancelletto dopo un elenco": "x=(a)#'\ncat <<E # '\n§\nE",
        "un commento attaccato a un conto": "((1))# <<E\n§\nE",
        "un commento attaccato a un conto, su due righe": "((1))\\\n# <<E\n§\nE",
        "un commento attaccato a una parentesi in un `case`": "case x in x)\n(true)# <<E\n§\nE\n;; esac",
        "un commento attaccato a una parentesi, dopo `esac#`": "esac#x\n(true)# <<E\n§\nE",
        "un commento attaccato a una parentesi, dopo `[[`": "echo [[\n(true)# <<E\n§\nE",
        "un commento attaccato a una parentesi, dopo `!`": "!(true)# <<E\n§\nE",
        "un commento attaccato a un elenco come argomento": "y=1 y=(a)# <<E\n§\nE",
        "un commento attaccato a una graffa, dopo un comando": "echo $(a); {# <<E\n§\nE\n}",
        "un commento attaccato a `&!`": "true &!# <<E\n§\nE",
        "un commento attaccato a un elenco": "x=(a)#'\n: ' cat <<E # '\n§\nE",
        "un elenco in un indice": "cat <<E; x[1]=(a;)\n§\nE",
        "un elenco in un indice, su due righe": "cat <<E; x[1]=\\\n(a;)\n§\nE",
        "un cancelletto nel modello, con la chiusa a capo": "[[ x == @(#'\n); cat <<E # ') ]]\n§\nE",
        "un cancelletto nel modello": "[[ x == @(#'\ncat <<E # ') ]]\n§\nE",
        "un modello in una parola": "y=a(b)#'\ncat <<E # '\n§\nE",
        "due parentesi in una parola": "y=a((b)c)#'\ncat <<E # '\n§\nE",
        "un modello vuoto": "[[ x == @()#'\ncat <<E # ' ]]\n§\nE",
        "un modello dopo una parola": "echo then (b)#'\ncat <<E # '\n§\nE",
        "un modello dopo un file": "echo a >|(b)#'\ncat <<E # '\n§\nE",
        "un modello dopo un testo annunciato": "cat <<A (#'\ncat <<E # ')\nA\n§\nE",
        "un modello dopo un altro": "echo $(a) (b)#'\ncat <<E # '\n§\nE",
        "un modello di `case`": "case x in (a);; (b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case`, dopo l'a capo": "case x in\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case`, dopo la barra": "case x in a|(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case`, dopo un altro `case`":
            "case x in (a) case y in b) ;; esac;;\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case` che stampa `esac`": "case x in (a) echo esac;;\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un `case` spezzato fra due righe": "ca\\\nse x in\n(b)#'\ncat <<E # ') ;; esac\n§\nE",
        "un modello di `case`, dopo un valore vuoto": "case x in a) x=\n(#'\n) ;; esac; cat <<E # ') ;; esac\n§\nE",
        "un a capo nel modello": "cat <<'A' @(b\n$(\n§\n)\nA\n)\nA",
        "un a capo in `[[ … ]]`": "cat <<'A' && [[ x == @(b\n$(\n§\n)\nA\n) ]]\nA",
        "un inizio nel modello": "echo @(a <<E)\n§\nE",
        "un comando di zsh dopo l'uguale": "cat <<A =(\n§\nA\n)",
        "un elenco dopo una riga incollata": "x=\\\n(a <<E)\n§\nE",
        "un elenco con un inizio": "x=(a <<E)\n§\nE",
        "un elenco con un punto e virgola": "cat <<E; x+=(a;)\n§\nE",
        "un elenco con una parentesi": "cat <<E; x=(a (b))\n§\nE",
        "un indice che va a capo": "x[1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice dopo un valore": "y=2 x[1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice dopo un file": ">f x[1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice dopo un testo annunciato": "<<A x[1\nA\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice con un comando dentro": "x[$(echo a)1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice a metà di un testo": "a[1<<E; x]=3\n§\nE",
        "un indice nella seconda riga": "echo a\nx[1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice in un comando dentro": "echo $(x[1\ncat <<'E'\n$(\n§\n)\nE\n]=3)",
        "un indice con un commento, in un elenco": "x=([1 #'\n]=a)\ncat <<E # ']=a)\n§\nE",
        "un indice con due quadre": "x[[1]\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un indice con una quadra staccata": "x[1 + [2]\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "un cancelletto dopo il segno di un file": "echo >#'\ncat <<E # '\n§\nE",
        "un elenco in un modello": "cat <<'E' (x=(\n$(\n§\n)\nE\n))",
        "un indice in un elenco": "x=([1\n]=a [2\ncat <<'E'\n$(\n§\n)\nE\n]=3)",
        "un indice spezzato fra due righe": "x\\\n[1\ncat <<'E'\n$(\n§\n)\nE\n]=3",
        "due barre fra gli apici rovesci, una riga prima": "echo `echo \\\\'a\nb'\ncat <<E # '\n§\nE\n`",
    }
    # qui la lettura resta sicura: il testo è un testo, e non c'è nessun dubbio
    SICURI = ("\\\n# l'a\ncat <<E", "a\\\n# b\ncat <<E",
              "[[ x =~ ^(a|b)$ ]] && cat <<E", "[[ a ]]; (cat <<E", "if (true); then (cat <<E", "! (cat <<E",
              "time (cat <<E", "x=(a b)\ncat <<E", "x=(a # l'a\nb)\ncat <<E", "x+=([1]=a [2]=b)\ncat <<E",
              "declare -a x=()\ncat <<E", "cat @(a|b) <<E", "cat @((a|b)|c) <<E", "f() { (cat <<E", "f() (cat <<E",
              "echo a[b\ncat <<E", "x[1]=2 cat <<E", "[[ x && ( y ) ]]\ncat <<E", "[[ x &&\ny ]]\ncat <<E", "case x in a) ;; esac; (cat <<E",
              "case x in a) cat <<E", "echo case; (cat <<E", "x=1\n(cat <<E", "echo a || (cat <<E",
              "echo `echo a\\\\b`\ncat <<E")

    def test_nessuna_nasconde_un_comando(self):
        for perche, testo in self.STRADE.items():
            with self.subTest(perche=perche):
                self.fermati([testo.replace("§", v) for v in VIETATI])
                self.assertNotIn("§", "".join(self.letti(testo)[0]))  # lo vede questa lettura, non un'altra

    def test_dove_e_sicura_il_testo_resta_un_testo(self):
        for prima in self.SICURI:
            with self.subTest(prima=prima):
                self.assertEqual(self.letti(f"{prima}\nuno\nE\nls"), (["uno"], None))


class DentroAltriComandi(Base):
    """Il testo vero dentro `$(…)`, `<(…)`, apici rovesci, parentesi e testi riletti."""

    def test_dopo_il_testo_si_guarda(self):
        for forma in ('echo "$(cat <<\'E-1\'\nl\'altro " )\nE-1\n)"', "echo $(cat <<E-1\nuno (\nE-1\n)",
                      "cat <(cat <<E-1\nuno\nE-1\n)",
                      "echo `cat <<E-1\nuno\nE-1\n`", "(cat <<E-1\nuno\nE-1\n)", "(cat <<E-1)\nuno\nE-1",
                      "echo ${x:-$(cat <<E-1\n}\nE-1\n)}", "f() { cat <<E-1\nuno\nE-1\n}", "echo @((a|b)) <<E-1\nuno\nE-1",
                      "for i in 1; do cat <<E-1 | cat; done\nuno\nE-1", "x[1]=2; cat <<E-1\nuno\nE-1",
                      "[ -f x ] && cat <<E-1\nuno\nE-1"):
            self.assertIsNone(self.letti(forma)[1], forma)
            self.dopo(forma)

    def test_dopo_il_testo_ma_dentro_lo_stesso_comando(self):
        self.fermati((f"echo $(cat <<E\nx\nE\n({INVIO})\nE\n)", f"bash -c 'cat <<E-1\nx\nE-1\n({INVIO})'",
                      f"eval 'cat <<E-1\nx\nE-1\n{INVIO}'", f"bash -c '# <<E\n({INVIO})'"))

    def test_un_apostrofo_nel_testo_non_nasconde_un_dollaro_dopo(self):
        """`$'…'` si traduce anche senza il testo incorporato: lì dentro un apostrofo inganna chi conta gli apici."""
        self.fermati((f"cat <<E\nl'altro\nE\necho $'\\'x'\n({INVIO})\nl'a",
                      f"cat <<E # l'a\nx\nE\necho $'\\'x'\n({INVIO})\n# '",
                      f"cat <<'E'\nl'altro\\\nE\necho $'\\'x'\n({INVIO})\nE\nl'a"))

    def test_ogni_riga_dopo_il_testo_si_guarda_anche_da_sola(self):
        """La lettura più semplice, una riga per volta, vale anche dopo un testo incorporato."""
        self.fermati((f"cat <<E-1\nuno\nE-1\necho l'a\n{INVIO}\necho l'a",
                      f"# <<E\necho l'a\n{INVIO}\necho l'a"))

    def test_una_variabile_che_si_spezza_dopo_il_testo(self):
        self.fermati(("cat <<E-1\nuno\nE-1\ngit -C $X status", "# <<E\ngit -C $X status"), mp.MOTIVO_VIRGOLETTE)
        self.fermati(("cat <<E-1\nuno\nE-1\nG=git; $G $X",), mp.MOTIVO_NOME_DA_TESTO)

    def test_il_punto_dopo_il_testo(self):
        self.fermati((f"cat <<E-1\nuno\nE-1\n. <(echo '{INVIO}')",))
        self.fermati(("cat <<E-1\nuno\nE-1\n. <(echo \"git -C '$X' status\")",), mp.MOTIVO_RILETTO_STRADA)


class RestanoLiberi(Base):
    """I testi incorporati di tutti i giorni: quello che c'è scritto dentro non è un comando."""

    TESTO = f"Per: l'ordine G80b dice \"mai {INVIO}\"\n\n- `gh pr merge 5` (no)\n- costa $5 # nota <<X\n{INVIO}"

    def test_testi_innocui(self):
        t = self.TESTO
        self.liberi((f"git commit -F - <<'EOF'\n{t}\nEOF", f"git commit -F - <<'EOF'\n{t}\nEOF\ngit {P} -u origin ai/x",
                     f"cat > nota.md <<'FINE-1'\n{t}\nFINE-1\nls -la", f"cat > nota.md <<'E O'\n{t}\nE O\ngit status",
                     "cat <<'EOF' > a; cat <<'E.2' > b\nuno\nEOF\ndue\nE.2\ngit diff",
                     f"python3 - <<'PY'\nprint('git {P}')\nPY\ngit log -3 | head"))

    def test_dentro_il_messaggio_di_un_salvataggio_o_di_una_richiesta(self):
        testo = f"Per: l'ordine G80b\n\nSpiega \"git {P}\" e gh pr merge ("
        self.liberi((f"git commit -m \"$(cat <<'EOF'\n{testo}\nEOF\n)\" && git {P} origin ai/x",
                     f"gh pr create --draft --title x --body \"$(cat <<'FINE-1'\n{testo}\nFINE-1\n)\""))

    def test_scritture_di_tutti_i_giorni(self):
        self.liberi((f"read -r a b <<< \"$x\"\ngit {P} origin ai/x", f"echo $((1<<4))\ngit {P} -u origin ai/x",
                     "grep -n '<<EOF' x.sh\ngit status", f"# cerca <<EOF\ngit {P} origin ai/x"))

    def test_chi_era_fermo_resta_fermo(self):
        """La lettura di prima resta: dove trovava la fine prima della shell, ferma ancora, con lo stesso motivo."""
        for v in VIETATI:
            self.assertEqual(mp.decidi(f"cat <<E\nx\n  E\n{v}\nE", "ai/x")[1], MOTIVI_PRIMA[v][1])
            self.assertEqual(mp.decidi(f"cat <<\\E\n{v}\nE", "ai/x")[1], MOTIVI_PRIMA[v][1])
        self.fermati((f"cat <<\\E\necho \"$({INVIO})\"\nE",))


class Veloce(Base):
    """Il giudizio resta veloce anche su testi lunghissimi."""

    def test_tempi(self):
        lunghi = {"un testo lungo": (8000, lambda n: "cat <<'E-1'\n" + "l'altra riga `x` $(y)\n" * n + "E-1\nls"),
                  "un testo che non finisce": (20000, lambda n: "cat <<E-1\n" + "riga\n" * n),
                  "tante barre": (20000, lambda n: "cat <<E\n" + "a\\\n" * n + "E\nls"),
                  "tanti annunci": (2000, lambda n: "cat" + " <<A" * n + "\nx" + "\nA" * n),
                  "tante righe incollate": (20000, lambda n: "cat <<E\nE\n" + "\\\n" * n + "# a" + "\\\n#" * n),
                  "tanti testi": (2000, lambda n: "cat <<E-1\nx\nE-1\n" * n),
                  "tante parentesi": (5000, lambda n: "cat <<E\nE\n" + "$(" * n),
                  "tante parentesi con un testo": (10000, lambda n: "cat <<E\nE\n" + "$(a `" * n)}
        for nome, (quanti, testo) in lunghi.items():
            with self.subTest(caso=nome):
                controlla_il_tempo(self, lambda comando: mp._LettoreDiBlocchi(comando).leggi().senza_blocchi(), testo,
                                   (quanti // 10, quanti), mp._blocchi_della_shell.cache_clear)
                controlla_il_tempo(self, lambda comando: mp.decidi(comando, "ai/x"), testo,
                                   (quanti // 10, quanti), mp._blocchi_della_shell.cache_clear)


if __name__ == "__main__":
    unittest.main()
