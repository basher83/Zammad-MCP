"""Server tests for reply_to_article_id: the reply box is filled as the desktop Reply button does."""

from typing import Any
from unittest.mock import Mock

import pytest

from tests.drafts_support import article, saved_reply_article


def test_reply_defaults_to_latest_customer_email(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    articles = [
        article(2),
        article(3, sender="Customer", type="note"),
        article(4, sender="Agent"),
        article(5, **{"from": "latest@example.com"}, message_id="<latest@example.com>"),
    ]
    reply = saved_reply_article(draft_tools, draft_client, articles)
    assert reply["to"] == "latest@example.com"
    assert reply["in_reply_to"] == "<latest@example.com>"
    assert reply["subtype"] == "reply"
    assert reply["type"] == "email"


def test_reply_to_article_id_fills_from_that_article(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    articles = [
        article(2, cc="team@example.com", subject="Invoice", **{"from": "old@example.com"}),
        article(5, **{"from": "latest@example.com"}),
    ]
    reply = saved_reply_article(draft_tools, draft_client, articles, reply_to_article_id=2)
    assert reply["to"] == "old@example.com"
    assert reply["cc"] == "team@example.com"
    assert reply["subject"] == "Invoice"
    assert reply["in_reply_to"] == "<msg2@example.com>"
    assert reply["subtype"] == "reply"
    assert reply["type"] == "email"


def test_reply_to_uses_reply_to_before_from(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    articles = [article(2, reply_to="replies@example.com")]
    reply = saved_reply_article(draft_tools, draft_client, articles, reply_to_article_id=2)
    assert reply["to"] == "replies@example.com"


def test_reply_to_an_agent_email_goes_to_its_recipient(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    articles = [
        article(2, sender="Agent", to="customer@example.com", **{"from": "Agent via Support <support@example.com>"})
    ]
    reply = saved_reply_article(draft_tools, draft_client, articles, reply_to_article_id=2)
    assert reply["to"] == "customer@example.com"


def test_reply_keeps_ticket_title_when_article_subject_is_empty(
    draft_tools: dict[str, Any], draft_client: Mock
) -> None:
    articles = [article(2, subject="")]
    reply = saved_reply_article(draft_tools, draft_client, articles, reply_to_article_id=2)
    assert reply["subject"] == "Ticket title"


def test_explicit_to_cc_subject_win_over_filled_values(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    articles = [article(2, cc="team@example.com", subject="Invoice")]
    reply = saved_reply_article(
        draft_tools,
        draft_client,
        articles,
        reply_to_article_id=2,
        to="given@example.com",
        cc="given-cc@example.com",
        subject="Mine",
    )
    assert reply["to"] == "given@example.com"
    assert reply["cc"] == "given-cc@example.com"
    assert reply["subject"] == "Mine"
    assert reply["in_reply_to"] == "<msg2@example.com>"


@pytest.mark.parametrize(
    "articles, article_id",
    [
        ([article(2, type="note", sender="Agent")], 2),
        ([article(2)], 99),
    ],
    ids=["internal-note", "not-on-ticket"],
)
def test_reply_to_article_id_must_be_an_email_article_of_the_ticket(
    draft_tools: dict[str, Any], draft_client: Mock, articles: list[dict[str, Any]], article_id: int
) -> None:
    draft_client.get_ticket.return_value = {"id": 7, "title": "Ticket title", "articles": articles}
    with pytest.raises(ValueError, match="email article"):
        draft_tools["zammad_save_reply_in_progress"](ticket_id=7, body="x", reply_to_article_id=article_id)
    draft_client.create_taskbar.assert_not_called()
    draft_client.update_taskbar.assert_not_called()


def test_no_customer_email_leaves_reply_fields_unfilled(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    reply = saved_reply_article(draft_tools, draft_client, [article(4, sender="Agent")])
    assert reply["in_reply_to"] == ""
    assert reply["subtype"] == ""
    assert "to" not in reply
