"""Google desktop OAuth with a loopback callback and OS-backed credentials."""

import base64
import hashlib
import json
import math
import secrets
import sys
import webbrowser
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, field, replace
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from ssl import TLSVersion, create_default_context
from threading import RLock
from time import monotonic, time
from typing import Protocol
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from .provider import AuthorizedSession
from .schemas import Account, ToolError

READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
SCOPES = frozenset({"openid", READ_SCOPE})
WRITE_SCOPE = "https://www.googleapis.com/auth/youtube"
WRITE_SCOPES = frozenset({"openid", WRITE_SCOPE})
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CALLBACK_PATH = "/oauth/callback"


def _reauth() -> ToolError:
    return ToolError(
        "REAUTH_REQUIRED", "Valid YouTube credentials are required.",
        "Run youtube-mcp login. If an expired grant is still stored, log out first.",
    )


def _store_error() -> ToolError:
    return ToolError(
        "CREDENTIAL_STORE_UNAVAILABLE", "The OS credential store is unavailable.",
        "Unlock the supported OS credential store and retry.",
    )


@dataclass(frozen=True)
class DesktopClient:
    client_id: str
    client_secret: str = field(repr=False)

    @classmethod
    def from_file(cls, path: Path) -> "DesktopClient":
        try:
            return cls.from_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            raise ToolError(
                "OAUTH_CONFIG_REQUIRED", "A Google Desktop OAuth client file is required.",
                "Set YOUTUBE_MCP_OAUTH_CLIENT_FILE to a desktop client JSON file outside the repository.",
            ) from None

    @classmethod
    def from_json(cls, text: str) -> "DesktopClient":
        try:
            data = json.loads(text)["installed"]
            client_id, client_secret = data["client_id"], data["client_secret"]
            if not all(isinstance(value, str) and value for value in (client_id, client_secret)):
                raise ValueError
            return cls(client_id, client_secret)
        except (ValueError, KeyError, TypeError):
            raise ToolError(
                "OAUTH_CONFIG_REQUIRED", "A Google Desktop OAuth client file is required.",
                "Set YOUTUBE_MCP_OAUTH_CLIENT_FILE to a desktop client JSON file outside the repository.",
            ) from None


@dataclass(frozen=True)
class Credentials:
    client_id: str
    account_id: str
    channel_id: str | None
    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    expires_at: float
    can_write: bool = False


def _access_token(value) -> bool:
    return isinstance(value, str) and bool(value) and value.isascii() and value.isprintable() and " " not in value


class CredentialStore(Protocol):
    def load(self) -> Credentials | None: ...
    def save(self, credentials: Credentials) -> None: ...
    def delete(self) -> None: ...


class KeyringStore:
    SERVICE = "high16-youtube-mcp"
    ENTRY = "desktop-oauth"

    def _backend(self):
        # Explicit backend selection prevents a configured plaintext fallback.
        try:
            if sys.platform == "win32":
                from keyring.backends.Windows import WinVaultKeyring as Backend
            elif sys.platform == "darwin":
                from keyring.backends.macOS import Keyring as Backend
            elif sys.platform.startswith("linux"):
                from keyring.backends.SecretService import Keyring as Backend
            else:
                raise RuntimeError
            backend = Backend()
            if backend.priority <= 0:
                raise RuntimeError
            return backend
        except Exception:
            raise _store_error() from None

    def load(self) -> Credentials | None:
        try:
            value = self._backend().get_password(self.SERVICE, self.ENTRY)
            return Credentials(access_token="", **json.loads(value)) if value is not None else None
        except Exception:
            raise _store_error() from None

    def save(self, credentials: Credentials) -> None:
        try:
            entry = asdict(credentials)
            del entry["access_token"]
            self._backend().set_password(self.SERVICE, self.ENTRY, json.dumps(entry, separators=(",", ":")))
        except Exception:
            raise _store_error() from None

    def delete(self) -> None:
        try:
            self._backend().delete_password(self.SERVICE, self.ENTRY)
        except Exception:
            raise _store_error() from None


def _callback_code(query: str, state: str) -> str:
    params = parse_qs(query, keep_blank_values=True)
    supplied = params.get("state", [])
    if len(supplied) != 1 or not secrets.compare_digest(supplied[0].encode(), state.encode()):
        raise ToolError("OAUTH_STATE_MISMATCH", "The OAuth callback could not be verified.", "Restart login.")
    codes = params.get("code", [])
    if "error" in params or len(codes) != 1 or not codes[0]:
        raise ToolError("OAUTH_DECLINED", "Google sign-in did not complete.", "Restart login if you want to sign in.")
    return codes[0]


def _loopback(factory: Callable[[str], str], state: str, *, timeout: float = 180) -> tuple[str, str]:
    result: list[str | ToolError] = []

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(2)
            super().setup()

        def log_message(self, *_args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != CALLBACK_PATH or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(404)
                return
            try:
                result.append(_callback_code(url.query, state))
                status, body = 200, b"Callback received. Return to the terminal to check login."
            except ToolError as error:
                result.append(error)
                status, body = 400, b"Login did not complete. Return to the terminal."
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    try:
        with HTTPServer(("127.0.0.1", 0), Callback) as server:
            redirect = f"http://127.0.0.1:{server.server_port}{CALLBACK_PATH}"
            if not webbrowser.open(factory(redirect)):
                raise ToolError("BROWSER_UNAVAILABLE", "Could not open the sign-in browser.", "Open a desktop session.")
            deadline = monotonic() + timeout
            while not result and (remaining := deadline - monotonic()) > 0:
                server.timeout = remaining
                server.handle_request()
    except OSError:
        raise ToolError("OAUTH_CALLBACK_FAILED", "The local OAuth callback could not run.", "Restart login.") from None
    if not result:
        raise ToolError("OAUTH_TIMEOUT", "Google sign-in timed out.", "Restart login.")
    if isinstance(result[0], ToolError):
        raise result[0]
    return result[0], redirect


class GoogleOAuth:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        context = create_default_context()
        context.minimum_version = TLSVersion.TLSv1_2
        self.client = httpx.Client(
            transport=transport, verify=context, timeout=10, trust_env=False, follow_redirects=False,
        )

    def close(self) -> None:
        self.client.close()

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            return self.client.request(method, url, **kwargs)
        except httpx.RequestError:
            raise ToolError("OAUTH_UNAVAILABLE", "Google OAuth could not be reached.", "Try again later.") from None

    def tokens(self, client: DesktopClient, **grant: str) -> dict:
        response = self._request(
            "POST", TOKEN_URL, data={"client_id": client.client_id, "client_secret": client.client_secret, **grant},
        )
        payload = _response_payload(response)
        if not response.is_success:
            if grant.get("grant_type") == "authorization_code" and response.status_code in {400, 401, 403}:
                raise ToolError(
                    "OAUTH_EXCHANGE_REJECTED", "Google rejected the authorization-code exchange.",
                    "Check that the JSON belongs to the active Desktop app client in your Google Cloud project.",
                )
            if response.status_code in {400, 401} and payload.get("error") in {
                "invalid_grant", "invalid_client", "unauthorized_client",
            }:
                raise _reauth()
            raise ToolError("OAUTH_UNAVAILABLE", "Google OAuth did not issue credentials.", "Check setup or try again.")
        return payload

    def subject(self, access_token: str) -> str:
        response = self._request("GET", USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
        subject = _response_payload(response).get("sub")
        if response.is_success and isinstance(subject, str) and subject:
            return subject
        if response.status_code in {401, 403}:
            raise ToolError(
                "OAUTH_IDENTITY_REJECTED", "Google rejected access to the account identity.",
                "Check that OpenID is enabled and retry consent with your test account.",
            )
        raise ToolError("OAUTH_UNAVAILABLE", "Google account identity could not be verified.", "Try again later.")

    def revoke(self, token: str) -> bool:
        return self._request("POST", REVOKE_URL, data={"token": token}).is_success


def _response_payload(response: httpx.Response) -> dict:
    try:
        payload = response.json()
        return payload if isinstance(payload, dict) else {}
    except ValueError:
        return {}


class AuthService:
    def __init__(
        self, store: CredentialStore, config: Callable[[], DesktopClient], oauth: GoogleOAuth, *,
        purge: Callable[[str], None], clock: Callable[[], float] = time, callback: Callable = _loopback,
        lock: Callable[[], AbstractContextManager] | None = None,
    ):
        self.store = store
        self.config = config
        self.oauth = oauth
        self.purge = purge
        self.clock = clock
        self.callback = callback
        local_lock = RLock()
        self.lock = lock or (lambda: local_lock)
        self.active: Credentials | None = None

    def login(self, resolve_channel: Callable[[AuthorizedSession], str | None]) -> dict:
        with self.lock():
            if self.store.load() is not None:
                raise ToolError("ALREADY_SIGNED_IN", "An account is stored already.", "Run logout before signing in again.")
            issued = self._authorize(self.config(), can_write=False)
            try:
                channel = resolve_channel(_session(issued))
            except ToolError as error:
                if error.code != "NO_YOUTUBE_CHANNEL":
                    raise
                channel = None
            self._save(replace(issued, channel_id=channel))
            return {"authenticated": True, "has_channel": channel is not None, "can_write": False}

    def authorize_write(
        self,
        verify_approval: Callable[[Account], None],
        resolve_channel: Callable[[AuthorizedSession], str | None],
    ) -> dict:
        with self.lock():
            current = self.store.load()
            if current is None:
                raise _reauth()
            account = _session(current).account
            if not account.channel_id:
                raise _no_channel()
            verify_approval(account)
            config = self.config()
            if config.client_id != current.client_id:
                raise _reauth()
            if not current.can_write:
                issued = self._authorize(config, can_write=True, login_hint=current.account_id)
                if issued.account_id != current.account_id:
                    raise _account_changed()
                channel = resolve_channel(_session(issued))
                if not channel:
                    raise _no_channel()
                if channel != current.channel_id:
                    raise _account_changed()
                verify_approval(account)
                self._save(replace(issued, channel_id=channel))
            return {"can_write": True}

    def _authorize(
        self, config: DesktopClient, *, can_write: bool, login_hint: str | None = None,
    ) -> Credentials:
        scopes = WRITE_SCOPES if can_write else SCOPES
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")

        def url(redirect: str) -> str:
            params = {
                "client_id": config.client_id, "redirect_uri": redirect, "response_type": "code",
                "scope": " ".join(sorted(scopes)), "access_type": "offline", "prompt": "consent",
                "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            }
            if login_hint:
                params["login_hint"] = login_hint
            return AUTH_URL + "?" + urlencode(params)

        code, redirect = self.callback(url, state)
        payload = self.oauth.tokens(
            config, grant_type="authorization_code", code=code, redirect_uri=redirect, code_verifier=verifier,
        )
        issued = self._credentials(payload, config.client_id, "", None, can_write=can_write)
        return replace(issued, account_id=self.oauth.subject(issued.access_token))

    def _save(self, creds: Credentials) -> None:
        self.store.save(creds)
        self.active = creds

    def _credentials(
        self, payload: dict, client_id: str, subject: str, channel: str | None, old_refresh: str = "",
        *, can_write: bool = False,
    ) -> Credentials:
        expected = WRITE_SCOPES if can_write else SCOPES
        scope = payload.get("scope")
        scopes = set(scope.split()) if isinstance(scope, str) else (expected if old_refresh and scope is None else set())
        token, refresh, expires = payload.get("access_token"), payload.get("refresh_token", old_refresh), payload.get("expires_in")
        if not old_refresh:
            if not expected.issubset(scopes):
                raise ToolError(
                    "OAUTH_SCOPE_MISSING", "Google did not grant all requested permissions.",
                    "Check the configured scopes and select the requested access on the consent screen.",
                )
            if scopes != expected:
                raise ToolError(
                    "OAUTH_SCOPE_UNEXPECTED", "Google granted permissions beyond those requested.",
                    "Review this app's existing Google account access before retrying consent.",
                )
            if not isinstance(refresh, str) or not refresh:
                raise ToolError(
                    "OAUTH_REFRESH_TOKEN_MISSING", "Google did not issue a refresh token.",
                    "Restart consent with the Desktop app client and your test account.",
                )
        if (
            scopes != expected or str(payload.get("token_type", "")).lower() != "bearer"
            or not _access_token(token) or not isinstance(refresh, str) or not refresh
            or type(expires) not in {int, float} or not 0 < expires <= 86400 or not math.isfinite(expires)
        ):
            if old_refresh:
                raise _reauth()
            raise ToolError(
                "OAUTH_TOKEN_RESPONSE_INVALID", "Google returned unusable token metadata.",
                "Retry login once and report this error code if it repeats.",
            )
        return Credentials(client_id, subject, channel, token, refresh, self.clock() + expires, can_write)

    def session(self) -> AuthorizedSession:
        with self.lock():
            creds = self.store.load()
            if creds is None:
                raise _reauth()
            config = self.config()
            if creds.client_id != config.client_id:
                raise _reauth()
            if self.active and replace(
                self.active, access_token="", expires_at=creds.expires_at,
            ) == replace(creds, access_token=""):
                creds = self.active
            if not creds.access_token or creds.expires_at <= self.clock() + 60:
                payload = self.oauth.tokens(config, grant_type="refresh_token", refresh_token=creds.refresh_token)
                creds = self._credentials(
                    payload, creds.client_id, creds.account_id, creds.channel_id, creds.refresh_token,
                    can_write=creds.can_write,
                )
                self._save(creds)
            self.active = creds
            return _session(creds)

    def status(self) -> dict:
        creds = self.store.load()
        return {
            "stored_credentials": creds is not None,
            "access_token_expired": creds.expires_at <= self.clock() if creds else None,
            "has_channel": bool(creds and creds.channel_id),
            "can_write": bool(creds and creds.can_write),
        }

    def logout(self) -> dict:
        with self.lock():
            creds = self.store.load()
            if creds is None:
                return {"logged_out": True, "revoked": None}
            revoked = False
            try:
                revoked = self.oauth.revoke(creds.refresh_token)
            except ToolError:
                pass
            # Keep the credential entry available for a retry if local cleanup fails.
            self.purge(creds.account_id)
            self.store.delete()
            self.active = None
            return {"logged_out": True, "revoked": revoked}


def _session(creds: Credentials) -> AuthorizedSession:
    return AuthorizedSession(Account(creds.account_id, creds.channel_id, creds.can_write), creds.access_token)


def _no_channel() -> ToolError:
    return ToolError("NO_YOUTUBE_CHANNEL", "This account has no YouTube channel.", "Create a channel first.")


def _account_changed() -> ToolError:
    return ToolError("ACCOUNT_CHANGED", "The Google account or YouTube channel changed.", "Use the account from your preview.")
