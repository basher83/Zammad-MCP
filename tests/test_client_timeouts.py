"""Tests that direct session calls of list_tags and merge_tickets carry the request timeout.

The client wraps the zammad-py session in ResilientSession, so the double is the
underlying transport and every verb arrives as `request(METHOD, url, **kwargs)`.
"""

from collections.abc import Callable, Generator
from unittest.mock import Mock, patch

import pytest

from mcp_zammad.client import REQUEST_TIMEOUT_SECONDS, ZammadClient

URL = "https://test.zammad.com/api/v1"


@pytest.fixture
def transport() -> Generator[Mock, None, None]:
    """Return the raw session double the client wraps, with a response for any verb."""
    with patch("mcp_zammad.client.ZammadAPI") as mock_api:
        instance = Mock()
        mock_api.return_value = instance
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"result": "success", "target_ticket": {"id": 20}}
        instance.session.request.return_value = response
        yield instance.session


@pytest.mark.parametrize(
    "call",
    [
        lambda client: client.list_tags(),
        lambda client: client.merge_tickets(10, target_ticket_number="20002"),
    ],
    ids=["list_tags", "merge_tickets"],
)
def test_direct_session_calls_are_bounded_by_the_request_timeout(
    transport: Mock, call: Callable[[ZammadClient], object]
) -> None:
    client = ZammadClient(url=URL, http_token="test-token")

    call(client)

    timeouts = [sent.kwargs.get("timeout") for sent in transport.request.call_args_list]
    assert timeouts
    assert set(timeouts) == {REQUEST_TIMEOUT_SECONDS}
