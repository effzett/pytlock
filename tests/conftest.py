import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from pytlock.drand import QUICKNET  # noqa: E402
from pytlock.tle import Tle  # noqa: E402
from testtsa import TestTSA  # noqa: E402


class FakeDrand:
    def __init__(self, latest: int):
        self.latest = latest
        self.chain = QUICKNET
        self.active_relay = "https://relay.invalid/"

    def verify_chain(self):
        return QUICKNET

    def latest_round(self):
        return self.latest


@pytest.fixture
def fake_tle(monkeypatch):
    def set_latest(n: int):
        monkeypatch.setenv("FAKE_TLE_LATEST", str(n))
    set_latest(0)
    tle = Tle(command=[sys.executable, str(Path(__file__).parent / "fake_tle.py")])
    tle.set_latest = set_latest
    return tle


@pytest.fixture
def tsa():
    return TestTSA()


@pytest.fixture(autouse=True)
def _language_reset():
    """cli.main() stellt die Sprache auf die Systemsprache um; danach muss für
    die übrigen Tests wieder Deutsch gelten, sonst hängen sie von der
    Reihenfolge ab."""
    from pytlock import strings
    strings.set_language("de")
    yield
    strings.set_language("de")


@pytest.fixture(autouse=True)
def _tsa_down_reset():
    from pytlock import tsa as _tsa
    _tsa.reset_down()
    yield
    _tsa.reset_down()


@pytest.fixture(autouse=True)
def _fast_scrypt(monkeypatch):
    """Kennwortschicht in Tests mit kleinem scrypt-Aufwand (Format unverändert)."""
    from pytlock import agepw
    monkeypatch.setattr(agepw, "LOG_N", 10)
