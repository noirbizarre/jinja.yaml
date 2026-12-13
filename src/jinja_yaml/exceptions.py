"""Exception hierarchy for :mod:`jinja_yaml`.

Library-defined domain errors derive from :class:`JinjaYamlError`, so consumers
can catch that family with a single ``except`` clause while still discriminating
between individual failure modes. Invalid arguments can raise built-in errors;
for example, an unknown merge strategy raises :class:`ValueError`.

All messages are descriptive and actionable, and — where relevant — expose the
offending key path so users can locate the problem in their documents.
"""

from __future__ import annotations

from dataclasses import dataclass

from .types import KeyPath, format_key_path


class JinjaYamlError(Exception):
    """Base class for library-defined loading, merging and resolution errors."""


class LoadError(JinjaYamlError):
    """Raised when a source cannot be loaded into a document tree."""


class MergeError(JinjaYamlError):
    """Base class for errors occurring while merging documents."""


class DuplicateKeyError(LoadError, MergeError):
    """Raised for repeated YAML keys or conflicting merged values.

    This covers both duplicate keys *within* a single YAML document and
    conflicting leaf values discovered while *merging* several documents.
    Within a YAML mapping, even identical repeated values are rejected.
    ``existing_locations`` and ``incoming_locations`` contain the contributing
    definitions' coordinates when available.
    """

    def __init__(self, path: KeyPath, message: str | None = None) -> None:
        self.path = path
        self.existing_locations: tuple[SourceLocation, ...] = ()
        self.incoming_locations: tuple[SourceLocation, ...] = ()
        location = format_key_path(path)
        super().__init__(message or f"Duplicate key: {location!r} is defined more than once")


class NamespaceCollisionError(JinjaYamlError):
    """Raised when a top-level document key shadows an injected namespace."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(
            f"Namespace collision: {name!r} is a reserved injected namespace "
            f"and cannot be used as a top-level document key"
        )


@dataclass(frozen=True)
class SourceLocation:
    """Optional source metadata, with one-based line and column numbers.

    Coordinates refer to ``source`` when named, otherwise to the value's
    template text. Configuration origins use YAML value-node coordinates;
    template syntax locations remain relative to the template's own text.
    """

    source: str | None = None
    line: int | None = None
    column: int | None = None


class ResolutionError(JinjaYamlError):
    """Resolution failure with structured context for caller-owned formatting.

    ``key_path`` identifies the failing node; ``dependency_chain`` records the
    active resolution path when available. ``location`` can carry source
    metadata without requiring callers to parse the human-readable message.
    ``source_locations`` retains all configuration origins separately from any
    template-relative syntax coordinates in ``location``.
    """

    def __init__(
        self,
        message: str,
        *,
        key_path: KeyPath | None = None,
        dependency_chain: tuple[KeyPath, ...] = (),
        location: SourceLocation | None = None,
    ) -> None:
        self.key_path = key_path
        self.dependency_chain = dependency_chain
        self.location = location
        self.source_locations: tuple[SourceLocation, ...] = ()
        super().__init__(message)


class MissingReferenceError(ResolutionError):
    """An undefined document key, namespace, attribute or item.

    ``reference`` is the missing root name when statically known. For runtime
    lookups it is ``None``; the original Jinja error describes the lookup.
    """

    def __init__(
        self,
        path: KeyPath,
        reference: str | None = None,
        *,
        message: str | None = None,
        dependency_chain: tuple[KeyPath, ...] = (),
        location: SourceLocation | None = None,
    ) -> None:
        self.path = path
        self.reference = reference
        detail = message or f"reference to undefined key or namespace {reference!r}"
        super().__init__(
            f"Missing reference at {format_key_path(path)!r}: {detail}",
            key_path=path,
            dependency_chain=dependency_chain,
            location=location,
        )


class InvalidTemplateError(ResolutionError):
    """Raised when a template cannot be parsed or rendered.

    Wraps the underlying Jinja error and annotates it with the key path of the
    offending node.
    """

    def __init__(
        self,
        path: KeyPath,
        message: str,
        *,
        dependency_chain: tuple[KeyPath, ...] = (),
        location: SourceLocation | None = None,
    ) -> None:
        self.path = path
        super().__init__(
            f"Invalid template at {format_key_path(path)!r}: {message}",
            key_path=path,
            dependency_chain=dependency_chain,
            location=location,
        )


class TemplateEvaluationError(InvalidTemplateError):
    """A template failed during evaluation, including custom filter failures."""


class TypeConversionError(ResolutionError):
    """A converter failed on the resolved value at ``path``.

    ``target`` is the converter's name, such as the target class. ``selector`` is
    the JSONPath expression that matched the value, or ``None`` for an exact key
    path. The original exception is available as ``__cause__``.
    """

    def __init__(
        self,
        path: KeyPath,
        target: str,
        message: str,
        *,
        dependency_chain: tuple[KeyPath, ...] = (),
        selector: str | None = None,
    ) -> None:
        self.path = path
        self.target = target
        self.selector = selector
        matched = f" (matched by selector {selector!r})" if selector is not None else ""
        super().__init__(
            f"Failed to convert value at {format_key_path(path)!r}{matched} to {target}: {message}",
            key_path=path,
            dependency_chain=dependency_chain,
        )


class CircularReferenceError(ResolutionError):
    """Raised when keys reference each other in a cycle.

    The :attr:`cycle` attribute exposes the ordered, closed cycle of key paths, and
    the string representation renders it as ``a -> b -> c -> a``.
    """

    def __init__(self, cycle: list[KeyPath], *, location: SourceLocation | None = None) -> None:
        self.cycle = cycle
        rendered = " -> ".join(format_key_path(node) for node in cycle)
        super().__init__(
            f"Circular reference detected: {rendered}",
            key_path=cycle[0] if cycle else None,
            dependency_chain=tuple(cycle),
            location=location,
        )
