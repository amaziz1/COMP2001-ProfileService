
"""
Country Trust Trail - University Authenticator integration.

Communicates with the COMP2001 University Authenticator API.
"""

import requests


AUTHENTICATOR_URL = (
    "https://web.socem.plymouth.ac.uk/COMP2001/auth/api/users"
)

REQUEST_TIMEOUT = 10


class AuthenticatorError(Exception):
    """Raised when the University Authenticator cannot be used."""


def authenticate_user(email, password):
    """
    Verify a user's credentials using the University Authenticator.

    Returns:
        True: Credentials verified.
        False: Credentials rejected.

    Raises:
        AuthenticatorError: If the service cannot be contacted
        or returns an unexpected response.
    """

    if not isinstance(email, str) or not email.strip():
        raise ValueError("A valid email address is required.")

    if not isinstance(password, str) or not password:
        raise ValueError("A password is required.")

    credentials = {
        "email": email.strip(),
        "password": password
    }

    try:
        response = requests.post(
            AUTHENTICATOR_URL,
            json=credentials,
            timeout=REQUEST_TIMEOUT
        )

        if response.status_code != 200:
            raise AuthenticatorError(
                "University Authenticator returned "
                f"HTTP {response.status_code}."
            )

        try:
            result = response.json()
        except requests.exceptions.JSONDecodeError:
            raise AuthenticatorError(
                "University Authenticator returned invalid JSON."
            )

        # Expected response structure based on the
        # observed ["Verified", "False"] response.
        if (
            not isinstance(result, list)
            or len(result) != 2
            or result[0] != "Verified"
            or not isinstance(result[1], str)
        ):
            raise AuthenticatorError(
                "Unexpected University Authenticator response."
            )

        return result[1].strip().lower() == "true"

    except requests.exceptions.Timeout:
        raise AuthenticatorError(
            "University Authenticator request timed out."
        )

    except requests.exceptions.RequestException:
        raise AuthenticatorError(
            "Unable to contact University Authenticator."
        )
