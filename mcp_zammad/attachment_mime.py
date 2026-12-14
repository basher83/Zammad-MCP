"""Preserve valid MIME metadata and recognize common binary signatures."""

import re
from typing import Any

_MAGIC_TYPES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"PK\x03\x04", "application/zip"),
    (b"PK\x05\x06", "application/zip"),
)


_TCHAR = r"[!#$%&'*+.^_`|~0-9A-Za-z-]+"
_MEDIA_TYPE = re.compile(rf"{_TCHAR}/{_TCHAR}")
_QUOTED_VALUE = r'"(?:[\t\x20-\x21\x23-\x5b\x5d-\x7e]|\\[\t\x20-\x7e])*"'
# RFC 9110 permits space/tab around delimiters and empty parameter segments.
_PARAMETER = re.compile(rf"[ \t]*;[ \t]*(?:({_TCHAR})=({_TCHAR}|{_QUOTED_VALUE}))?")
_QUOTED_PAIR = re.compile(r"\\(.)")


def _mime_key(value: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    """Validate MIME syntax and normalize only for semantic comparison.

    Args:
        value: Original declared MIME type.

    Returns:
        Case-insensitive type and sorted parameters with decoded values.

    Raises:
        ValueError: If the syntax is invalid or a parameter name is repeated.
    """
    value = value.rstrip(" \t")
    media_type = _MEDIA_TYPE.match(value)
    if media_type is None:
        raise ValueError("Invalid attachment MIME metadata")
    parameters: dict[str, str] = {}
    position = media_type.end()
    while position < len(value):
        match = _PARAMETER.match(value, position)
        if match is None:
            raise ValueError("Invalid attachment MIME metadata")
        position = match.end()
        name, parameter = match.groups()
        if name is None:
            continue
        name = name.lower()
        if name in parameters:
            raise ValueError("Invalid attachment MIME metadata")
        if parameter.startswith('"'):
            parameter = _QUOTED_PAIR.sub(r"\1", parameter[1:-1])
        parameters[name] = parameter.lower() if name == "charset" else parameter
    return media_type[0].lower(), tuple(sorted(parameters.items()))


def _declared_types(item: dict[str, Any]) -> list[str]:
    """Collect declared MIME strings in precedence order.

    Args:
        item: Attachment metadata.

    Returns:
        Nonempty declarations from known fields.

    Raises:
        ValueError: If the metadata does not supply text declarations.
    """
    preferences = item.get("preferences")
    if preferences is not None and not isinstance(preferences, dict):
        raise ValueError("Invalid attachment MIME metadata")
    candidates = [item.get(key) for key in ("content_type", "mime-type", "mime_type")]
    candidates.extend((preferences or {}).get(key) for key in ("Mime-Type", "Content-Type"))
    supplied: list[str] = []
    for value in candidates:
        if value is None or value == "":
            continue
        if isinstance(value, str):
            supplied.append(value)
            continue
        raise ValueError("Invalid attachment MIME metadata")
    return supplied


def metadata_mime(item: dict[str, Any]) -> str | None:
    """Read an unambiguous MIME type without changing its spelling.

    Args:
        item: Attachment metadata.

    Returns:
        The supplied MIME type, or None when absent.

    Raises:
        ValueError: If MIME metadata is malformed or conflicting.
    """
    supplied = _declared_types(item)
    if len({_mime_key(value) for value in supplied}) > 1:
        raise ValueError("Conflicting attachment MIME metadata")
    return supplied[0] if supplied else None


def sniff_mime(content: bytes) -> str:
    """Recognize common file signatures without relying on the filename.

    Args:
        content: Downloaded attachment bytes.

    Returns:
        A recognized MIME type, or application/octet-stream.
    """
    return next((mime for signature, mime in _MAGIC_TYPES if content.startswith(signature)), "application/octet-stream")
