"""docs/LESSONS.md records each real failure in one fixed shape, and every file it
cites as evidence exists, so the page cannot point at something that is not there."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "LESSONS.md"
LABELS = ["**Symptom.**", "**What was really going on.**", "**Fix.**", "**Lesson.**", "**Evidence:**"]
PATH_LIKE = re.compile(r"^[\w.-]+(/[\w.-]+)*\.(md|py|yaml|yml|json|txt|toml|sh|ini)$|^[\w.-]+(/[\w.-]+)+/?$")


def entries() -> list[tuple[str, str]]:
    parts = re.split(r"^### ", PAGE.read_text(encoding="utf-8"), flags=re.M)[1:]
    return [(p.splitlines()[0], p) for p in parts]


def test_the_page_has_numbered_entries_in_order():
    titles = [title for title, _ in entries()]
    assert titles, "docs/LESSONS.md has no ### entries"
    for n, title in enumerate(titles, start=1):
        assert re.match(rf"{n}\. \S", title), f"entry {n} should start '### {n}. <title>': {title!r}"


def test_every_entry_has_the_labels_in_order_each_starting_a_line():
    for title, body in entries():
        lines = body.splitlines()
        found = []
        for label in LABELS:
            starts = [i for i, line in enumerate(lines) if line.startswith(label)]
            assert len(starts) == 1, f"{title!r}: {label} should start exactly one line"
            found.append(starts[0])
        assert found == sorted(found), f"{title!r}: labels out of order"


def test_every_entry_cites_at_least_one_path_as_evidence():
    for title, body in entries():
        evidence = body.split("**Evidence:**", 1)[1]
        paths = [t for t in re.findall(r"`([^`]+)`", evidence) if PATH_LIKE.match(t)]
        assert paths, f"{title!r}: the Evidence line names no repository path"


def test_every_backticked_path_on_the_page_exists():
    tokens = re.findall(r"`([^`\n]+)`", PAGE.read_text(encoding="utf-8"))
    paths = [t for t in tokens if PATH_LIKE.match(t)]
    assert paths
    missing = [p for p in paths if not (ROOT / p).exists()]
    assert not missing, f"docs/LESSONS.md cites paths that do not exist: {missing}"


def cited_tests_missing(text: str) -> list[str]:
    """Each backticked `test_...` name must be defined in the .py file cited just before
    it on the page, so renaming or deleting a test makes the page fail."""
    missing = []
    current_file = None
    for token in re.findall(r"`([^`\n]+)`", text):
        if PATH_LIKE.match(token) and token.endswith(".py"):
            current_file = token
        elif re.fullmatch(r"test_\w+", token):
            if current_file is None:
                missing.append(f"{token} (no .py file named before it)")
                continue
            source = (ROOT / current_file).read_text(encoding="utf-8")
            if not re.search(rf"^\s*(async\s+)?def {token}\(", source, flags=re.M):
                missing.append(f"{token} in {current_file}")
    return missing


def test_every_test_the_page_cites_exists_in_the_file_it_names():
    text = PAGE.read_text(encoding="utf-8")
    assert re.search(r"`test_\w+`", text), "the page cites no test by name"
    missing = cited_tests_missing(text)
    assert not missing, f"docs/LESSONS.md cites tests that do not exist: {missing}"
