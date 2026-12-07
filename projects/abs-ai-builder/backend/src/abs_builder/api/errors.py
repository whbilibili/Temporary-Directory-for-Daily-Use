from uuid import uuid4

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse


def error(
    status: int, code: str, message: str, *, retryable: bool = False
) -> HTTPException:
    return HTTPException(
        status, detail={"code": code, "message": message, "retryable": retryable}
    )


async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
    detail = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {
            "code": "HTTP_ERROR",
            "message": str(exc.detail),
            "retryable": False,
        }
    )
    return JSONResponse(
        {**detail, "trace_id": str(uuid4())},
        status_code=exc.status_code,
        headers=exc.headers,
    )
