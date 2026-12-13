"""Client tests for the taskbar, the draft response bodies and the taskbar model.

No test reaches a real Zammad: the ``draft_transport`` double is the session under the client.
"""

from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from mcp_zammad.client import ZammadAPIError, ZammadClient
from mcp_zammad.models import TaskbarEntry
from tests.drafts_support import URL, last_request, response


def test_list_taskbar(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response([{"id": 1, "key": "Ticket-12"}])
    assert draft_zammad.list_taskbar() == [{"id": 1, "key": "Ticket-12"}]
    assert last_request(draft_transport)[:2] == ("GET", f"{URL}/taskbar")


def test_list_taskbar_unexpected_shape(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"oops": 1})
    assert draft_zammad.list_taskbar() == []


def test_list_taskbar_404(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"error": "nf"}, status=404)
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.list_taskbar()
    assert exc.value.status_code == 404


def test_create_taskbar(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    entry = TaskbarEntry(key="Ticket-12", callback="TicketZoom", params={"ticket_id": 12}).model_dump()
    draft_transport.request.return_value = response({"id": 3, **entry})
    result = draft_zammad.create_taskbar(entry)
    assert result["id"] == 3
    method, url, kwargs = last_request(draft_transport)
    assert (method, url) == ("POST", f"{URL}/taskbar")
    assert kwargs["json"]["app"] == "desktop"


def test_update_taskbar(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response({"id": 3})
    draft_zammad.update_taskbar(3, {"state": {"article": {"body": "y"}}})
    method, url, kwargs = last_request(draft_transport)
    assert (method, url) == ("PUT", f"{URL}/taskbar/3")
    assert kwargs["json"] == {"state": {"article": {"body": "y"}}}


def test_update_taskbar_422(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response("bad", status=422)
    draft_transport.request.return_value.json.side_effect = ValueError
    draft_transport.request.return_value.text = "bad"
    with pytest.raises(ZammadAPIError) as exc:
        draft_zammad.update_taskbar(3, {})
    assert exc.value.body == "bad"


def test_empty_and_malformed_success_bodies(draft_zammad: ZammadClient, draft_transport: Mock) -> None:
    draft_transport.request.return_value = response(None, status=204, content=b"")
    assert draft_zammad.delete_new_ticket_draft(1) == {"shared_draft_id": None}
    bad = response(None)
    bad.json.side_effect = ValueError
    draft_transport.request.return_value = bad
    with pytest.raises(ZammadAPIError):
        draft_zammad.list_taskbar()


def test_models_reject_bad_input() -> None:
    with pytest.raises(ValidationError):
        TaskbarEntry(key="k", callback="c", unknown=1)  # type: ignore[call-arg]
