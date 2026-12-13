"""The public API of :mod:`jinja_yaml`.

These functions compose loading, merging and resolution, returning a fully
resolved plain :class:`dict` by default. ``mapping_cls`` customizes structural
document mappings; mappings produced by templates retain their native types.

``filters``, ``tests`` and ``globals`` are added to the base ``environment``
(the default one when omitted) and replace same-named entries. The caller's
environment is not mutated; each call configures one isolated copy.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, MutableMapping
from pathlib import Path
from typing import Any, cast, overload

from . import loader
from .environment import Environment
from .merger import _merge, _validate_merge_strategy
from .resolver import _resolve
from .types import MappingClass, MergeStrategy, Namespaces, ResolvedDocument, TypeConverters

__all__ = ["load", "load_dict", "load_file", "load_files"]


@overload
def load_file(
    path: str | Path,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
) -> dict[str, Any]: ...


@overload
def load_file[M: MutableMapping[str, Any]](
    path: str | Path,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: type[M],
) -> M: ...


def load_file(
    path: str | Path,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> ResolvedDocument:
    """Load and resolve a single YAML file."""
    document = loader._load_path(path)
    return _resolve(
        document,
        namespaces=namespaces,
        environment=environment,
        filters=filters,
        tests=tests,
        globals=globals,
        types=types,
        mapping_cls=mapping_cls,
    ).data


@overload
def load_files(
    paths: Iterable[str | Path],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
) -> dict[str, Any]: ...


@overload
def load_files[M: MutableMapping[str, Any]](
    paths: Iterable[str | Path],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: type[M],
) -> M: ...


def load_files(
    paths: Iterable[str | Path],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> ResolvedDocument:
    """Load, merge and resolve several YAML files as one logical document.

    ``strict`` rejects conflicting leaves; ``override`` lets later sources win.
    Both recursively merge mappings and treat lists as atomic values.
    Unknown strategies raise :class:`ValueError` before files are read.
    """
    _validate_merge_strategy(merge_strategy)
    documents = loader._load_paths(paths)
    merged = _merge(documents, merge_strategy=merge_strategy)
    return _resolve(
        merged,
        namespaces=namespaces,
        environment=environment,
        filters=filters,
        tests=tests,
        globals=globals,
        types=types,
        mapping_cls=mapping_cls,
    ).data


@overload
def load_dict(
    data: dict[str, Any],
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
) -> dict[str, Any]: ...


@overload
def load_dict[M: MutableMapping[str, Any]](
    data: dict[str, Any],
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: type[M],
) -> M: ...


def load_dict(
    data: dict[str, Any],
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> ResolvedDocument:
    """Resolve an in-memory mapping. The input is never mutated."""
    document = loader._load_mapping(data)
    return _resolve(
        document,
        namespaces=namespaces,
        environment=environment,
        filters=filters,
        tests=tests,
        globals=globals,
        types=types,
        mapping_cls=mapping_cls,
    ).data


@overload
def load(
    source: str | Path | Iterable[str | Path] | dict[str, Any],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
) -> dict[str, Any]: ...


@overload
def load[M: MutableMapping[str, Any]](
    source: str | Path | Iterable[str | Path] | dict[str, Any],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: type[M],
) -> M: ...


def load(
    source: str | Path | Iterable[str | Path] | dict[str, Any],
    *,
    merge_strategy: MergeStrategy = "strict",
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> ResolvedDocument:
    """Load and resolve a source, dispatching on its type.

    ``source`` may be a path (``str`` or :class:`~pathlib.Path`), an iterable of
    paths, or an in-memory :class:`dict`. Other mapping types are not
    recognized and are treated as iterables of paths. ``merge_strategy`` controls cross-source
    conflicts for iterable inputs (see :func:`load_files`). For single-source
    inputs it is validated but has no effect. Unknown strategies raise
    :class:`ValueError`, and a source of any other type raises :class:`TypeError`.
    """
    if not isinstance(source, (dict, str, Path)) and isinstance(source, Iterable):
        # load_files validates the strategy before it consumes any path.
        return load_files(
            source,
            merge_strategy=merge_strategy,
            namespaces=namespaces,
            environment=environment,
            filters=filters,
            tests=tests,
            globals=globals,
            types=types,
            mapping_cls=mapping_cls,
        )
    _validate_merge_strategy(merge_strategy)
    if isinstance(source, dict):
        return load_dict(
            cast("dict[str, Any]", source),
            namespaces=namespaces,
            environment=environment,
            filters=filters,
            tests=tests,
            globals=globals,
            types=types,
            mapping_cls=mapping_cls,
        )
    if isinstance(source, (str, Path)):
        return load_file(
            source,
            namespaces=namespaces,
            environment=environment,
            filters=filters,
            tests=tests,
            globals=globals,
            types=types,
            mapping_cls=mapping_cls,
        )
    raise TypeError(f"Unsupported source type: {type(source).__name__}")
