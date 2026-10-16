import secrets

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import config

_bearer = HTTPBearer(auto_error=False)


def _check(credentials: HTTPAuthorizationCredentials | None, expected: str) -> None:
    ok = credentials is not None and secrets.compare_digest(
        credentials.credentials.encode(), expected.encode()
    )
    if not ok:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Neplatný nebo chybějící token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def require_sensor(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    _check(credentials, config.SENSOR_TOKEN)


def require_reader(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    _check(credentials, config.API_READ_TOKEN)
