"""docker-compose.yml must be safe to run on a server: no port reachable from
other machines except the API, and no password written in the file."""
import re
from pathlib import Path

import yaml

COMPOSE = yaml.safe_load((Path(__file__).parent.parent / "docker-compose.yml").read_text())
SECRET_NAMES = re.compile(r"PASSWORD|SECRET|_KEY$")


def environment(service: dict) -> dict:
    env = service.get("environment") or {}
    if isinstance(env, list):
        env = dict(item.split("=", 1) for item in env)
    return env


def test_only_the_api_is_published_beyond_this_machine():
    for name, service in COMPOSE["services"].items():
        for port in service.get("ports", []):
            if name == "sentinelcore":
                continue
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port} to every network"


def test_no_password_is_written_in_the_file():
    for name, service in COMPOSE["services"].items():
        for key, value in environment(service).items():
            if SECRET_NAMES.search(key):
                assert str(value).startswith("${"), f"{name}: {key} is hard-coded"
        url = environment(service).get("DATABASE_URL", "")
        assert ":password@" not in url, f"{name}: DATABASE_URL has a hard-coded password"


def test_a_missing_password_stops_compose():
    """${VAR:?message} makes docker compose refuse to start, instead of using an empty password."""
    db = environment(COMPOSE["services"]["postgres"])
    assert db["POSTGRES_PASSWORD"].startswith("${POSTGRES_PASSWORD:?")
