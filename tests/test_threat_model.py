"""The threat model maps every threat to the OWASP Top 10 for LLM Applications 2025,
and accounts for every OWASP entry, so the mapping cannot quietly drift."""
import re
from pathlib import Path

DOC = (Path(__file__).parent.parent / "docs" / "THREAT_MODEL.md").read_text()

# The 2025 list, from OWASP's repository (2_0_vulns/).
OWASP_2025 = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM03": "Supply Chain",
    "LLM04": "Data and Model Poisoning",
    "LLM05": "Improper Output Handling",
    "LLM06": "Excessive Agency",
    "LLM07": "System Prompt Leakage",
    "LLM08": "Vector and Embedding Weaknesses",
    "LLM09": "Misinformation",
    "LLM10": "Unbounded Consumption",
}


def threats() -> dict[str, str]:
    parts = re.split(r"^### (T\d+)\. ", DOC, flags=re.M)
    return {parts[i]: parts[i + 1].split("\n### ")[0].split("\n## ")[0] for i in range(1, len(parts), 2)}


def test_every_threat_has_an_owasp_line_with_real_ids_and_names():
    found = threats()
    assert sorted(found, key=lambda t: int(t[1:])) == [f"T{i}" for i in range(1, 11)]
    for name, body in found.items():
        line = next((x for x in body.splitlines() if x.startswith("- **OWASP LLM Top 10 (2025):**")), None)
        assert line is not None, f"{name} has no OWASP line"
        ids = re.findall(r"LLM\d\d", line)
        assert ids or "none" in line.lower(), f"{name}: no OWASP ID and no reason"
        for i in ids:
            assert f"{i} {OWASP_2025[i]}" in line, f"{name}: {i} should read '{i} {OWASP_2025[i]}'"


def test_every_owasp_entry_is_accounted_for_in_the_coverage_table():
    table = DOC.split("### OWASP Top 10 for LLM Applications (2025)")[1].split("\n## ")[0]
    for i, title in OWASP_2025.items():
        row = next((x for x in table.splitlines() if x.startswith(f"| {i} ")), None)
        assert row is not None and title in row, f"{i} {title} is missing from the coverage table"
