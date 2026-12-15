"""Server tests for the reply in progress: read, create, update, internal flag and mobile entries."""

from typing import Any
from unittest.mock import Mock

from tests.drafts_support import open_reply_box


def test_get_reply_in_progress_found_and_missing(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = [
        {"id": 1, "key": "Ticket-8", "app": "desktop", "state": {"article": {"body": "other"}}},
        {"id": 2, "key": "Ticket-7", "app": "desktop", "state": {"article": {"body": "<p>mine</p>", "type": "email"}}},
    ]
    assert draft_tools["zammad_get_reply_in_progress"](ticket_id=7) == {
        "exists": True,
        "taskbar_id": 2,
        "article": {"body": "<p>mine</p>", "type": "email"},
    }
    assert draft_tools["zammad_get_reply_in_progress"](ticket_id=99) == {"exists": False}


def test_save_reply_in_progress_creates_entry_when_ticket_not_open(
    draft_tools: dict[str, Any], draft_client: Mock
) -> None:
    draft_client.list_taskbar.return_value = []
    draft_client.create_taskbar.return_value = {"id": 12}
    result = draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="a & b", to="x@example.com")
    entry = draft_client.create_taskbar.call_args.args[0]
    assert entry["key"] == "Ticket-7"
    assert entry["callback"] == "TicketZoom"
    assert entry["params"]["ticket_id"] == 7
    assert entry["state"]["article"]["body"] == "a &amp; b"
    assert entry["state"]["article"]["to"] == "x@example.com"
    assert entry["state"]["article"]["type"] == "email"
    draft_client.update_taskbar.assert_not_called()
    assert result == {"taskbar_id": 12, "created": True}


def test_save_reply_in_progress_updates_and_keeps_other_state(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = [
        {
            "id": 2,
            "key": "Ticket-7",
            "app": "desktop",
            "state": {"ticket": {"state_id": 2}, "article": {"cc": "keep@example.com"}},
        }
    ]
    draft_client.update_taskbar.return_value = {"id": 2}
    result = draft_tools["zammad_save_reply_in_progress"](
        ticket_id=7, body="<p>x</p>", content_type="text/html", type="note"
    )
    taskbar_id, entry = draft_client.update_taskbar.call_args.args
    assert taskbar_id == 2
    assert entry["state"]["ticket"] == {"state_id": 2}
    assert entry["state"]["article"] == {"cc": "keep@example.com", "body": "<p>x</p>", "type": "note"}
    draft_client.create_taskbar.assert_not_called()
    assert result == {"taskbar_id": 2, "created": False}


def test_new_reply_entry_is_a_public_email_by_default(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = []
    draft_client.create_taskbar.return_value = {"id": 12}
    draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="x")
    article = draft_client.create_taskbar.call_args.args[0]["state"]["article"]
    assert article["type"] == "email"
    assert article["internal"] is False


def test_new_reply_entry_can_be_an_internal_note(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = []
    draft_client.create_taskbar.return_value = {"id": 12}
    draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="x", type="note", internal=True)
    article = draft_client.create_taskbar.call_args.args[0]["state"]["article"]
    assert article["type"] == "note"
    assert article["internal"] is True


def test_existing_internal_note_keeps_type_and_flag_when_omitted(
    draft_tools: dict[str, Any], draft_client: Mock
) -> None:
    open_reply_box(draft_client, {"type": "note", "internal": True, "body": "old"})
    draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="new")
    article = draft_client.update_taskbar.call_args.args[1]["state"]["article"]
    assert article["type"] == "note"
    assert article["internal"] is True
    assert article["body"] == "new"


def test_existing_entry_switches_internal_flag_when_given(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    open_reply_box(draft_client, {"type": "note", "internal": True})
    draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="x", internal=False)
    article = draft_client.update_taskbar.call_args.args[1]["state"]["article"]
    assert article["internal"] is False
    assert article["type"] == "note"


def test_reply_lookup_ignores_mobile_taskbar_entries(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = [
        {"id": 4, "key": "Ticket-7", "app": "mobile", "state": {"article": {"body": "phone"}}},
    ]
    assert draft_tools["zammad_get_reply_in_progress"](ticket_id=7) == {"exists": False}


def test_save_skips_mobile_entry_and_creates_desktop_entry(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_taskbar.return_value = [
        {"id": 4, "key": "Ticket-7", "app": "mobile", "state": {"article": {"form_id": "phone", "body": "p"}}},
    ]
    draft_client.create_taskbar.return_value = {"id": 12}
    draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="x")
    draft_client.update_taskbar.assert_not_called()
    assert draft_client.create_taskbar.call_args.args[0]["app"] == "desktop"
