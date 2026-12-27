"""The threat model maps every threat to the current OWASP GenAI LLM Top 10 (2026)
and accounts for every OWASP entry, so the mapping cannot quietly drift."""
import re
from pathlib import Path

DOC = (Path(__file__).parent.parent / "docs" / "THREAT_MODEL.md").read_text()

# The 2026 release, from OWASP's GenAI-Security-Project/GenAI-LLM-Top10, 2026/final.
OWASP_2026 = {
    "LLM01": "Prompt Injection",
    "LLM02": "Sensitive Information Disclosure",
    "LLM03": "Excessive Agency",
    "LLM04": "Supply Chain",
    "LLM05": "Data and Model Poisoning",
    "LLM06": "Unbounded Consumption",
    "LLM07": "Misinformation",
    "LLM08": "Hidden Context Exposure",
    "LLM09": "Vector and Embedding Weaknesses",
    "LLM10": "Improper Output Handling",
}
STATUSES = {"Covered", "Partly covered", "Not covered"}
OWASP_LINE = "- **OWASP LLM Top 10 (2026):**"


def threats() -> dict[str, str]:
    parts = re.split(r"^### (T\d+)\. ", DOC, flags=re.M)
    return {parts[i]: parts[i + 1].split("\n### ")[0].split("\n## ")[0] for i in range(1, len(parts), 2)}


def section(heading: str) -> str:
    return DOC.split(heading)[1].split("\n### ")[0].split("\n## ")[0]


def owasp_ids(text: str) -> list[str]:
    return sorted(set(re.findall(r"LLM\d\d", text)))


def test_every_threat_has_an_owasp_2026_line_with_real_ids_and_names():
    found = threats()
    assert sorted(found, key=lambda t: int(t[1:])) == [f"T{i}" for i in range(1, 11)]
    for name, body in found.items():
        line = next((x for x in body.splitlines() if x.startswith(OWASP_LINE)), None)
        assert line is not None, f"{name} has no OWASP 2026 line"
        ids = owasp_ids(line)
        assert ids or "none" in line.lower(), f"{name}: no OWASP ID and no reason"
        for i in ids:
            assert f"{i} {OWASP_2026[i]}" in line, f"{name}: {i} should read '{i} {OWASP_2026[i]}'"


def test_threat_table_agrees_with_each_threat_and_gives_a_status():
    table = section("### OWASP GenAI LLM Top 10 2026: T1-T10")
    found = threats()
    for name, body in found.items():
        row = next((x for x in table.splitlines() if x.startswith(f"| {name} ")), None)
        assert row is not None, f"{name} is missing from the T1-T10 table"
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert cells[2] in STATUSES, f"{name}: status '{cells[2]}' is not one of {sorted(STATUSES)}"
        line = next(x for x in body.splitlines() if x.startswith(OWASP_LINE))
        assert owasp_ids(cells[1]) == owasp_ids(line), f"{name}: table and threat list different OWASP entries"


def test_every_owasp_2026_entry_is_accounted_for():
    table = section("### OWASP GenAI LLM Top 10 2026: by entry")
    for i, title in OWASP_2026.items():
        row = next((x for x in table.splitlines() if x.startswith(f"| {i} ")), None)
        assert row is not None and title in row, f"{i} {title} is missing from the coverage table"


def test_the_archived_2025_list_is_not_mixed_in():
    assert "(2025):**" not in DOC
    assert "### OWASP Top 10 for LLM Applications (2025)" not in DOC
