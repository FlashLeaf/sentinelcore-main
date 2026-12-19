"""Login is rate limited, accounts lock after repeated failures, and passwords and
user IDs are checked at sign-up instead of failing later with a 500."""
import uuid

import pytest


@pytest.fixture(scope="module")
def client(test_client):
    return test_client


def _uid(prefix="u"):
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _register(client, uid=None, password="pw-123456"):
    uid = _uid() if uid is None else uid
    return uid, client.post("/auth/register", json={"user_id": uid, "password": password})


def _login(client, uid, password):
    return client.post("/auth/token", data={"username": uid, "password": password})


class TestPasswordRules:
    @pytest.mark.parametrize("password", ["", "short", "x" * 7])
    def test_too_short_is_rejected(self, client, password):
        assert _register(client, password=password)[1].status_code == 422

    def test_over_72_bytes_is_rejected_not_a_500(self, client):
        # bcrypt only reads 72 bytes; 25 three-byte characters is 75 bytes.
        assert _register(client, password="€" * 25)[1].status_code == 422

    def test_72_bytes_is_accepted_and_works(self, client):
        uid, r = _register(client, password="a" * 72)
        assert r.status_code == 200
        assert _login(client, uid, "a" * 72).status_code == 200

    def test_login_with_an_over_long_password_is_401_not_500(self, client):
        uid, _ = _register(client)
        assert _login(client, uid, "x" * 200).status_code == 401


class TestUserIdRules:
    @pytest.mark.parametrize("user_id", [
        "", "ab", "x" * 65, "<img src=x onerror=alert(1)>", "has space", "semi;colon",
    ])
    def test_invalid_user_id_is_rejected(self, client, user_id):
        assert _register(client, uid=user_id)[1].status_code == 422

    @pytest.mark.parametrize("user_id", ["alice", "bob.smith", "ops-team_2"])
    def test_ordinary_user_ids_are_accepted(self, client, user_id):
        uid = f"{user_id}{uuid.uuid4().hex[:6]}"
        assert _register(client, uid=uid)[1].status_code == 200


class TestBruteForce:
    def test_account_locks_after_repeated_failures(self, client):
        uid, _ = _register(client)
        for _ in range(5):
            assert _login(client, uid, "wrong-password").status_code == 401
        # Locked now, even with the right password.
        r = _login(client, uid, "pw-123456")
        assert r.status_code == 429

    def test_a_success_clears_earlier_failures(self, client):
        uid, _ = _register(client)
        for _ in range(4):
            _login(client, uid, "wrong-password")
        assert _login(client, uid, "pw-123456").status_code == 200
        for _ in range(4):
            _login(client, uid, "wrong-password")
        assert _login(client, uid, "pw-123456").status_code == 200

    def test_login_is_rate_limited_per_client(self, client):
        codes = [_login(client, _uid("nobody"), "wrong-password").status_code for _ in range(25)]
        assert 429 in codes
        assert codes[0] == 401
