"""Optional JSONPath support for type conversion selectors.

``python-jsonpath`` is imported lazily, so that the base installation works
without it. It is only required when a selector string is used.
"""

from __future__ import annotations

from .types import Document, KeyPath

__all__ = ["expand_selector"]

_INSTALL_HINT = (
    "JSONPath type conversion selectors require the optional 'python-jsonpath' "
    'dependency. Install it with: pip install "jinja-yaml[jsonpath]"'
)


def expand_selector(document: Document, selector: str) -> list[KeyPath]:
    """Return the key paths of every document node matched by ``selector``.

    The expression is compiled once. A selector that matches nothing returns an
    empty list. Raises :class:`ImportError` when ``python-jsonpath`` is not
    installed and :class:`ValueError` when the expression is invalid.
    """
    try:
        import jsonpath
    except ImportError as error:
        raise ImportError(_INSTALL_HINT) from error

    if not selector.startswith("$"):
        raise ValueError(
            f"Invalid type conversion selector {selector!r}: a JSONPath expression "
            "must start with '$'"
        )
    try:
        compiled = jsonpath.compile(selector)
        return [tuple(match.parts) for match in compiled.finditer(document)]
    except jsonpath.JSONPathError as error:
        raise ValueError(f"Invalid type conversion selector {selector!r}: {error}") from error
