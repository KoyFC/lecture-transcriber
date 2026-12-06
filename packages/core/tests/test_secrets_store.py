import pytest

from fake_keyring import BrokenKeyring, FakeKeyring
from lecture_transcriber_core.secrets_store import SecretStore, SecretStoreUnavailable


def test_a_secret_is_kept_read_back_and_deleted() -> None:
    store = SecretStore(FakeKeyring())
    assert store.get("gemini.api_key") is None
    store.set("gemini.api_key", "abc")
    assert store.get("gemini.api_key") == "abc"
    store.delete("gemini.api_key")
    assert store.get("gemini.api_key") is None


def test_deleting_a_missing_secret_is_not_an_error() -> None:
    SecretStore(FakeKeyring()).delete("nothing")


def test_a_missing_keyring_is_reported_in_words() -> None:
    store = SecretStore(BrokenKeyring())
    with pytest.raises(SecretStoreUnavailable, match="keyring"):
        store.get("a")
    with pytest.raises(SecretStoreUnavailable, match="keyring"):
        store.set("a", "b")
