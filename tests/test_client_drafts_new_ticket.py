"""Client tests for the shared drafts of the new-ticket screen.

No test reaches a real Zammad: the ``draft_transport`` double is the session under the client.
"""

from unittest.mock import Mock

import pytest

from mcp_zammad.client import ZammadAPIError, ZammadClient
from tests.drafts_support import URL, last_request, response


def test_list_new_ticket_drafts(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response(
        {
            "shared_draft_ids": [1, 2],
            "assets": {
                # Zammad keys assets by the app model name, without "::" (seen live 18 Nov 2026).
                "TicketSharedDraftStart": {
                    "1": {"id": 1, "name": "Rental", "group_id": 3},
                    "2": {"id": 2, "name": "Fine", "group_id": 4},
                }
            },
        }
    )
    assert draft_zammad.list_new_ticket_drafts() == [
        {"id": 1, "name": "Rental", "group_id": 3},
        {"id": 2, "name": "Fine", "group_id": 4},
    ]
    assert last_request(draft_transport)[:2] == ("GET", f"{URL}/tickets/shared_drafts")


def test_list_new_ticket_drafts_ignores_class_name_key(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    """Only the exact asset key Zammad sends is read; a "::" spelling is not a fallback."""
    draft_transport.request.return_value = response(
        {
            "shared_draft_ids": [5],
            "assets": {"Ticket::SharedDraftStart": {"5": {"id": 5, "name": "Old", "group_id": 2}}},
        }
    )
    assert draft_zammad.list_new_ticket_drafts() == [{"id": 5, "name": None, "group_id": None}]


def test_list_new_ticket_drafts_missing_asset_gives_none(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    """An id with no asset record is still listed, with name and group None."""
    draft_transport.request.return_value = response({"shared_draft_ids": [9], "assets": {}})
    assert draft_zammad.list_new_ticket_drafts() == [{"id": 9, "name": None, "group_id": None}]


def test_list_new_ticket_drafts_empty(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_ids": [], "assets": {}})
    assert draft_zammad.list_new_ticket_drafts() == []


def test_get_new_ticket_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response(
        {
            "shared_draft_id": 1,
            "shared_draft_content": {"title": "T", "body": "<p>b</p>"},
            "assets": {"TicketSharedDraftStart": {"1": {"id": 1, "name": "Rental", "group_id": 3}}},
        }
    )
    assert draft_zammad.get_new_ticket_draft(1) == {
        "id": 1,
        "name": "Rental",
        "group_id": 3,
        "content": {"title": "T", "body": "<p>b</p>"},
    }
    assert last_request(draft_transport)[:2] == ("GET", f"{URL}/tickets/shared_drafts/1")


def test_get_new_ticket_draft_404(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "not found"}, status=404)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.get_new_ticket_draft(99)
    assert exc.value.status_code == 404


def test_create_new_ticket_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 9, "assets": {}})
    result = draft_zammad.create_new_ticket_draft("Rental", 3, {"body": "b"})
    assert result == {"shared_draft_id": 9}
    method, url, kwargs = last_request(draft_transport)
    assert (method, url) == ("POST", f"{URL}/tickets/shared_drafts")
    assert kwargs["json"] == {"name": "Rental", "group_id": 3, "content": {"body": "b"}}


def test_create_new_ticket_draft_422(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "Name can't be blank"}, status=422)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.create_new_ticket_draft("", 3, {})
    assert exc.value.status_code == 422


def test_update_new_ticket_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 9})
    result = draft_zammad.update_new_ticket_draft(9, "N", 3, {"body": "b"})
    assert result == {"shared_draft_id": 9}
    method, url, kwargs = last_request(draft_transport)
    assert (method, url) == ("PUT", f"{URL}/tickets/shared_drafts/9")
    assert kwargs["json"] == {"name": "N", "group_id": 3, "content": {"body": "b"}}


def test_delete_new_ticket_draft(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"shared_draft_id": 9})
    assert draft_zammad.delete_new_ticket_draft(9) == {"shared_draft_id": 9}
    assert last_request(draft_transport)[:2] == ("DELETE", f"{URL}/tickets/shared_drafts/9")


def test_delete_new_ticket_draft_404(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "nf"}, status=404)
    with pytest.raises(ZammadAPIError):
        draft_zammad.delete_new_ticket_draft(9)
