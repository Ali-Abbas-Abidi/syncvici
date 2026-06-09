"""VICIdial non-agent API client for list management."""

import requests

DEFAULT_BASE_URL = "https://sectem.sigmadialer.com/vicidial/non_agent_api.php"


def _api_get(
    base_url: str,
    user: str,
    password: str,
    *,
    function: str,
    extra_params: dict | None = None,
    timeout: int = 30,
) -> tuple[int, str]:
    params = {
        "source": "python_desktop_app",
        "user": user,
        "pass": password,
        "function": function,
    }
    if extra_params:
        params.update(extra_params)

    response = requests.get(base_url, params=params, timeout=timeout)
    return response.status_code, response.text


def verify_credentials(
    *,
    base_url: str,
    user: str,
    password: str,
    timeout: int = 30,
) -> tuple[bool, str]:
    """Validate API user/password. Returns (ok, message)."""
    try:
        status_code, body = _api_get(
            base_url, user, password, function="version", timeout=timeout
        )
    except requests.RequestException as exc:
        return False, str(exc)

    text = body.strip()
    upper = text.upper()

    if status_code != 200:
        return False, f"Server returned HTTP {status_code}."

    if "ERROR: INVALID USERNAME" in upper or "ERROR: INVALID PASSWORD" in upper:
        return False, "Invalid username or password."

    if upper.startswith("ERROR:") or "ERROR:" in upper[:80]:
        return False, text

    if upper.startswith("VERSION:"):
        return True, "Signed in successfully."

    return False, text or "Unexpected response from server."


def add_list(
    *,
    base_url: str,
    user: str,
    password: str,
    list_id: str,
    list_name: str,
    list_description: str,
    campaign_id: str,
    active: str = "Y",
    timeout: int = 30,
) -> tuple[int, str]:
    """Submit add_list request. Returns (status_code, response_text)."""
    return _api_get(
        base_url,
        user,
        password,
        function="add_list",
        extra_params={
            "list_id": list_id,
            "list_name": list_name,
            "list_description": list_description,
            "campaign_id": campaign_id,
            "active": active,
        },
        timeout=timeout,
    )
