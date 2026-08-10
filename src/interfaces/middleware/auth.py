from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from src.core.config import settings

security = HTTPBearer()


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    token = credentials.credentials

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
        )
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

    # A refresh token is long-lived by design; accepting one here would hand out a
    # long-lived API credential. Only an access token may call this API.
    token_type = payload.get("typ")
    if token_type != "access":
        raise HTTPException(
            status_code=401, detail="Only an access token may be used to call the API"
        )

    user_id: str = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    return {
        "user_id": user_id,
        "email": payload.get("email"),
        "roles": [payload.get("role")] if payload.get("role") else [],
    }


async def optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict | None:
    try:
        return await get_current_user(request, credentials)
    except HTTPException:
        return None
