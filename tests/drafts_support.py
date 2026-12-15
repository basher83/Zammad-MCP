"""Plain helpers for the draft tests: constants, response doubles and Zammad payloads.

Nothing here is a fixture; the fixtures live in ``tests/conftest.py``.
"""

import re
from collections.abc import Callable
from typing import Any
from unittest.mock import Mock

URL = "https://test.zammad.com/api/v1"

DRAFT_TOOLS = [
    "zammad_get_ticket_shared_draft",
    "zammad_save_ticket_shared_draft",
    "zammad_delete_ticket_shared_draft",
    "zammad_list_new_ticket_drafts",
    "zammad_get_new_ticket_draft",
    "zammad_save_new_ticket_draft",
    "zammad_delete_new_ticket_draft",
    "zammad_get_reply_in_progress",
    "zammad_save_reply_in_progress",
]


def response(payload: object = None, status: int = 200, content: bytes | None = None) -> Mock:
    """Return a double of a requests response.

    Args:
        payload: Value that ``json()`` returns.
        status: HTTP status code.
        content: Optional. Raw body; a one-byte body when omitted.

    Returns:
        The response double.
    """
    double = Mock()
    double.status_code = status
    double.json.return_value = payload
    double.text = str(payload)
    double.content = b"x" if content is None else content
    return double


def last_request(transport: Mock) -> tuple[str, str, dict[str, Any]]:
    """Return method, URL and keyword arguments of the last request on the transport.

    Args:
        transport: The session double of the ``draft_transport`` fixture.

    Returns:
        The method, the URL and the keyword arguments of the last ``request`` call.
    """
    args, kwargs = transport.request.call_args
    return args[0], args[1], kwargs


def group(group_id: int, name: str) -> dict[str, Any]:
    """Return a group as Zammad sends it; the server builds a Group model from every entry.

    Args:
        group_id: Group ID.
        name: Group name.

    Returns:
        The group payload.
    """
    return {"id": group_id, "name": name, "created_at": "2024-01-01T00:00:00Z", "updated_at": "2024-01-01T00:00:00Z"}


def article(article_id: int, **fields: Any) -> dict[str, Any]:
    """Return a ticket article as Zammad sends it; a customer email unless ``fields`` say otherwise.

    Args:
        article_id: Article ID; the addresses, subject and message id are built from it.
        **fields: Values that replace the defaults.

    Returns:
        The article payload.
    """
    base: dict[str, Any] = {
        "id": article_id,
        "sender": "Customer",
        "type": "email",
        "from": f"customer{article_id}@example.com",
        "to": "support@example.com",
        "cc": "",
        "reply_to": None,
        "subject": f"Question {article_id}",
        "message_id": f"<msg{article_id}@example.com>",
    }
    return {**base, **fields}


def open_reply_box(client: Mock, reply: dict[str, Any] | None) -> None:
    """Make ticket 7 open on the desktop, with ``reply`` in its reply box.

    Args:
        client: The ``draft_client`` double.
        reply: Article state of the reply box; None leaves the state empty.
    """
    state = {"article": reply} if reply is not None else {}
    client.list_taskbar.return_value = [{"id": 2, "key": "Ticket-7", "app": "desktop", "state": state}]
    client.update_taskbar.return_value = {"id": 2}


def zammad_email_search(users: list[dict[str, Any]]) -> Callable[..., list[dict[str, Any]]]:
    """Return a fake of the Zammad user search for ``email:"..."`` phrases.

    Args:
        users: Users the fake search knows.

    Returns:
        A search function that returns the users whose email matches the phrase, case ignored.
    """
    phrase = re.compile(r'^email:"((?:[^"\\]|\\.)*)"$')

    def search(query: str, page: int = 1, per_page: int = 25) -> list[dict[str, Any]]:
        match = phrase.match(query)
        if match is None or per_page < 50:
            return []
        wanted = re.sub(r"\\(.)", r"\1", match.group(1)).lower()
        return [user for user in users if str(user["email"]).lower() == wanted]

    return search


def saved_reply_article(
    tools: dict[str, Any], client: Mock, articles: list[dict[str, Any]], **args: Any
) -> dict[str, Any]:
    """Save a reply on ticket 7, which holds ``articles``, and return the reply-box article written.

    Args:
        tools: The ``draft_tools`` fixture.
        client: The ``draft_client`` double.
        articles: Articles of ticket 7.
        **args: Extra arguments for ``zammad_save_reply_in_progress``.

    Returns:
        The article of the new taskbar entry.
    """
    client.get_ticket.return_value = {"id": 7, "title": "Ticket title", "articles": articles}
    client.list_taskbar.return_value = []
    client.create_taskbar.return_value = {"id": 12}
    tools["zammad_save_reply_in_progress"](ticket_id=7, body="x", **args)
    return client.create_taskbar.call_args.args[0]["state"]["article"]
