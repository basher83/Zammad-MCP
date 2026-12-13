"""Client tests for the shared draft of an existing ticket.

No test reaches a real Zammad: the ``draft_transport`` double is the session under the client.
"""

from unittest.mock import Mock

import pytest

from mcp_zammad.client import ZammadAPIError, ZammadClient
from tests.drafts_support import URL, last_request, response


def test_get_ticket_shared_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response(
        {
            "shared_draft_id": 5,
            "assets": {
                "TicketSharedDraftZoom": {
                    "5": {"id": 5, "new_article": {"body": "<p>hi</p>"}, "ticket_attributes": {"state_id": 2}}
                }
            },
        }
    )
    result = draft_zammad.get_ticket_shared_draft(12)
    assert result == {
        "shared_draft_id": 5,
        "new_article": {"body": "<p>hi</p>"},
        "ticket_attributes": {"state_id": 2},
    }
    method, url, _ = last_request(draft_transport)
    assert (method, url) == ("GET", f"{URL}/tickets/12/shared_draft")


def test_get_ticket_shared_draft_none(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": None, "assets": None})
    assert draft_zammad.get_ticket_shared_draft(12) is None


def test_get_ticket_shared_draft_missing_asset(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 5, "assets": {}})
    result = draft_zammad.get_ticket_shared_draft(12)
    assert result is not None
    assert result["new_article"] == {}


def test_get_ticket_shared_draft_404(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "Couldn't find Ticket"}, status=404)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.get_ticket_shared_draft(999)
    assert exc.value.status_code == 404


def test_save_ticket_shared_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 7, "assets": {}})
    result = draft_zammad.save_ticket_shared_draft(12, {"body": "x"}, {"state_id": 2})
    assert result == {"shared_draft_id": 7}
    method, url, kwargs = last_request(draft_transport)
    assert (method, url) == ("PUT", f"{URL}/tickets/12/shared_draft")
    assert kwargs["json"] == {"new_article": {"body": "x"}, "ticket_attributes": {"state_id": 2}}


def test_save_ticket_shared_draft_403(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "forbidden"}, status=403)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.save_ticket_shared_draft(12, {}, {})
    assert exc.value.status_code == 403


def test_delete_ticket_shared_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 7})
    assert draft_zammad.delete_ticket_shared_draft(12) == {"shared_draft_id": 7}
    assert last_request(draft_transport)[:2] == ("DELETE", f"{URL}/tickets/12/shared_draft")


def test_delete_ticket_shared_draft_no_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "undefined method"}, status=500)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.delete_ticket_shared_draft(12)
    assert exc.value.status_code == 500
