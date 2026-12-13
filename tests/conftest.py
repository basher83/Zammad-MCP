"""Shared pytest fixtures and utilities for test suite."""

from collections.abc import Callable, Iterator
from typing import Any
from unittest.mock import Mock, patch

import pytest

from mcp_zammad.client import ZammadClient
from mcp_zammad.server import ZammadMCPServer
from tests.drafts_support import URL


@pytest.fixture
def decorator_capturer():
    """Factory for capturing functions decorated by MCP decorators.

    Returns a function that creates a capture wrapper for any decorator.
    The wrapper intercepts decorated functions and stores them in a dict
    while still calling the original decorator.

    Usage:
        captured, wrapper = decorator_capturer(server.mcp.tool)
        server.mcp.tool = wrapper
        server._setup_tools()
        # Now captured contains all registered tools

    Returns:
        Function that takes an original decorator and returns (captured_dict, wrapper_func)
    """

    def _capture(original_decorator: Callable[..., Any]) -> tuple[dict[str, Any], Callable[..., Any]]:
        """Create a capture wrapper for a decorator.

        Args:
            original_decorator: The original decorator to wrap

        Returns:
            Tuple of (captured functions dict, wrapper decorator)
        """
        captured: dict[str, Any] = {}

        def wrapper(name_or_template: str | None = None, **kwargs: Any) -> Callable[[Callable[..., Any]], Any]:
            """Wrapper decorator that captures the decorated function.

            Args:
                name_or_template: Name or URI template for the decorated function
                **kwargs: Additional keyword arguments for the decorator

            Returns:
                Decorator function
            """

            def decorator(func: Callable[..., Any]) -> Any:
                """Inner decorator that captures and delegates.

                Args:
                    func: Function being decorated

                Returns:
                    Result from original decorator
                """
                # Capture using function name as key, or provided name/template
                key = func.__name__ if name_or_template is None else name_or_template
                captured[key] = func
                # Still call original decorator to maintain normal behavior
                return original_decorator(name_or_template, **kwargs)(func)

            return decorator

        return captured, wrapper

    return _capture


@pytest.fixture
def draft_transport() -> Iterator[Mock]:
    """Patch ZammadAPI and yield the session double that every draft request reaches.

    Yields:
        The session double; a draft call arrives as ``request(METHOD, url, ...)``.
    """
    with patch("mcp_zammad.client.ZammadAPI") as mock_api:
        instance = Mock()
        mock_api.return_value = instance
        yield instance.session


@pytest.fixture
def draft_zammad(draft_transport: Mock) -> ZammadClient:
    """Return a real ZammadClient on the ``draft_transport`` double.

    Args:
        draft_transport: Patches ZammadAPI before the client is built.

    Returns:
        The client.
    """
    return ZammadClient(url=URL, http_token="test-token")


@pytest.fixture
def draft_client() -> Mock:
    """Return a double with the method names of the real client, for the draft tools.

    Touching ``api`` raises, so no article path can hide. Ticket 7 has no articles.

    Returns:
        The client double.
    """
    double = Mock(spec=ZammadClient)
    double.get_ticket.return_value = {"id": 7, "title": "Ticket title", "articles": []}
    return double


@pytest.fixture
def draft_tools(draft_client: Mock, decorator_capturer: Callable[..., Any]) -> dict[str, Any]:
    """Register every tool on a server that uses ``draft_client`` and return the tool functions.

    Args:
        draft_client: The client double the tools use.
        decorator_capturer: Captures the functions given to ``mcp.tool``.

    Returns:
        The tool functions by name.
    """
    with patch("mcp_zammad.server.ZammadClient"):
        server = ZammadMCPServer()
    server.client = draft_client
    captured, wrapper = decorator_capturer(server.mcp.tool)
    server.mcp.tool = wrapper  # type: ignore[method-assign]
    server.get_client = lambda: draft_client  # type: ignore[method-assign]
    server._setup_tools()
    return captured
