"""Fake zammad_py group resource that serves its groups in pages."""

from typing import Any


class PagedGroupResource:
    """Fake of the zammad_py group resource that serves its groups one page at a time.

    Every page number that the client requests is recorded in ``pages``.
    """

    def __init__(self, groups: list[dict[str, Any]]) -> None:
        """Keep the groups to serve.

        Args:
            groups: Every group the fake holds, in server order.
        """
        self.groups = groups
        self.pages: list[int] = []

    def all(self, page: int = 1, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Return one page of groups and record the page number.

        Args:
            page: Page number, used when filters has no "page" key.
            filters: Query filters; "page" and "per_page" are read from it.

        Returns:
            The groups of the requested page; an empty list past the last page.
        """
        options = filters or {}
        page = options.get("page", page)
        per_page = options.get("per_page", 10)
        self.pages.append(page)
        return self.groups[(page - 1) * per_page : page * per_page]
