import unittest
import tempfile
import shutil
from pathlib import Path
import sys

# Aggiunge la radice del progetto al path per importare orchestrator
sys.path.insert(0, str(Path(__file__).parent.parent))

from orchestrator import seed_design_md


class TestSeedDesignMd(unittest.TestCase):
    """Test per la funzione seed_design_md."""

    def test_copia_design_md_stripe(self):
        """Task 'landing in stile Stripe' con cartella finta design-md/stripe/DESIGN.md copia il file e restituisce 'stripe'."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            worktree = tmpdir / "worktree"
            worktree.mkdir()
            house_dir = tmpdir / "house"
            design_md_dir = house_dir / "riferimenti" / "awesome-design-md" / "design-md"
            design_md_dir.mkdir(parents=True)

            # Crea cartella brand 'stripe' con DESIGN.md
            stripe_dir = design_md_dir / "stripe"
            stripe_dir.mkdir()
            design_md_content = "# Design Stripe\n\nLinee guida per lo stile Stripe."
            (stripe_dir / "DESIGN.md").write_text(design_md_content)

            task = "landing in stile Stripe"
            result = seed_design_md(task, worktree, house_dir)

            self.assertEqual(result, "stripe")
            self.assertTrue((worktree / "DESIGN.md").exists())
            self.assertEqual((worktree / "DESIGN.md").read_text(), design_md_content)

    def test_task_senza_brand_restituisce_none(self):
        """Task senza brand noto restituisce None."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            worktree = tmpdir / "worktree"
            worktree.mkdir()
            house_dir = tmpdir / "house"
            design_md_dir = house_dir / "riferimenti" / "awesome-design-md" / "design-md"
            design_md_dir.mkdir(parents=True)

            # Crea cartella brand 'stripe' ma task non lo menziona
            stripe_dir = design_md_dir / "stripe"
            stripe_dir.mkdir()
            (stripe_dir / "DESIGN.md").write_text("# Design Stripe")

            task = "landing generica senza brand specifico"
            result = seed_design_md(task, worktree, house_dir)

            self.assertIsNone(result)
            self.assertFalse((worktree / "DESIGN.md").exists())

    def test_design_md_esistente_non_sovrascritto(self):
        """DESIGN.md già presente non viene sovrascritto, restituisce None."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            worktree = tmpdir / "worktree"
            worktree.mkdir()
            house_dir = tmpdir / "house"
            design_md_dir = house_dir / "riferimenti" / "awesome-design-md" / "design-md"
            design_md_dir.mkdir(parents=True)

            # Crea DESIGN.md preesistente nel worktree
            existing_content = "# Design Esistente\n\nContenuto originale."
            (worktree / "DESIGN.md").write_text(existing_content)

            # Crea cartella brand 'stripe' con DESIGN.md diverso
            stripe_dir = design_md_dir / "stripe"
            stripe_dir.mkdir()
            (stripe_dir / "DESIGN.md").write_text("# Design Stripe\n\nContenuto Stripe.")

            task = "landing in stile Stripe"
            result = seed_design_md(task, worktree, house_dir)

            self.assertIsNone(result)
            self.assertEqual((worktree / "DESIGN.md").read_text(), existing_content)

    def test_task_backend_non_copia_nulla(self):
        """Task backend 'aggiungi endpoint' non copia nulla, restituisce None."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            worktree = tmpdir / "worktree"
            worktree.mkdir()
            house_dir = tmpdir / "house"
            design_md_dir = house_dir / "riferimenti" / "awesome-design-md" / "design-md"
            design_md_dir.mkdir(parents=True)

            # Crea cartella brand 'stripe'
            stripe_dir = design_md_dir / "stripe"
            stripe_dir.mkdir()
            (stripe_dir / "DESIGN.md").write_text("# Design Stripe")

            task = "aggiungi endpoint REST per utenti"
            result = seed_design_md(task, worktree, house_dir)

            self.assertIsNone(result)
            self.assertFalse((worktree / "DESIGN.md").exists())


if __name__ == "__main__":
    unittest.main()


class TestSeedDesignMdParoleIntere(unittest.TestCase):
    def test_nessuna_corrispondenza_dentro_altre_parole(self):
        import tempfile
        from pathlib import Path
        import orchestrator
        house, work = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        brand = house / "riferimenti" / "awesome-design-md" / "design-md" / "cal"
        brand.mkdir(parents=True)
        (brand / "DESIGN.md").write_text("x")
        self.assertIsNone(orchestrator.seed_design_md("calcola il build della guida", work, house))
        self.assertFalse((work / "DESIGN.md").exists())
