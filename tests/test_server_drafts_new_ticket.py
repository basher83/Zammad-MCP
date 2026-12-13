"""Server tests for the new-ticket draft tools: groups, customers and content. The client is a double."""

from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_zammad.client import ZammadClient
from tests.drafts_support import group, zammad_email_search
from tests.groups_support import PagedGroupResource


@pytest.fixture
def paged_groups(draft_client: Mock) -> Mock:
    """Route get_groups of the double through the real paging client, over a fake of 12 groups.

    Args:
        draft_client: The client double the tools use.

    Returns:
        The client double.
    """
    with patch("mcp_zammad.client.ZammadAPI") as api:
        api.return_value.group = PagedGroupResource([group(i, f"Group {i}") for i in range(1, 13)])
        real = ZammadClient(url="https://zammad.example/api/v1", http_token="test-token")
    draft_client.get_groups.side_effect = real.get_groups
    return draft_client


def test_list_new_ticket_drafts_filters_by_group_name(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.list_new_ticket_drafts.return_value = [
        {"id": 1, "name": "a", "group_id": 2},
        {"id": 2, "name": "b", "group_id": 3},
    ]
    draft_client.get_groups.return_value = [group(2, "Users"), group(3, "Sales")]
    assert draft_tools["zammad_list_new_ticket_drafts"](group="sales") == [{"id": 2, "name": "b", "group_id": 3}]
    assert len(draft_tools["zammad_list_new_ticket_drafts"]()) == 2


def test_get_new_ticket_draft(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_new_ticket_draft.return_value = {"id": 4, "name": "n", "group_id": 2, "content": {"title": "t"}}
    assert draft_tools["zammad_get_new_ticket_draft"](draft_id=4)["content"] == {"title": "t"}
    draft_client.get_new_ticket_draft.assert_called_once_with(4)


def test_save_new_ticket_draft_creates(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_groups.return_value = [group(2, "Users")]
    draft_client.search_users.return_value = [{"id": 11, "email": "Cust@Example.com"}]
    draft_client.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    result = draft_tools["zammad_save_new_ticket_draft"](
        name="Offer",
        group="Users",
        title="Hire",
        customer="cust@example.com",
        to="cust@example.com",
        subject="Hire",
        body="line1\nline2",
        content_type="text/plain",
    )
    name, group_id, content = draft_client.create_new_ticket_draft.call_args.args
    assert (name, group_id) == ("Offer", 2)
    assert content == {
        "formSenderType": "email-out",
        "customer_id": 11,
        "customer_id_completion": "Cust@Example.com",
        "title": "Hire",
        "to": "cust@example.com",
        "subject": "Hire",
        "body": "line1<br>line2",
    }
    draft_client.update_new_ticket_draft.assert_not_called()
    assert result == {"shared_draft_id": 6}


def test_save_new_ticket_draft_updates_existing_draft(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.update_new_ticket_draft.return_value = {"shared_draft_id": 6}
    result = draft_tools["zammad_save_new_ticket_draft"](name="n", group="2", body="b", draft_id=6)
    draft_client.update_new_ticket_draft.assert_called_once_with(
        6, "n", 2, {"formSenderType": "email-out", "body": "b"}
    )
    draft_client.create_new_ticket_draft.assert_not_called()
    assert result == {"shared_draft_id": 6}


def test_save_new_ticket_draft_numeric_group_and_customer(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_user.return_value = {"id": 11, "email": "c@example.com"}
    draft_client.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    draft_tools["zammad_save_new_ticket_draft"](name="n", group="2", customer="11", article_type="phone-in")
    _, group_id, content = draft_client.create_new_ticket_draft.call_args.args
    assert group_id == 2
    assert content["customer_id"] == 11
    assert content["formSenderType"] == "phone-in"
    draft_client.get_groups.assert_not_called()


def test_save_new_ticket_draft_unknown_group_and_customer(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_groups.return_value = []
    with pytest.raises(ValueError, match="Group"):
        draft_tools["zammad_save_new_ticket_draft"](name="n", group="Nope")
    draft_client.search_users.return_value = []
    with pytest.raises(ValueError, match="Customer"):
        draft_tools["zammad_save_new_ticket_draft"](name="n", group="2", customer="x@example.com")
    draft_client.create_new_ticket_draft.assert_not_called()


def test_new_ticket_draft_plain_text_is_the_default(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    draft_tools["zammad_save_new_ticket_draft"](name="n", group="2", body="a <b>")
    _, _, content = draft_client.create_new_ticket_draft.call_args.args
    assert content["body"] == "a &lt;b&gt;"


def test_save_new_ticket_draft_finds_customer_with_plus_and_dot_in_email(
    draft_tools: dict[str, Any], draft_client: Mock
) -> None:
    draft_client.get_groups.return_value = [group(2, "Users")]
    draft_client.search_users.side_effect = zammad_email_search([{"id": 21, "email": "Jane.Doe+offers@Example.com"}])
    draft_client.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    draft_tools["zammad_save_new_ticket_draft"](name="n", group="Users", customer="jane.doe+offers@example.com")
    _, _, content = draft_client.create_new_ticket_draft.call_args.args
    assert content["customer_id"] == 21
    assert content["customer_id_completion"] == "Jane.Doe+offers@Example.com"


def test_save_new_ticket_draft_names_email_when_customer_not_found(
    draft_tools: dict[str, Any], draft_client: Mock
) -> None:
    draft_client.get_groups.return_value = [group(2, "Users")]
    draft_client.search_users.side_effect = zammad_email_search([{"id": 21, "email": "other@example.com"}])
    with pytest.raises(ValueError, match=r"jane\.doe\+offers@example\.com"):
        draft_tools["zammad_save_new_ticket_draft"](name="n", group="Users", customer="jane.doe+offers@example.com")
    draft_client.create_new_ticket_draft.assert_not_called()


def test_save_new_ticket_draft_finds_group_after_the_first_page(
    draft_tools: dict[str, Any], paged_groups: Mock
) -> None:
    paged_groups.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    draft_tools["zammad_save_new_ticket_draft"](name="n", group="group 11")
    assert paged_groups.create_new_ticket_draft.call_args.args[1] == 11


def test_group_lookups_share_one_cached_group_list(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.get_groups.return_value = [group(2, "Users"), group(3, "Sales")]
    draft_client.create_new_ticket_draft.return_value = {"shared_draft_id": 6}
    draft_tools["zammad_save_new_ticket_draft"](name="a", group="Sales")
    draft_tools["zammad_save_new_ticket_draft"](name="b", group="Users")
    assert draft_client.get_groups.call_count == 1


def test_delete_new_ticket_draft(draft_tools: dict[str, Any], draft_client: Mock) -> None:
    draft_client.delete_new_ticket_draft.return_value = {"shared_draft_id": 4}
    assert draft_tools["zammad_delete_new_ticket_draft"](draft_id=4) == {"shared_draft_id": 4}
    draft_client.delete_new_ticket_draft.assert_called_once_with(4)
