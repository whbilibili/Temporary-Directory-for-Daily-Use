from collections import deque
from datetime import UTC, datetime, timedelta
from hmac import compare_digest
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from itsdangerous import BadData, URLSafeTimedSerializer
from pydantic import BaseModel, ConfigDict, SecretStr, field_validator

from abs_builder.api.errors import error
from abs_builder.settings import Settings

SESSION_COOKIE = "abs_operator"
SESSION_AGE = 8 * 60 * 60
OPERATOR_ID = "op_local"
router = APIRouter(prefix="/operator/session")


class OperatorSession(BaseModel):
    operator_id: str
    expires_at: datetime


class SessionExchange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    access_code: SecretStr

    @field_validator("access_code")
    @classmethod
    def validate_length(cls, access_code: SecretStr) -> SecretStr:
        if not 1 <= len(access_code.get_secret_value()) <= 256:
            raise ValueError("invalid access code length")
        return access_code


class LoginAttempts:
    def __init__(self) -> None:
        self.failures: deque[float] = deque()
        self.lock = Lock()

    def check(self, supplied: str, expected: str) -> None:
        with self.lock:
            now = monotonic()
            while self.failures and self.failures[0] + 60 <= now:
                self.failures.popleft()
            if len(self.failures) >= 5:
                raise error(
                    429, "LOGIN_THROTTLED", "尝试次数过多，请稍后重试。", retryable=True
                )
            if not compare_digest(supplied.encode(), expected.encode()):
                self.failures.append(now)
                raise error(401, "INVALID_ACCESS_CODE", "访问口令不正确。")
            self.failures.clear()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_settings)]


def verify_origin(request: Request, settings: AppSettings) -> None:
    if request.headers.get("origin") != settings.web_origin:
        raise error(403, "ORIGIN_NOT_ALLOWED", "请求来源不受信任。")


def serializer(settings: Settings) -> URLSafeTimedSerializer:
    if not settings.operator_configured or settings.session_secret is None:
        raise error(503, "OPERATOR_NOT_CONFIGURED", "操作员入口尚未配置。")
    return URLSafeTimedSerializer(
        settings.session_secret.get_secret_value(), salt="abs-operator-v1"
    )


def require_operator(request: Request, settings: AppSettings) -> OperatorSession:
    session_token = request.cookies.get(SESSION_COOKIE, "")
    try:
        payload, signed_at = serializer(settings).loads(
            session_token, max_age=SESSION_AGE, return_timestamp=True
        )
    except BadData as exc:
        raise error(401, "SESSION_REQUIRED", "请重新验证操作员身份。") from exc
    if payload != {"operator_id": OPERATOR_ID}:
        raise error(401, "SESSION_REQUIRED", "请重新验证操作员身份。")
    return OperatorSession(
        operator_id=OPERATOR_ID, expires_at=signed_at + timedelta(seconds=SESSION_AGE)
    )


Operator = Annotated[OperatorSession, Depends(require_operator)]


@router.get("")
def current_operator(operator: Operator) -> OperatorSession:
    return operator


@router.post("", dependencies=[Depends(verify_origin)])
def exchange_session(
    body: SessionExchange,
    request: Request,
    response: Response,
    settings: AppSettings,
) -> OperatorSession:
    signer = serializer(settings)
    assert settings.operator_access_code is not None
    request.app.state.login_attempts.check(
        body.access_code.get_secret_value(),
        settings.operator_access_code.get_secret_value(),
    )
    response.set_cookie(
        SESSION_COOKIE,
        signer.dumps({"operator_id": OPERATOR_ID}),
        max_age=SESSION_AGE,
        httponly=True,
        secure=settings.web_origin.startswith("https://"),
        samesite="strict",
    )
    return OperatorSession(
        operator_id=OPERATOR_ID,
        expires_at=datetime.now(UTC) + timedelta(seconds=SESSION_AGE),
    )
