"""The Jinja environment used to parse and render templated values.

A dedicated :class:`Environment` subclasses Jinja's
:class:`~jinja2.nativetypes.NativeEnvironment`, which returns native Python
types rather than only text. Literal-looking rendered strings can also become
Python values, so a referenced string's type is not always preserved. It defaults to
:class:`~jinja2.StrictUndefined` so that references to unknown keys fail loudly.

The environment is the extension point of the library: custom filters, tests,
globals and functions can be injected without touching the resolver.
"""

from __future__ import annotations

import re

from collections.abc import Mapping
from typing import Any

from jinja2 import StrictUndefined, Undefined
from jinja2.nativetypes import NativeEnvironment

from ._analysis import TemplateAnalysis
from .types import KeyPath

__all__ = ["Environment"]


def _configure_environment(
    environment: Environment | None = None,
    *,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
) -> Environment:
    """Return the environment used for one loading operation.

    Without ``environment``, a default :class:`Environment` is created. With
    one, an isolated overlay is returned: it keeps the class and the
    configuration of the caller's environment, but owns its filters, tests and
    globals, so the caller's environment is never mutated. Supplied entries take
    precedence over same-named entries of the base environment.
    """
    if environment is None:
        return Environment(filters=filters, tests=tests, globals=globals)
    configured = environment.overlay()
    # ``overlay()`` shares these dictionaries with the original environment.
    configured.filters = {**environment.filters, **(filters or {})}
    configured.tests = {**environment.tests, **(tests or {})}
    configured.globals = {**environment.globals, **(globals or {})}
    return configured


class Environment(NativeEnvironment):
    """The configurable Jinja environment used by the resolver.

    Parameters mirror the common extension points. Anything else supported by
    :class:`jinja2.Environment` can be passed through ``**options``.
    """

    def __init__(
        self,
        *,
        filters: Mapping[str, Any] | None = None,
        tests: Mapping[str, Any] | None = None,
        globals: Mapping[str, Any] | None = None,
        undefined: type[Undefined] = StrictUndefined,
        **options: Any,
    ) -> None:
        super().__init__(undefined=undefined, **options)
        if filters:
            self.filters.update(filters)
        if tests:
            self.tests.update(tests)
        if globals:
            self.globals.update(globals)

    def is_template(self, value: str) -> bool:
        """Return whether ``value`` contains any Jinja construct."""
        markers = (
            self.variable_start_string,
            self.block_start_string,
            self.comment_start_string,
            self.line_comment_prefix,
        )
        if any(marker is not None and marker in value for marker in markers):
            return True
        prefix = self.line_statement_prefix
        return (
            prefix is not None
            and re.search(rf"(?:^|[\r\n])[ \t\v]*{re.escape(prefix)}", value) is not None
        )

    def referenced_variables(self, source: str) -> set[str]:
        """Return the set of undeclared (root) variables referenced by ``source``.

        This is a *static* analysis performed on the parsed AST; the template is
        not rendered. Dotted access such as ``data.domain`` surfaces its root
        (``data``). Static loader references are followed with Jinja's context
        rules; dynamic targets cannot contribute additional dependencies.
        """
        return TemplateAnalysis(self).variables(source)

    def referenced_paths(self, source: str) -> set[KeyPath]:
        """Return the key paths of the undeclared variables read by ``source``.

        Like :meth:`referenced_variables`, but each root is narrowed to the
        constant accesses applied to it: ``data.domain`` yields
        ``("data", "domain")`` and ``hosts[0].name`` yields
        ``("hosts", 0, "name")``. A root that is used whole, or with a computed
        key, yields the bare path ``("data",)``, which stands for everything
        under it. The resolver uses these paths to build its dependency graph.
        """
        return TemplateAnalysis(self).paths(source)
