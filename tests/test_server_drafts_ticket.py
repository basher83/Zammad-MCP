"""Server tests for the shared draft tools of an existing ticket. The client is a double."""

import uuid
from typing import Any
from unittest.mock import Mock


def test_get_ticket_shared_draft(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_ticket_shared_draft.return_value = {
        "shared_draft_id": 5,
        "new_article": {"body": "x"},
        "ticket_attributes": {},
    }
    result = draft_tools["zammad_get_ticket_shared_draft"](ticket_id=7)
    draft_client.get_ticket_shared_draft.assert_called_once_with(7)
    assert result["exists"] is True
    assert result["shared_draft_id"] == 5


def test_get_ticket_shared_draft_none(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_ticket_shared_draft.return_value = None
    assert draft_tools["zammad_get_ticket_shared_draft"](ticket_id=7) == {"exists": False}


def test_save_ticket_shared_draft_escapes_plain_text(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.save_ticket_shared_draft.return_value = {"shared_draft_id": 9}
    result = draft_tools["zammad_save_ticket_shared_draft"](
        ticket_id=7, body="a <b> & c\nline2", content_type="text/plain", to="x@example.com", subject="Re: x"
    )
    ticket_id, new_article, attrs = draft_client.save_ticket_shared_draft.call_args.args
    assert ticket_id == 7
    assert new_article["body"] == "a &lt;b&gt; &amp; c<br>line2"
    assert new_article["content_type"] == "text/html"
    assert new_article["type"] == "email"
    assert new_article["internal"] is False
    assert new_article["to"] == "x@example.com"
    assert "cc" not in new_article
    assert uuid.UUID(new_article["form_id"]).version == 4
    assert attrs == {}
    assert result == {"shared_draft_id": 9}


def test_save_ticket_shared_draft_html_kept(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.save_ticket_shared_draft.return_value = {"shared_draft_id": 9}
    draft_tools["zammad_save_ticket_shared_draft"](ticket_id=7, body="<p>hi</p>", content_type="text/html")
    assert draft_client.save_ticket_shared_draft.call_args.args[1]["body"] == "<p>hi</p>"


def test_shared_draft_plain_text_is_the_default(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.save_ticket_shared_draft.return_value = {"shared_draft_id": 9}
    draft_tools["zammad_save_ticket_shared_draft"](ticket_id=7, body="a <b> & c")
    assert draft_client.save_ticket_shared_draft.call_args.args[1]["body"] == "a &lt;b&gt; &amp; c"


def test_delete_ticket_shared_draft(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.delete_ticket_shared_draft.return_value = {"shared_draft_id": 5}
    assert draft_tools["zammad_delete_ticket_shared_draft"](ticket_id=7) == {"shared_draft_id": 5}
    draft_client.delete_ticket_shared_draft.assert_called_once_with(7)
