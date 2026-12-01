from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import settings


def require_admin_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> None:
    token = settings.ADMIN_TOKEN
    if not token or credentials is None or not compare_digest(
        credentials.credentials.encode(), token.encode()
    ):
        raise HTTPException(status_code=403, detail='Нет доступа')
