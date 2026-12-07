from dataclasses import dataclass
from re import fullmatch
from typing import Any, Literal, Self
from urllib.parse import urlsplit

import httpx

from abs_builder.settings import Settings

ApiVariant = Literal["v3", "v2"]


@dataclass
class NocoError(Exception):
    code: str
    status: int | None = None
    request_id: str | None = None
    definitely_unsent: bool = False


@dataclass(frozen=True)
class ApiReceipt:
    status: int
    request_id: str | None
    object_id: str | None


def resource_id(value: Any) -> str:
    if isinstance(value, str) and fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        return value
    raise NocoError("invalid_target")


def nocodb_origin(value: str) -> str:
    try:
        url = urlsplit(value.strip())
        if (
            url.scheme in {"http", "https"}
            and url.hostname
            and url.username is None
            and url.password is None
            and not url.query
            and not url.fragment
            and url.path in {"", "/"}
        ):
            # Accessing port also rejects malformed explicit ports.
            _ = url.port
            return f"{url.scheme}://{url.netloc}"
    except ValueError:
        pass
    raise NocoError("invalid_origin")


class NocoDB:
    def __init__(
        self, settings: Settings, *, transport: httpx.BaseTransport | None = None
    ):
        if (
            not settings.nocodb_configured
            or settings.nocodb_origin is None
            or settings.nocodb_token is None
        ):
            raise NocoError("not_configured")
        self.origin = nocodb_origin(settings.nocodb_origin)
        self.client = httpx.Client(
            base_url=self.origin,
            headers={
                "xc-token": settings.nocodb_token.get_secret_value(),
                "Accept": "application/json",
            },
            follow_redirects=False,
            trust_env=False,
            timeout=httpx.Timeout(8, connect=4),
            transport=transport,
        )
        self.server_version: str | None = None
        self.write_enabled = (
            settings.enable_nocodb_write and not settings.validation_only
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.client.close()

    def get(self, path: str) -> dict[str, Any]:
        body, _ = self._request("GET", path)
        return body

    def create(self, path: str, payload: dict) -> ApiReceipt:
        if not self.write_enabled or not path.startswith("/api/v3/meta/"):
            raise NocoError("write_disabled", definitely_unsent=True)
        _, receipt = self._request("POST", path, payload)
        return receipt

    def _request(
        self, method: str, path: str, payload: dict | None = None
    ) -> tuple[dict, ApiReceipt]:
        if (
            not path.startswith("/api/")
            or "\\" in path
            or any(part == ".." for part in path.split("/"))
        ):
            raise NocoError("invalid_request_path")
        try:
            response = self.client.request(method, path, json=payload)
        except (httpx.ConnectTimeout, httpx.ConnectError) as exc:
            raise NocoError("connect_failed", definitely_unsent=True) from exc
        except httpx.RequestError as exc:
            raise NocoError("connection_failed") from exc
        request_id = response.headers.get("x-request-id")
        if request_id and not fullmatch(r"[A-Za-z0-9_.:-]{1,128}", request_id):
            request_id = None
        if response.is_redirect:
            raise NocoError("redirect_rejected", response.status_code, request_id)
        if not response.is_success:
            raise NocoError("http_error", response.status_code, request_id)
        if not self.server_version:
            version = response.headers.get("x-nocodb-version")
            if (
                version
                and len(version) <= 32
                and all(char.isalnum() or char in ".+-_" for char in version)
            ):
                self.server_version = version
        try:
            body = response.json()
        except ValueError as exc:
            raise NocoError(
                "unexpected_response", response.status_code, request_id
            ) from exc
        if not isinstance(body, dict):
            raise NocoError("unexpected_response", response.status_code, request_id)
        object_id = body.get("id")
        if not isinstance(object_id, str) or not fullmatch(
            r"[A-Za-z0-9_-]{1,128}", object_id
        ):
            object_id = None
        return body, ApiReceipt(response.status_code, request_id, object_id)
