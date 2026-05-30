import pytest


@pytest.fixture(autouse=True)
def _sandbox_off_for_tests(monkeypatch):
    """Disable sandbox by default for all tests.

    Sandbox-specific tests re-enable it explicitly by setting
    CORECODER_SANDBOX=workspace and CORECODER_WORKSPACE_ROOT.
    """
    monkeypatch.setenv("CORECODER_SANDBOX", "off")