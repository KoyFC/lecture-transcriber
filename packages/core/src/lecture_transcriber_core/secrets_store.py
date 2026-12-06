"""API keys and sign-in tokens, kept in the system keyring (never in settings.json)."""

import sys

import keyring.backend
import keyring.errors

SERVICE = "lecture-transcriber"
UNAVAILABLE = (
    "No system keyring is available to keep the key. "
    "On Linux, install and unlock GNOME Keyring or KWallet."
)


class SecretStoreUnavailable(RuntimeError):
    """The system has no keyring, such as a Linux desktop without a Secret Service."""


def _system_backend() -> keyring.backend.KeyringBackend:
    # Chosen by hand: keyring finds its backends through entry points, which a compiled program
    # does not have.
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring()
    from keyring.backends.SecretService import Keyring

    return Keyring()


class SecretStore:
    """A few named secrets. Values must stay short: Windows keeps at most about 1280 characters."""

    def __init__(self, backend: keyring.backend.KeyringBackend | None = None) -> None:
        self._backend = backend

    def _keyring(self) -> keyring.backend.KeyringBackend:
        if self._backend is None:
            try:
                self._backend = _system_backend()
            except Exception as exc:  # no D-Bus, no secretstorage, ...
                raise SecretStoreUnavailable(UNAVAILABLE) from exc
        return self._backend

    def get(self, name: str) -> str | None:
        try:
            return self._keyring().get_password(SERVICE, name)
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailable(UNAVAILABLE) from exc

    def set(self, name: str, value: str) -> None:
        try:
            self._keyring().set_password(SERVICE, name, value)  # pyright: ignore[reportUnknownMemberType]
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailable(UNAVAILABLE) from exc

    def delete(self, name: str) -> None:
        try:
            self._keyring().delete_password(SERVICE, name)
        except keyring.errors.PasswordDeleteError:
            pass  # it was not there
        except keyring.errors.KeyringError as exc:
            raise SecretStoreUnavailable(UNAVAILABLE) from exc
