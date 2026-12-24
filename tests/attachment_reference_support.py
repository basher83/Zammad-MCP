"""Supply fictional Zammad capabilities for attachment-reference tests."""

from functools import partial
from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_zammad.client import ZammadClient


def source_article():
    """Return source metadata with no real customer data."""
    return {
        "id": 72,
        "ticket_id": 41,
        "attachments": [
            {"id": 91, "filename": "report.pdf", "size": 8, "preferences": {"Mime-Type": "application/pdf"}}
        ],
    }


def created_article():
    """Return a realistic API response without upload data."""
    return {
        "id": 73,
        "ticket_id": 41,
        "body": "See attached",
        "type": "email",
        "internal": False,
        "sender": "Agent",
        "created_by_id": 12,
        "updated_by_id": 12,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z",
        "attachments": [{"id": 92, "filename": "report.pdf", "size": 8, "content_type": "application/pdf"}],
    }


def mock_reference_request(api: Mock, method: str, url: str, **options: Any) -> Mock:
    """Route raw requests to the test fixture's configured response doubles.

    Args:
        api: Mock SDK with test-controlled response data.
        method: HTTP method from the real client.
        url: Request URL from the real client.
        **options: Request options, including the JSON write payload.

    Returns:
        A buffered response double with the configured payload.

    Raises:
        AssertionError: If no fixture route matches the request.
    """
    article_url = api.ticket_article.url
    if method == "GET" and url.startswith(f"{article_url}/"):
        return Mock(status_code=200, json=Mock(return_value=api.ticket_article.find(int(url.rsplit("/", 1)[1]))))
    if method == "GET" and url.startswith(f"{api.url}ticket_attachment/"):
        return Mock(status_code=200, content=api.ticket_article_attachment.download())
    if method == "POST" and url == article_url:
        return Mock(status_code=201, json=Mock(return_value=api.ticket_article.create(options["json"])))
    raise AssertionError(f"Unexpected fixture request: {method} {url}")


@pytest.fixture
def attachment_api(monkeypatch: pytest.MonkeyPatch) -> tuple[ZammadClient, Mock]:
    """Provide the real client with a controlled external API boundary.

    The mock SDK's download method supplies fixture bytes only. Production
    downloads use raw session responses, not the SDK download method.

    Args:
        monkeypatch: Fixture used to forbid network access.

    Returns:
        The client and the API mock used to configure responses.
    """
    monkeypatch.setattr("requests.sessions.Session.request", reject_network)
    api = Mock()
    api.url = "https://example.invalid/api/v1/"
    api.ticket_article.url = f"{api.url}ticket_articles"
    api.session.request.side_effect = partial(mock_reference_request, api)
    api.user.me.return_value = {"id": 12}
    api.ticket_article.find.side_effect = lambda _identifier: source_article()
    api.ticket_article_attachment.download.return_value = b"%PDF-1.7"
    api.ticket_article.create.return_value = created_article()
    with patch("mcp_zammad.client.ZammadAPI", return_value=api):
        client = ZammadClient(url="https://example.invalid/api/v1", http_token="fictional-token")
    return client, api


def reject_network(*_args, **_kwargs):
    """Fail if a reference test escapes its supplied API capabilities."""
    raise AssertionError("Network access is forbidden in attachment-reference tests")
