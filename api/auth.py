import os
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Security
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer

from jose import JWTError, jwt

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
)

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login",
    auto_error=False,
)

JWT_SECRET = os.getenv("JWT_SECRET", "test-secret")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")


def verify_api_key(
    api_key: str = Security(api_key_header),
):
    valid = os.getenv("API_KEY_VALID")

    if not api_key or api_key != valid:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    return api_key


def verify_jwt(
    token: str = Depends(oauth2_scheme),
):
    if not token:
        raise HTTPException(
            status_code=401,
            detail="Missing token",
        )

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )
        return payload

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid token",
        )

def require_jwt(payload=Depends(verify_jwt)):
    if not payload: raise HTTPException( status_code=403, detail="JWT required", ) 
    return payload

def create_access_token(
    subject: str,
    expires_minutes: int = 60,
):
    expire = datetime.utcnow() + timedelta(
        minutes=expires_minutes
    )

    payload = {
        "sub": subject,
        "exp": expire,
    }

    return jwt.encode(
        payload,
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )

def verify_api_key_or_jwt(
    api_key: str = Security(api_key_header),
    token: str = Depends(oauth2_scheme),
):
    valid = os.getenv("API_KEY_VALID")

    if api_key and api_key == valid:
        return {"auth": "api-key"}

    if token:
        try:
            return jwt.decode(
                token,
                JWT_SECRET,
                algorithms=[JWT_ALGORITHM],
            )
        except JWTError:
            pass

    raise HTTPException(
        status_code=401,
        detail="Authentication required",
    )