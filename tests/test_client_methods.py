"""Tests for ZammadClient methods to improve coverage."""

import os
import pathlib
from collections.abc import Generator
from datetime import date, datetime, timezone
from unittest.mock import Mock, patch

import pytest
import requests
from pydantic import ValidationError

from mcp_zammad.client import REQUEST_TIMEOUT_SECONDS, ZammadClient
from mcp_zammad.models import TicketSearchParams

# Test constants to avoid magic numbers
EXPECTED_TWO_RESULTS = 2
EXPECTED_THREE_RESULTS = 3


class TestZammadClientMethods:
    """Test ZammadClient methods."""

    @pytest.fixture
    def mock_zammad_api(self) -> Generator[Mock, None, None]:
        """Mock the underlying zammad_py.ZammadAPI."""
        with patch("mcp_zammad.client.ZammadAPI") as mock_api:
            yield mock_api

    def test_get_organization(self, mock_zammad_api: Mock) -> None:
        """Test get_organization method."""
        mock_instance = Mock()
        mock_instance.organization.find.return_value = {
            "id": 1,
            "name": "Test Org",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-01T00:00:00Z",
        }
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_organization(1)

        assert result["id"] == 1
        assert result["name"] == "Test Org"
        mock_instance.organization.find.assert_called_once_with(1)

    def test_search_organizations(self, mock_zammad_api: Mock) -> None:
        """Test search_organizations method."""
        mock_instance = Mock()
        mock_instance.organization.search.return_value = [{"id": 1, "name": "Org 1"}, {"id": 2, "name": "Org 2"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.search_organizations("test", page=1, per_page=25)

        assert len(result) == EXPECTED_TWO_RESULTS
        assert result[0]["name"] == "Org 1"
        mock_instance.organization.search.assert_called_once_with(
            "test", filters={"page": 1, "per_page": 25, "expand": "true"}
        )

    def test_update_ticket(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket method."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {"id": 1, "title": "Updated Title", "state": "open"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.update_ticket(1, title="Updated Title", state="open")

        assert result["title"] == "Updated Title"
        mock_instance.ticket.update.assert_called_once_with(1, {"title": "Updated Title", "state": "open"})

    def test_update_ticket_with_customer(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket method with customer reassignment."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {
            "id": 1,
            "title": "Updated Title",
            "customer": {"email": "new@example.com"},
        }
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.update_ticket(1, customer="new@example.com")

        assert result["customer"]["email"] == "new@example.com"
        mock_instance.ticket.update.assert_called_once_with(1, {"customer": "new@example.com"})

    def test_update_ticket_with_time_unit(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket method with time_unit for time accounting."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {"id": 1, "title": "Test", "state": "open"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.update_ticket(1, title="Test", time_unit=2.5)

        assert result["id"] == 1
        mock_instance.ticket.update.assert_called_once_with(1, {"title": "Test", "time_unit": 2.5})

    def test_update_ticket_without_time_unit_excludes_field(self, mock_zammad_api: Mock) -> None:
        """Test that time_unit is not included in payload when None."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {"id": 1, "title": "Test"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        client.update_ticket(1, title="Test")

        call_args = mock_instance.ticket.update.call_args[0][1]
        assert "time_unit" not in call_args

    def test_update_ticket_serializes_pending_time(self, mock_zammad_api: Mock) -> None:
        """Test that a datetime pending_time is serialized to an ISO 8601 string."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {"id": 1}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        client.update_ticket(1, state="pending reminder", pending_time=datetime(2026, 7, 1, 8, 0, tzinfo=timezone.utc))

        call_args = mock_instance.ticket.update.call_args[0][1]
        assert call_args["pending_time"] == "2026-07-01T08:00:00+00:00"
        assert call_args["state"] == "pending reminder"

    def test_update_ticket_passes_pending_time_string_through(self, mock_zammad_api: Mock) -> None:
        """Test that a string pending_time is forwarded unchanged."""
        mock_instance = Mock()
        mock_instance.ticket.update.return_value = {"id": 1}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        client.update_ticket(1, state="pending reminder", pending_time="2026-07-01T08:00:00Z")

        call_args = mock_instance.ticket.update.call_args[0][1]
        assert call_args["pending_time"] == "2026-07-01T08:00:00Z"

    @pytest.mark.parametrize("time_unit", [0, -5])
    def test_update_ticket_rejects_invalid_time_unit(self, mock_zammad_api: Mock, time_unit: float) -> None:
        """Test update_ticket rejects non-positive time_unit values before API calls."""
        mock_instance = Mock()
        mock_zammad_api.return_value = mock_instance
        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        with pytest.raises(ValueError, match="time_unit must be greater than 0"):
            client.update_ticket(1, time_unit=time_unit)

        mock_instance.ticket.update.assert_not_called()

    def test_get_groups(self, mock_zammad_api: Mock) -> None:
        """Test get_groups method."""
        mock_instance = Mock()
        mock_instance.group.all.return_value = [{"id": 1, "name": "Users"}, {"id": 2, "name": "Support"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_groups()

        assert len(result) == 2
        assert result[0]["name"] == "Users"
        mock_instance.group.all.assert_called_once()

    def test_get_ticket_states(self, mock_zammad_api: Mock) -> None:
        """Test get_ticket_states method."""
        mock_instance = Mock()
        mock_instance.ticket_state.all.return_value = [{"id": 1, "name": "new"}, {"id": 2, "name": "open"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_ticket_states()

        assert len(result) == 2
        assert result[0]["name"] == "new"
        mock_instance.ticket_state.all.assert_called_once()

    def test_get_ticket_priorities(self, mock_zammad_api: Mock) -> None:
        """Test get_ticket_priorities method."""
        mock_instance = Mock()
        mock_instance.ticket_priority.all.return_value = [{"id": 1, "name": "1 low"}, {"id": 2, "name": "2 normal"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_ticket_priorities()

        assert len(result) == 2
        assert result[0]["name"] == "1 low"
        mock_instance.ticket_priority.all.assert_called_once()

    def test_search_users(self, mock_zammad_api: Mock) -> None:
        """Test search_users method."""
        mock_instance = Mock()
        mock_instance.user.search.return_value = [
            {"id": 1, "email": "user1@example.com"},
            {"id": 2, "email": "user2@example.com"},
        ]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.search_users("test", page=1, per_page=10)

        assert len(result) == 2
        assert result[0]["email"] == "user1@example.com"
        mock_instance.user.search.assert_called_once_with("test", filters={"page": 1, "per_page": 10, "expand": "true"})

    def test_get_current_user(self, mock_zammad_api: Mock) -> None:
        """Test get_current_user method."""
        mock_instance = Mock()
        mock_instance.user.me.return_value = {
            "id": 1,
            "email": "current@example.com",
            "firstname": "Current",
            "lastname": "User",
        }
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_current_user()

        assert result["email"] == "current@example.com"
        mock_instance.user.me.assert_called_once()

    def test_add_ticket_tag(self, mock_zammad_api: Mock) -> None:
        """Test add_ticket_tag method."""
        mock_instance = Mock()
        # Zammad API returns a boolean
        mock_instance.ticket_tag.add.return_value = True
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.add_ticket_tag(1, "urgent")

        # Client converts boolean to TagOperationResult format
        assert result["success"] is True
        assert result["message"] is None
        mock_instance.ticket_tag.add.assert_called_once_with(1, "urgent")

    def test_remove_ticket_tag(self, mock_zammad_api: Mock) -> None:
        """Test remove_ticket_tag method."""
        mock_instance = Mock()
        # Zammad API returns a boolean
        mock_instance.ticket_tag.remove.return_value = True
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.remove_ticket_tag(1, "urgent")

        # Client converts boolean to TagOperationResult format
        assert result["success"] is True
        assert result["message"] is None
        mock_instance.ticket_tag.remove.assert_called_once_with(1, "urgent")

    @patch.dict(os.environ, {}, clear=True)
    def test_oauth2_authentication(self, mock_zammad_api: Mock) -> None:
        """Test OAuth2 authentication."""
        mock_zammad_api.return_value = Mock()

        client = ZammadClient(url="https://test.zammad.com/api/v1", oauth2_token="oauth-token")

        assert client.oauth2_token == "oauth-token"
        mock_zammad_api.assert_called_once_with(
            url="https://test.zammad.com/api/v1",
            username=None,
            password=None,
            http_token=None,
            oauth2_token="oauth-token",
        )

    @patch.dict(os.environ, {}, clear=True)
    def test_username_password_authentication(self, mock_zammad_api: Mock) -> None:
        """Test username/password authentication."""
        mock_zammad_api.return_value = Mock()

        client = ZammadClient(url="https://test.zammad.com/api/v1", username="testuser", password="testpass")

        assert client.username == "testuser"
        assert client.password == "testpass"
        mock_zammad_api.assert_called_once_with(
            url="https://test.zammad.com/api/v1",
            username="testuser",
            password="testpass",
            http_token=None,
            oauth2_token=None,
        )

    def test_read_secret_file(self, mock_zammad_api: Mock, tmp_path: pathlib.Path) -> None:
        """Test reading secrets from files."""
        # Create a temporary secret file
        secret_file = tmp_path / "secret.txt"
        secret_file.write_text("my-secret-token\n")

        with patch.dict(os.environ, {"ZAMMAD_HTTP_TOKEN_FILE": str(secret_file)}):
            mock_zammad_api.return_value = Mock()

            client = ZammadClient(url="https://test.zammad.com/api/v1")

            assert client.http_token == "my-secret-token"

    def test_read_secret_file_not_found(self, mock_zammad_api: Mock) -> None:
        """Test handling of missing secret file."""
        with patch.dict(
            os.environ,
            {
                "ZAMMAD_URL": "https://test.zammad.com/api/v1",
                "ZAMMAD_HTTP_TOKEN_FILE": "/nonexistent/file.txt",
                "ZAMMAD_HTTP_TOKEN": "fallback-token",
            },
        ):
            mock_zammad_api.return_value = Mock()

            # Should fall back to direct env var
            client = ZammadClient(url="https://test.zammad.com/api/v1")

            assert client.http_token == "fallback-token"

    def test_search_tickets_with_all_filters(self, mock_zammad_api: Mock) -> None:
        """Test search_tickets with all filter parameters."""
        mock_instance = Mock()
        mock_instance.ticket.search.return_value = [{"id": 1, "title": "Test Ticket"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.search_tickets(
            query="test",
            state="open",
            priority="high",
            group="Support",
            owner="agent1",
            customer="customer@example.com",
            page=2,
            per_page=50,
        )

        assert len(result) == 1
        expected_query = "test AND state.name:open AND priority.name:high AND group.name:Support AND owner.login:agent1 AND customer.email:customer@example.com"
        mock_instance.ticket.search.assert_called_once_with(
            expected_query, filters={"page": 2, "per_page": 50, "expand": "true"}
        )

    def test_search_tickets_no_query(self, mock_zammad_api: Mock) -> None:
        """Test search_tickets with no query uses ticket.all()."""
        mock_instance = Mock()
        mock_instance.ticket.all.return_value = [{"id": 1, "title": "Test Ticket"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.search_tickets()

        assert len(result) == 1
        mock_instance.ticket.all.assert_called_once_with(filters={"page": 1, "per_page": 25, "expand": "true"})

    @staticmethod
    def _mock_ticket_response(mock_instance: Mock, payload: dict, *, ok: bool = True, text: str = "") -> Mock:
        """Point the client's session at a canned GET /tickets/{id} response."""
        # zammad_py normalises its base url to always end with "/".
        mock_instance.url = "https://test.zammad.com/api/v1/"
        response = Mock()
        response.ok = ok
        response.text = text
        response.json.return_value = payload
        response.status_code = 200 if ok else 404
        # The client wraps this session in ResilientSession, so every verb arrives as request(METHOD, url).
        mock_instance.session.request.return_value = response
        return response

    def test_get_ticket_with_articles(self, mock_zammad_api: Mock) -> None:
        """Test get_ticket with article pagination."""
        mock_instance = Mock()
        self._mock_ticket_response(mock_instance, {"id": 1, "title": "Test Ticket"})
        mock_instance.ticket.articles.return_value = [
            {"id": 1, "body": "Article 1"},
            {"id": 2, "body": "Article 2"},
            {"id": 3, "body": "Article 3"},
            {"id": 4, "body": "Article 4"},
            {"id": 5, "body": "Article 5"},
        ]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        # Test with limit
        result = client.get_ticket(1, include_articles=True, article_limit=2, article_offset=1)

        assert result["id"] == 1
        assert len(result["articles"]) == 2
        assert result["articles"][0]["body"] == "Article 2"
        assert result["articles"][1]["body"] == "Article 3"

    def test_get_ticket_all_articles(self, mock_zammad_api: Mock) -> None:
        """Test get_ticket with all articles."""
        mock_instance = Mock()
        self._mock_ticket_response(mock_instance, {"id": 1, "title": "Test Ticket"})
        mock_instance.ticket.articles.return_value = [{"id": 1, "body": "Article 1"}, {"id": 2, "body": "Article 2"}]
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        # Test with -1 (all articles)
        result = client.get_ticket(1, include_articles=True, article_limit=-1)

        assert len(result["articles"]) == 2

    def test_get_ticket_requests_expanded_fields(self, mock_zammad_api: Mock) -> None:
        """get_ticket must ask for expand=true, otherwise names come back as None.

        Regression test: without the flag Zammad only returns ``*_id`` fields and
        the server renders State/Priority/Group/Owner/Customer as "Unknown".
        """
        mock_instance = Mock()
        self._mock_ticket_response(
            mock_instance,
            {
                "id": 1,
                "title": "Test Ticket",
                "state_id": 2,
                "state": "open",
                "priority_id": 3,
                "priority": "3 high",
                "group": "Support",
            },
        )
        transport = mock_instance.session  # captured before the client wraps it in ResilientSession
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_ticket(1, include_articles=False)

        transport.request.assert_called_once_with(
            "GET",
            "https://test.zammad.com/api/v1/tickets/1",
            params={"expand": "true"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        # The literal string "true" matters: requests serializes bool True as
        # "True", which Zammad ignores because the parameter is case-sensitive.
        _, kwargs = transport.request.call_args
        assert kwargs["params"]["expand"] == "true"
        assert result["state"] == "open"
        assert result["priority"] == "3 high"
        assert result["group"] == "Support"

    def test_get_ticket_not_found_raises_with_zammad_message(self, mock_zammad_api: Mock) -> None:
        """A failed lookup must surface Zammad's body so the server can map it.

        The server turns "Couldn't find Ticket ..." into TicketIdGuidanceError,
        so the response text has to survive.
        """
        mock_instance = Mock()
        self._mock_ticket_response(
            mock_instance,
            {},
            ok=False,
            text='{"error":"Couldn\'t find Ticket with \'id\'=999"}',
        )
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        with pytest.raises(requests.HTTPError, match="Couldn't find Ticket"):
            client.get_ticket(999)

    @pytest.mark.parametrize("base_url", ["https://test.zammad.com/api/v1", "https://test.zammad.com/api/v1/"])
    def test_get_ticket_url_tolerates_trailing_slash(self, base_url: str) -> None:
        """A trailing slash on ZAMMAD_URL must not produce ``/api/v1//tickets/1``.

        Uses the real ZammadAPI (which normalises its base url) and only stubs
        the session, so the URL join is exercised for real.
        """
        client = ZammadClient(url=base_url, http_token="test-token")
        session = Mock()
        session.get.return_value = Mock(ok=True, json=Mock(return_value={"id": 1}))
        client.api.session = session

        client.get_ticket(1, include_articles=False)

        session.get.assert_called_once_with(
            "https://test.zammad.com/api/v1/tickets/1", params={"expand": "true"}, timeout=REQUEST_TIMEOUT_SECONDS
        )

    def test_create_ticket(self, mock_zammad_api: Mock) -> None:
        """Test create_ticket method."""
        mock_instance = Mock()
        mock_instance.ticket.create.return_value = {"id": 1, "title": "New Ticket", "state": "new"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.create_ticket(
            title="New Ticket",
            group="Support",
            customer="customer@example.com",
            article_body="Please help!",
            state="open",
            priority="3 high",
            article_type="email",
            article_internal=True,
        )

        assert result["id"] == 1
        mock_instance.ticket.create.assert_called_once_with(
            {
                "title": "New Ticket",
                "group": "Support",
                "customer": "customer@example.com",
                "state": "open",
                "priority": "3 high",
                "article": {"body": "Please help!", "type": "email", "internal": True},
            }
        )

    def test_add_article(self, mock_zammad_api: Mock) -> None:
        """Test add_article method."""
        mock_instance = Mock()
        mock_instance.ticket_article.create.return_value = {"id": 1, "body": "Response", "type": "email"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.add_article(
            ticket_id=1, body="Response", article_type="email", internal=True, sender="Customer"
        )

        assert result["id"] == 1
        mock_instance.ticket_article.create.assert_called_once_with(
            {"ticket_id": 1, "body": "Response", "type": "email", "internal": True, "sender": "Customer"}
        )

    def test_add_article_with_time_unit(self, mock_zammad_api: Mock) -> None:
        """Test add_article method with time_unit."""
        mock_instance = Mock()
        mock_instance.ticket_article.create.return_value = {"id": 2, "body": "Worked on it", "type": "note"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.add_article(ticket_id=1, body="Worked on it", time_unit=15.0)

        assert result["id"] == 2
        mock_instance.ticket_article.create.assert_called_once_with(
            {
                "ticket_id": 1,
                "body": "Worked on it",
                "type": "note",
                "internal": False,
                "sender": "Agent",
                "time_unit": 15.0,
            }
        )

    def test_add_article_with_email_fields(self, mock_zammad_api: Mock) -> None:
        """Test add_article method includes optional email fields."""
        mock_instance = Mock()
        mock_instance.ticket_article.create.return_value = {"id": 4, "body": "Email body", "type": "email"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.add_article(
            ticket_id=1,
            body="Email body",
            article_type="email",
            subject="Follow up",
            to="customer@example.com",
            cc="manager@example.com",
            content_type="text/html",
        )

        assert result["id"] == 4
        mock_instance.ticket_article.create.assert_called_once_with(
            {
                "ticket_id": 1,
                "body": "Email body",
                "type": "email",
                "internal": False,
                "sender": "Agent",
                "subject": "Follow up",
                "to": "customer@example.com",
                "cc": "manager@example.com",
                "content_type": "text/html",
            }
        )

    def test_add_article_without_time_unit(self, mock_zammad_api: Mock) -> None:
        """Test add_article method without time_unit excludes it from payload."""
        mock_instance = Mock()
        mock_instance.ticket_article.create.return_value = {"id": 3, "body": "Simple note", "type": "note"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.add_article(ticket_id=1, body="Simple note")

        assert result["id"] == 3
        call_args = mock_instance.ticket_article.create.call_args[0][0]
        assert "time_unit" not in call_args

    @pytest.mark.parametrize("time_unit", [0, -5])
    def test_add_article_rejects_invalid_time_unit(self, mock_zammad_api: Mock, time_unit: float) -> None:
        """Test add_article rejects non-positive time_unit values before API calls."""
        mock_instance = Mock()
        mock_zammad_api.return_value = mock_instance
        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        with pytest.raises(ValueError, match="time_unit must be greater than 0"):
            client.add_article(ticket_id=1, body="Invalid time", time_unit=time_unit)

        mock_instance.ticket_article.create.assert_not_called()

    def test_get_user(self, mock_zammad_api: Mock) -> None:
        """Test get_user method."""
        mock_instance = Mock()
        mock_instance.user.find.return_value = {
            "id": 1,
            "email": "user@example.com",
            "firstname": "Test",
            "lastname": "User",
        }
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_user(1)

        assert result["email"] == "user@example.com"
        mock_instance.user.find.assert_called_once_with(1)

    def test_create_user(self, mock_zammad_api: Mock) -> None:
        """Test create_user method."""
        mock_instance = Mock()
        mock_instance.user.create.return_value = {
            "id": 42,
            "email": "newuser@example.com",
            "firstname": "New",
            "lastname": "User",
        }
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.create_user(email="newuser@example.com", firstname="New", lastname="User")

        assert result["id"] == 42
        mock_instance.user.create.assert_called_once()

    def test_create_user_with_optional_fields(self, mock_zammad_api: Mock) -> None:
        """Test create_user passes optional fields to API."""
        mock_instance = Mock()
        mock_instance.user.create.return_value = {"id": 42, "email": "test@example.com"}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")
        client.create_user(
            email="test@example.com",
            firstname="Test",
            lastname="User",
            login="testlogin",
            phone="+1234567890",
            organization="ACME Corp",
        )

        call_args = mock_instance.user.create.call_args[0][0]
        assert call_args["login"] == "testlogin"
        assert call_args["phone"] == "+1234567890"
        assert call_args["organization"] == "ACME Corp"

    def test_get_ticket_tags(self, mock_zammad_api: Mock) -> None:
        """Test get_ticket_tags method."""
        mock_instance = Mock()
        mock_instance.ticket.tags.return_value = {"tags": ["urgent", "customer-issue", "bug"]}
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.get_ticket_tags(1)

        assert len(result) == 3
        assert "urgent" in result
        mock_instance.ticket.tags.assert_called_once_with(1)

    def test_update_ticket_state_error_handling(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket with special state handling."""
        mock_instance = Mock()

        # Test with string state (error path)
        mock_instance.ticket.update.side_effect = Exception("State error")
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        # This should handle the exception internally and retry
        with pytest.raises(Exception, match="State error"):
            client.update_ticket(1, state="closed")

    def test_update_ticket_priority_error_handling(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket with special priority handling."""
        mock_instance = Mock()

        # Test with string priority (error path)
        mock_instance.ticket.update.side_effect = Exception("Priority error")
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        # This should handle the exception internally and retry
        with pytest.raises(Exception, match="Priority error"):
            client.update_ticket(1, priority="1 low")

    def test_update_ticket_group_error_handling(self, mock_zammad_api: Mock) -> None:
        """Test update_ticket with special group handling."""
        mock_instance = Mock()

        # Test with string group (error path)
        mock_instance.ticket.update.side_effect = Exception("Group error")
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        # This should handle the exception internally and retry
        with pytest.raises(Exception, match="Group error"):
            client.update_ticket(1, group="Support")

    def test_list_tags(self, mock_zammad_api: Mock) -> None:
        """Test list_tags method returns all system tags."""
        mock_instance = Mock()
        # Mock the session.get for direct HTTP call
        mock_response = Mock()
        mock_response.json.return_value = [
            {"id": 1, "name": "urgent", "count": 15},
            {"id": 2, "name": "billing", "count": 8},
            {"id": 3, "name": "feature-request", "count": 23},
        ]
        mock_response.raise_for_status = Mock()
        mock_response.status_code = 200
        transport = mock_instance.session
        transport.request.return_value = mock_response
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.list_tags()

        assert len(result) == 3
        assert result[0]["name"] == "urgent"
        assert result[0]["count"] == 15
        assert result[1]["name"] == "billing"
        assert result[2]["name"] == "feature-request"
        transport.request.assert_called_once_with(
            "GET", "https://test.zammad.com/api/v1/tag_list", timeout=REQUEST_TIMEOUT_SECONDS
        )

    def test_list_tags_empty(self, mock_zammad_api: Mock) -> None:
        """Test list_tags returns empty list when no tags defined."""
        mock_instance = Mock()
        mock_response = Mock()
        mock_response.json.return_value = []
        mock_response.raise_for_status = Mock()
        mock_response.status_code = 200
        transport = mock_instance.session
        transport.request.return_value = mock_response
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        result = client.list_tags()

        assert result == []
        transport.request.assert_called_once()

    def test_list_tags_permission_denied(self, mock_zammad_api: Mock) -> None:
        """Test list_tags raises error when lacking admin.tag permission."""
        mock_instance = Mock()
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.HTTPError("403 Forbidden")
        mock_response.status_code = 403
        mock_instance.session.request.return_value = mock_response
        mock_zammad_api.return_value = mock_instance

        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")

        with pytest.raises(requests.HTTPError, match="403"):
            client.list_tags()


class TestSearchTicketsDateFilters:
    """Creation-date bounds must reach the Zammad search query."""

    @pytest.fixture
    def mock_zammad_api(self) -> Generator[Mock, None, None]:
        """Mock the underlying zammad_py.ZammadAPI."""
        with patch("mcp_zammad.client.ZammadAPI") as mock_api:
            yield mock_api

    def _client(self, mock_zammad_api: Mock) -> tuple[ZammadClient, Mock]:
        mock_instance = Mock()
        mock_instance.ticket.search.return_value = []
        mock_instance.ticket.all.return_value = []
        mock_zammad_api.return_value = mock_instance
        client = ZammadClient(url="https://test.zammad.com/api/v1", http_token="test-token")
        return client, mock_instance

    def test_created_after_in_query(self, mock_zammad_api: Mock) -> None:
        """created_after becomes a >= bound."""
        client, mock_instance = self._client(mock_zammad_api)
        client.search_tickets(created_after=date(2024, 1, 1))
        assert mock_instance.ticket.search.call_args[0][0] == "created_at:>=2024-01-01"

    def test_created_before_in_query(self, mock_zammad_api: Mock) -> None:
        """created_before becomes a <= bound."""
        client, mock_instance = self._client(mock_zammad_api)
        client.search_tickets(created_before=date(2024, 12, 31))
        assert mock_instance.ticket.search.call_args[0][0] == "created_at:<=2024-12-31"

    def test_both_bounds_combine(self, mock_zammad_api: Mock) -> None:
        """Both bounds AND together."""
        client, mock_instance = self._client(mock_zammad_api)
        client.search_tickets(created_after=date(2024, 1, 1), created_before=date(2024, 12, 31))
        assert mock_instance.ticket.search.call_args[0][0] == "created_at:>=2024-01-01 AND created_at:<=2024-12-31"

    def test_combines_with_other_filters(self, mock_zammad_api: Mock) -> None:
        """Date bounds compose with existing filters."""
        client, mock_instance = self._client(mock_zammad_api)
        client.search_tickets(group="Support", created_after=date(2024, 1, 1))
        assert mock_instance.ticket.search.call_args[0][0] == "group.name:Support AND created_at:>=2024-01-01"

    def test_no_dates_leaves_query_untouched(self, mock_zammad_api: Mock) -> None:
        """Without dates the unfiltered path still uses the list endpoint."""
        client, mock_instance = self._client(mock_zammad_api)
        client.search_tickets()
        mock_instance.ticket.search.assert_not_called()
        mock_instance.ticket.all.assert_called_once()


class TestTicketSearchParamsDateValidation:
    """The search params model validates the date range."""

    def test_inverted_range_rejected(self) -> None:
        """created_after later than created_before is a validation error."""
        with pytest.raises(ValidationError, match="created_after must not be later"):
            TicketSearchParams(created_after=date(2024, 12, 31), created_before=date(2024, 1, 1))

    def test_equal_dates_allowed(self) -> None:
        """A single-day window is valid."""
        params = TicketSearchParams(created_after=date(2024, 6, 1), created_before=date(2024, 6, 1))
        assert params.created_after == params.created_before

    def test_string_dates_parsed(self) -> None:
        """ISO strings coerce to dates."""
        params = TicketSearchParams(created_after="2024-01-01")
        assert params.created_after == date(2024, 1, 1)
