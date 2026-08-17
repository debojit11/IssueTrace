MOCK_ISSUE = {
    "number": 42,
    "title": "Expired refresh token returns 500 error",
    "body": (
        "When a refresh token has expired, the API returns "
        "HTTP 500 instead of HTTP 401. "
        "Valid refresh tokens continue to work normally."
    ),
}


MOCK_REPOSITORY = {
    "name": "demo-auth-api",

    "files": {
        "src/auth/tokens.py": """
import jwt


def decode_refresh_token(token: str, secret: str):
    payload = jwt.decode(
        token,
        secret,
        algorithms=["HS256"],
    )

    return payload
""",

        "src/api/auth.py": """
from src.auth.tokens import decode_refresh_token


def refresh_access_token(
    refresh_token: str,
    secret: str,
):
    payload = decode_refresh_token(
        refresh_token,
        secret,
    )

    return {
        "access_token": create_access_token(
            payload["user_id"]
        )
    }
""",

        "src/models/user.py": """
class User:
    def __init__(self, user_id: int):
        self.user_id = user_id
""",

        "tests/test_auth.py": """
def test_valid_refresh_token():
    response = client.post(
        "/refresh",
        json={
            "refresh_token": valid_refresh_token
        },
    )

    assert response.status_code == 200


def test_invalid_refresh_token():
    response = client.post(
        "/refresh",
        json={
            "refresh_token": "invalid-token"
        },
    )

    assert response.status_code == 401
""",

        "pyproject.toml": """
[project]
dependencies = [
    "pyjwt",
    "fastapi",
]
""",
    },
}