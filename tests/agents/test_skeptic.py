"""Test per l'agente Skeptic."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from unittest import TestCase

from src.agents.skeptic import (
    SkepticAgent,
    SkepticFinding,
    create_skeptic_agent,
)


class TestSkepticFinding(TestCase):
    """Test per la classe SkepticFinding."""

    def test_to_dict(self) -> None:
        """Verifica la serializzazione a dizionario."""
        finding = SkepticFinding(
            claim="Il cielo è blu",
            evidence="Osservazione diretta",
            verdict="confermato",
            confidence=0.9,
            details="confirm=1, refute=0, uncertain=0",
        )
        data = finding.to_dict()
        self.assertEqual(data["claim"], "Il cielo è blu")
        self.assertEqual(data["evidence"], "Osservazione diretta")
        self.assertEqual(data["verdict"], "confermato")
        self.assertEqual(data["confidence"], 0.9)
        self.assertEqual(data["details"], "confirm=1, refute=0, uncertain=0")

    def test_to_dict_without_details(self) -> None:
        """Verifica serializzazione senza details."""
        finding = SkepticFinding(
            claim="Test",
            evidence="Test",
            verdict="insufficiente",
            confidence=0.5,
            details=None,
        )
        data = finding.to_dict()
        self.assertIsNone(data["details"])


class TestSkepticAgent(TestCase):
    """Test per la classe SkepticAgent."""

    def setUp(self) -> None:
        self.agent = SkepticAgent()

    def test_init_default_config(self) -> None:
        """Verifica inizializzazione con config di default."""
        agent = SkepticAgent()
        self.assertEqual(agent.threshold, 0.7)
        self.assertEqual(agent.max_findings, 10)

    def test_init_custom_config(self) -> None:
        """Verifica inizializzazione con config personalizzata."""
        config = {"confidence_threshold": 0.8, "max_findings": 5}
        agent = SkepticAgent(config)
        self.assertEqual(agent.threshold, 0.8)
        self.assertEqual(agent.max_findings, 5)

    def test_verify_claim_confirmed(self) -> None:
        """Verifica claim confermato dalle prove."""
        claim = "Il sistema funziona correttamente"
        evidence = "I test confermano che il sistema funziona correttamente"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "confermato")
        self.assertGreater(finding.confidence, 0.5)
        self.assertIn("confirm=1", finding.details or "")

    def test_verify_claim_refuted(self) -> None:
        """Verifica claim smentito dalle prove."""
        claim = "Il sistema è rotto"
        evidence = "I test smentiscono che il sistema sia rotto"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "smentito")
        self.assertGreater(finding.confidence, 0.5)
        self.assertIn("refute=1", finding.details or "")

    def test_verify_claim_insufficient_evidence(self) -> None:
        """Verifica claim con prove insufficienti."""
        claim = "Qualcosa accade"
        evidence = "Forse qualcosa accade forse no"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "insufficiente")

    def test_verify_claim_no_signals(self) -> None:
        """Verifica claim senza parole chiave significative."""
        claim = "La luna è fatta di formaggio"
        evidence = "La luna orbita intorno alla terra"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "insufficiente")
        self.assertEqual(finding.confidence, 0.3)

    def test_verify_claim_vague_claim_penalty(self) -> None:
        """Verifica penalizzazione per claim troppo vaghi (< 5 parole)."""
        claim = "È vero"
        evidence = "I test confermano che è vero"
        finding = self.agent.verify_claim(claim, evidence)
        # Con claim corto, confidence dovrebbe essere ridotta del 20%
        self.assertLess(finding.confidence, 0.95)

    def test_verify_claim_equal_confirm_refute(self) -> None:
        """Verifica verdetto insufficiente quando confirm == refute."""
        claim = "Il sistema funziona"
        evidence = "Conferma che funziona ma smentisce che funziona"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "insufficiente")

    def test_review_output_extracts_claims(self) -> None:
        """Verifica estrazione claim da output agente."""
        output = "Il sistema è pronto. La build ha successo. I test passano."
        context = "Contesto di build"
        findings = self.agent.review_output("BuilderAgent", output, context)
        self.assertGreater(len(findings), 0)
        for f in findings:
            self.assertIsInstance(f, SkepticFinding)
            self.assertEqual(f.verdict, "confermato")

    def test_review_output_short_sentences_ignored(self) -> None:
        """Verifica che frasi corte (< 20 char) siano ignorate."""
        output = "Ok. Il sistema funziona bene."
        findings = self.agent.review_output("TestAgent", output)
        # Solo la frase lunga dovrebbe generare finding
        self.assertEqual(len(findings), 1)

    def test_review_output_no_claims(self) -> None:
        """Verifica output senza claim assertivi."""
        output = "Ciao mondo. Come stai?"
        findings = self.agent.review_output("ChatAgent", output)
        self.assertEqual(len(findings), 0)

    def test_review_output_respects_max_findings(self) -> None:
        """Verifica limite max_findings."""
        agent = SkepticAgent({"max_findings": 2})
        output = ". ".join([f"Il modulo {i} è pronto" for i in range(10)])
        findings = agent.review_output("TestAgent", output)
        self.assertLessEqual(len(findings), 2)

    def test_audit_decision_with_alternatives(self) -> None:
        """Verifica audit decisione con alternative."""
        finding = self.agent.audit_decision(
            "Usare PostgreSQL",
            "Migliore per dati relazionali",
            ["MySQL", "SQLite"],
        )
        self.assertIsInstance(finding, SkepticFinding)
        self.assertIn("PostgreSQL", finding.claim)

    def test_audit_decision_no_alternatives_penalty(self) -> None:
        """Verifica penalizzazione se mancano alternative."""
        finding = self.agent.audit_decision(
            "Usare PostgreSQL",
            "Migliore per dati relazionali",
            [],
        )
        self.assertEqual(finding.verdict, "insufficiente")
        self.assertIn("nessuna alternativa", finding.details or "")
        # Confidence ridotta al 60%
        self.assertLess(finding.confidence, 0.5)

    def test_export_findings(self) -> None:
        """Verifica export finding in JSON."""
        findings = [
            SkepticFinding("Claim 1", "Evidence 1", "confermato", 0.9, "details"),
            SkepticFinding("Claim 2", "Evidence 2", "smentito", 0.8, "details"),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "findings.json"
            self.agent.export_findings(findings, path)
            self.assertTrue(path.exists())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 2)
            self.assertEqual(data[0]["claim"], "Claim 1")
            self.assertEqual(data[1]["verdict"], "smentito")

    def test_export_findings_empty_list(self) -> None:
        """Verifica export lista vuota."""
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "empty.json"
            self.agent.export_findings([], path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data, [])


class TestCreateSkepticAgent(TestCase):
    """Test per la factory create_skeptic_agent."""

    def test_factory_returns_agent(self) -> None:
        """Verifica che la factory restituisca un'istanza."""
        agent = create_skeptic_agent()
        self.assertIsInstance(agent, SkepticAgent)

    def test_factory_with_config(self) -> None:
        """Verifica factory con config."""
        agent = create_skeptic_agent({"confidence_threshold": 0.9})
        self.assertEqual(agent.threshold, 0.9)


class TestSkepticAgentEdgeCases(TestCase):
    """Test per casi limite."""

    def setUp(self) -> None:
        self.agent = SkepticAgent()

    def test_verify_claim_unicode(self) -> None:
        """Verifica gestione caratteri Unicode."""
        claim = "Il sistema funziona correttamente"
        evidence = "I test confermano ✓ che funziona"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "confermato")

    def test_verify_claim_case_insensitive(self) -> None:
        """Verifica case-insensitive delle parole chiave."""
        claim = "Test"
        evidence = "CONFERMA che funziona"
        finding = self.agent.verify_claim(claim, evidence)
        self.assertEqual(finding.verdict, "confermato")

    def test_review_output_italic_verbs(self) -> None:
        """Verifica riconoscimento verbi italiani con accenti."""
        output = "Il sistema è pronto. La build può iniziare."
        findings = self.agent.review_output("TestAgent", output)
        self.assertGreaterEqual(len(findings), 1)

    def test_audit_decision_none_alternatives(self) -> None:
        """Verifica audit con alternatives=None."""
        finding = self.agent.audit_decision("Decisione", "Rationale", None)  # type: ignore[arg-type]
        self.assertEqual(finding.verdict, "insufficiente")

    def test_confidence_bounds(self) -> None:
        """Verifica che confidence sia sempre in [0, 1]."""
        test_cases = [
            ("Claim", "Conferma conferma conferma conferma conferma"),
            ("Claim", "Smentisce smentisce smentisce"),
            ("A", "B"),
            ("Claim", ""),
        ]
        for claim, evidence in test_cases:
            finding = self.agent.verify_claim(claim, evidence)
            self.assertGreaterEqual(finding.confidence, 0.0)
            self.assertLessEqual(finding.confidence, 1.0)

    def test_verdict_values(self) -> None:
        """Verifica che verdetti siano solo i valori attesi."""
        valid_verdicts = {"confermato", "smentito", "insufficiente"}
        test_cases = [
            ("Claim", "Conferma"),
            ("Claim", "Smentisce"),
            ("Claim", "Forse"),
            ("Claim", ""),
        ]
        for claim, evidence in test_cases:
            finding = self.agent.verify_claim(claim, evidence)
            self.assertIn(finding.verdict, valid_verdicts)

