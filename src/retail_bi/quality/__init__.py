"""Quality gate: critical checks that stop publication, warnings that flag it (docs/06 section 7)."""

from retail_bi.quality.gate import Finding, QualityReport, Severity, evaluate, write_report

__all__ = ["Finding", "QualityReport", "Severity", "evaluate", "write_report"]
