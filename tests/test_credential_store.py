"""TBD-5 tests for selecting OS credential stores without using real credentials."""

import sys
from types import SimpleNamespace

import pytest

from youtube_mcp.auth import Credentials, KeyringStore
from youtube_mcp.schemas import ToolError

BACKENDS = [
    ("win32", "keyring.backends.Windows", "WinVaultKeyring"),
    ("darwin", "keyring.backends.macOS", "Keyring"),
    ("linux", "keyring.backends.SecretService", "Keyring"),
]
CREDENTIALS = Credentials("fixture-client", "fixture-account", None, "fixture-access", "fixture-refresh", 10)


@pytest.fixture
def install_backend(monkeypatch):
    def install(platform, module, name, *, priority=5):
        entries = {}

        class Backend:
            def set_password(self, service, entry, value):
                entries[service, entry] = value

            def get_password(self, service, entry):
                return entries.get((service, entry))

            def delete_password(self, service, entry):
                del entries[service, entry]

        Backend.priority = priority
        monkeypatch.setattr("youtube_mcp.auth.sys.platform", platform)
        monkeypatch.setitem(sys.modules, module, SimpleNamespace(**{name: Backend}))
        return entries

    return install


@pytest.mark.parametrize(("platform", "module", "name"), BACKENDS)
def test_each_platform_uses_its_native_store(install_backend, platform, module, name):
    entries = install_backend(platform, module, name)
    store = KeyringStore()
    assert store.load() is None
    store.save(CREDENTIALS)
    assert list(entries) == [(KeyringStore.SERVICE, KeyringStore.ENTRY)]
    assert "fixture-access" not in str(entries)
    assert store.load().refresh_token == "fixture-refresh"
    store.delete()
    assert entries == {}


@pytest.mark.parametrize(("platform", "module", "name"), BACKENDS)
@pytest.mark.parametrize("operation", ["load", "save", "delete"])
def test_unusable_native_store_fails_closed(install_backend, platform, module, name, operation):
    entries = install_backend(platform, module, name, priority=0)
    arguments = (CREDENTIALS,) if operation == "save" else ()
    with pytest.raises(ToolError) as exc:
        getattr(KeyringStore(), operation)(*arguments)
    assert exc.value.code == "CREDENTIAL_STORE_UNAVAILABLE"
    assert "fixture-refresh" not in str(exc.value.as_dict())
    assert entries == {}


@pytest.mark.parametrize(("platform", "module", "name"), BACKENDS)
def test_missing_native_backend_has_no_fallback(monkeypatch, platform, module, name):
    monkeypatch.setattr("youtube_mcp.auth.sys.platform", platform)
    monkeypatch.setitem(sys.modules, module, None)
    with pytest.raises(ToolError) as exc:
        KeyringStore().save(CREDENTIALS)
    assert exc.value.code == "CREDENTIAL_STORE_UNAVAILABLE"
