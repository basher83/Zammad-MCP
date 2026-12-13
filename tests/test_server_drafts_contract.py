"""Contract tests for the nine draft tools: names, no send path, annotations and wording."""

from typing import Any
from unittest.mock import Mock, patch

import pytest
from fastmcp import Client

from mcp_zammad.server import ZammadMCPServer
from tests.drafts_support import DRAFT_TOOLS

REPLACING_SAVE_TOOLS = [
    "zammad_save_ticket_shared_draft",
    "zammad_save_new_ticket_draft",
    "zammad_save_reply_in_progress",
]

TOOL_ARGUMENTS: dict[str, dict[str, Any]] = {
    "zammad_get_ticket_shared_draft": {"ticket_id": 1},
    "zammad_save_ticket_shared_draft": {"ticket_id": 1, "body": "b"},
    "zammad_delete_ticket_shared_draft": {"ticket_id": 1},
    "zammad_list_new_ticket_drafts": {},
    "zammad_get_new_ticket_draft": {"draft_id": 1},
    "zammad_save_new_ticket_draft": {"name": "n", "group": "1"},
    "zammad_delete_new_ticket_draft": {"draft_id": 1},
    "zammad_get_reply_in_progress": {"ticket_id": 1},
    "zammad_save_reply_in_progress": {"ticket_id": 1, "body": "b"},
}


def test_all_nine_tools_registered_and_none_sends(draft_tools: dict[str, Any]) -> None:
    for name in DRAFT_TOOLS:
        assert name in draft_tools
    draft_like = {n for n in draft_tools if "draft" in n or "reply_in_progress" in n}
    assert draft_like == set(DRAFT_TOOLS)
    assert not any(word in n for n in draft_like for word in ("send", "submit", "article"))


@pytest.mark.parametrize("name", DRAFT_TOOLS)
def test_no_tool_touches_article_create_or_raw_api(draft_tools: dict[str, Any], draft_client: Mock, name: str) -> None:
    """Run every tool; the spec'd mock forbids ``api`` and add_article/create_ticket must stay unused."""
    draft_client.get_ticket_shared_draft.return_value = None
    draft_client.save_ticket_shared_draft.return_value = {}
    draft_client.delete_ticket_shared_draft.return_value = {}
    draft_client.list_new_ticket_drafts.return_value = []
    draft_client.get_new_ticket_draft.return_value = {}
    draft_client.create_new_ticket_draft.return_value = {}
    draft_client.delete_new_ticket_draft.return_value = {}
    draft_client.list_taskbar.return_value = []
    draft_client.create_taskbar.return_value = {}
    draft_tools[name](**TOOL_ARGUMENTS[name])
    for forbidden in ("add_article", "create_ticket", "update_ticket", "merge_tickets"):
        getattr(draft_client, forbidden).assert_not_called()


@pytest.mark.asyncio
async def test_replacing_save_tools_are_destructive_and_say_replaces() -> None:
    with patch("mcp_zammad.server.ZammadClient", return_value=Mock()):
        server = ZammadMCPServer()
        async with Client(server.mcp) as mcp_client:
            listed = {tool.name: tool for tool in await mcp_client.list_tools()}
    for name in REPLACING_SAVE_TOOLS:
        assert listed[name].annotations is not None
        assert listed[name].annotations.destructive_hint is True, name
        assert "replaces" in (listed[name].description or ""), name
