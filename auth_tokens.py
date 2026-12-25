
"""
Country Trust Trail - JWT access token management.
"""

import os
from datetime import datetime, timedelta, timezone

import jwt


TOKEN_ISSUER = "country-trust-trail-profileservice"
TOKEN_LIFETIME_MINUTES = 30


def get_jwt_secret():
    """Retrieve the signing secret from the environment."""

    secret = os.environ.get("JWT_SECRET")

    if not secret or len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET must be configured and contain "
            "at least 32 characters."
        )

    return secret


def create_access_token(user_id):
    """Create a signed JWT for an authenticated profile."""

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "iss": TOKEN_ISSUER,
        "iat": now,
        "exp": now + timedelta(
            minutes=TOKEN_LIFETIME_MINUTES
        )
    }

    return jwt.encode(
        payload,
        get_jwt_secret(),
        algorithm="HS256"
    )


def verify_access_token(token):
    """Verify a JWT and return its authenticated user ID."""

    payload = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=["HS256"],
        issuer=TOKEN_ISSUER,
        options={
            "require": ["sub", "iss", "iat", "exp"]
        }
    )

    return payload["sub"]
