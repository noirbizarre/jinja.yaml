"""Resolution phase: evaluate templated values against the merged document.

The resolver ties the other modules together:

1. Walk the merged tree, recording value paths and container dependencies.
2. Statically discover, for each leaf, the keys it references (as deep as its
   constant attribute and subscript accesses go) and record the corresponding
   edges in a :class:`~jinja_yaml.graph.DependencyGraph`, including requirements
   from statically referenced loader templates.
3. Detect cycles up-front and raise :class:`CircularReferenceError`.
4. Resolve values lazily, caching each resolved node, and rendering through the
   :class:`~jinja_yaml.environment.Environment` for native Python results,
   including conversion of literal-looking rendered strings.

A runtime resolution stack is maintained as a defensive net: it catches cycles
introduced by custom filters, globals or functions that static analysis cannot
see.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping
from typing import Any, NamedTuple, overload

from jinja2 import TemplateError, TemplateSyntaxError, Undefined, UndefinedError

from ._jsonpath import expand_selector
from .environment import Environment, _configure_environment
from .exceptions import (
    CircularReferenceError,
    InvalidTemplateError,
    MissingReferenceError,
    NamespaceCollisionError,
    ResolutionError,
    SourceLocation,
    TemplateEvaluationError,
    TypeConversionError,
)
from .graph import DependencyGraph
from .provenance import _annotate_resolution, _Provenance, _SourceDocument
from .types import (
    Document,
    KeyPath,
    MappingClass,
    Namespaces,
    Node,
    ResolvedDocument,
    TypeConverters,
    format_key_path,
)

__all__ = ["resolve"]


@overload
def resolve(
    document: Document,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
) -> dict[str, Any]: ...


@overload
def resolve[M: MutableMapping[str, Any]](
    document: Document,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: type[M],
) -> M: ...


def resolve(
    document: Document,
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> ResolvedDocument:
    """Resolve every templated value in ``document`` and return a new document.

    Structural document mappings are built with ``mapping_cls``, which defaults
    to :class:`dict`. Pass a zero-argument :class:`~collections.abc.MutableMapping`
    subclass to customize them. Mappings produced by template evaluation retain
    their native type and identity instead of being converted.

    ``filters``, ``tests`` and ``globals`` are added to the base environment
    (``environment``, or the default one) and replace same-named entries. The
    caller's environment is never mutated: the resolution runs on an isolated
    copy that keeps its class and configuration.

    ``types`` maps exact key paths (tuples) or JSONPath expressions (strings
    starting with ``$``) to callables. Each callable receives the fully resolved
    value at every matched path, and its result replaces that value before it is
    cached, so dependent templates receive the converted object. JSONPath
    selectors are matched against the source document, require the optional
    ``jsonpath`` extra, and may match nothing. Invalid configuration, including
    two rules matching the same value, raises :class:`ValueError`; a missing
    ``python-jsonpath`` raises :class:`ImportError`; a failing callable raises
    :class:`TypeConversionError`.
    """
    return _resolve(
        _SourceDocument(document),
        namespaces=namespaces,
        environment=environment,
        filters=filters,
        tests=tests,
        globals=globals,
        types=types,
        mapping_cls=mapping_cls,
    ).data


def _resolve(
    document: _SourceDocument[Document],
    *,
    namespaces: Namespaces | None = None,
    environment: Environment | None = None,
    filters: Mapping[str, Any] | None = None,
    tests: Mapping[str, Any] | None = None,
    globals: Mapping[str, Any] | None = None,
    types: TypeConverters | None = None,
    mapping_cls: MappingClass = dict,
) -> _SourceDocument[ResolvedDocument]:
    namespaces = namespaces or {}
    environment = _configure_environment(environment, filters=filters, tests=tests, globals=globals)
    converters = _validate_converters(document.data, types)
    _check_namespace_collisions(document.data, namespaces)
    resolver = _Resolver(document, namespaces, environment, mapping_cls, converters)
    return resolver.run()


class _Rule(NamedTuple):
    """A converter and the JSONPath selector that registered it, if any."""

    converter: Callable[[Any], Any]
    selector: str | None = None


def _describe(path: KeyPath, rule: _Rule) -> str:
    return repr(rule.selector) if rule.selector is not None else repr(format_key_path(path))


def _syntax_error(
    path: KeyPath,
    error: TemplateSyntaxError,
    *,
    dependency_chain: tuple[KeyPath, ...] = (),
) -> InvalidTemplateError:
    """Describe a template syntax error the same way in every phase."""
    template = f" in template {error.name!r}" if error.name else ""
    return InvalidTemplateError(
        path,
        f"{error}{template}",
        dependency_chain=dependency_chain,
        location=SourceLocation(error.filename or error.name, error.lineno),
    )


def _validate_converters(document: Document, types: TypeConverters | None) -> dict[KeyPath, _Rule]:
    if types is None:
        return {}
    if not isinstance(types, Mapping):
        raise TypeError(
            "types must be a mapping of key paths or JSONPath selectors to callables, "
            f"got {type(types).__name__}"
        )
    converters: dict[KeyPath, _Rule] = {}
    for key, converter in types.items():
        if isinstance(key, str):
            _register_selector(converters, document, key, converter)
        else:
            _register_path(converters, document, key, converter)
    return converters


def _register_selector(
    converters: dict[KeyPath, _Rule],
    document: Document,
    selector: str,
    converter: Callable[[Any], Any],
) -> None:
    if not callable(converter):
        raise TypeError(
            f"Invalid type converter for {selector!r}: {type(converter).__name__} is not callable"
        )
    for matched in expand_selector(document, selector):
        if not matched:
            raise ValueError(
                f"Invalid type conversion selector {selector!r}: it matches the document root"
            )
        _register(converters, matched, _Rule(converter, selector))


def _register_path(
    converters: dict[KeyPath, _Rule],
    document: Document,
    path: KeyPath,
    converter: Callable[[Any], Any],
) -> None:
    if (
        not isinstance(path, tuple)
        or not path
        or not all(isinstance(part, (str, int)) and not isinstance(part, bool) for part in path)
    ):
        raise ValueError(
            f"Invalid type conversion path {path!r}: expected a non-empty tuple of "
            "keys and list indices"
        )
    if not callable(converter):
        raise TypeError(
            f"Invalid type converter for {format_key_path(path)!r}: "
            f"{type(converter).__name__} is not callable"
        )
    if not _has_path(document, path):
        raise ValueError(
            f"Type conversion path {format_key_path(path)!r} does not exist in the document"
        )
    _register(converters, path, _Rule(converter))


def _register(converters: dict[KeyPath, _Rule], path: KeyPath, rule: _Rule) -> None:
    existing = converters.get(path)
    if existing is not None:
        raise ValueError(
            f"Conflicting type conversion rules for {format_key_path(path)!r}: "
            f"{_describe(path, existing)} and {_describe(path, rule)} both match it"
        )
    converters[path] = rule


def _has_path(document: Document, path: KeyPath) -> bool:
    node: Node = document
    for part in path:
        if isinstance(node, dict) and isinstance(part, str) and part in node:
            node = node[part]
        elif isinstance(node, list) and isinstance(part, int) and -1 < part < len(node):
            node = node[part]
        else:
            return False
    return True


def _check_namespace_collisions(document: Document, namespaces: Namespaces) -> None:
    for name in namespaces:
        if name in document:
            raise NamespaceCollisionError(name)


class _Resolver:
    """Stateful helper performing a single resolution pass with caching."""

    def __init__(
        self,
        document: _SourceDocument[Document],
        namespaces: Namespaces,
        environment: Environment,
        mapping_cls: MappingClass,
        converters: dict[KeyPath, _Rule],
    ) -> None:
        self._document = document.data
        self._origins = document.origins
        self._resolved_origins: _Provenance = {}
        self._namespaces = namespaces
        self._env = environment
        self._mapping_cls = mapping_cls
        self._converters = converters
        self._cache: dict[KeyPath, Any] = {}
        self._stack: list[KeyPath] = []
        self._graph = DependencyGraph()
        self._references: dict[KeyPath, tuple[KeyPath, ...]] = {}

    def _error(self, error: ResolutionError) -> ResolutionError:
        locations = self._origins.get(error.key_path, ()) if error.key_path is not None else ()
        return _annotate_resolution(error, locations)

    def run(self) -> _SourceDocument[ResolvedDocument]:
        self._build_graph(self._document, path=())
        cycle = self._graph.find_cycle()
        if cycle is not None:
            raise self._error(CircularReferenceError(cycle))
        resolved = self._mapping_cls()
        for key, value in self._document.items():
            resolved[key] = self._resolve_node(value, (key,))
        if () in self._origins:
            self._resolved_origins[()] = self._origins[()]
        return _SourceDocument(resolved, self._resolved_origins)

    # -- dependency graph -------------------------------------------------

    def _build_graph(self, node: Node, *, path: KeyPath) -> None:
        if path:
            self._graph.add_node(path)
        if isinstance(node, str) and self._env.is_template(node):
            self._add_reference_edges(node, path)
        elif isinstance(node, dict):
            for key, value in node.items():
                if path:
                    self._graph.add_edge(path, (*path, key))
                self._build_graph(value, path=(*path, key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                self._graph.add_edge(path, (*path, index))
                self._build_graph(value, path=(*path, index))

    def _add_reference_edges(self, source: str, path: KeyPath) -> None:
        for reference in self._referenced_paths(source, path):
            if reference[0] in self._document:
                target = self._locate(reference)
                if not target.stub_only:
                    self._graph.add_edge(path, target.path)

    def _referenced_paths(self, source: str, path: KeyPath) -> tuple[KeyPath, ...]:
        if path in self._references:
            return self._references[path]
        try:
            references = tuple(sorted(self._env.referenced_paths(source), key=_sort_key))
        except TemplateSyntaxError as error:
            raise self._error(_syntax_error(path, error)) from error
        except (TemplateError, TypeError) as error:
            raise self._error(
                InvalidTemplateError(path, f"Failed to analyze template: {error}")
            ) from error
        self._references[path] = references
        return references

    # -- resolution -------------------------------------------------------

    def _resolve_node(self, node: Node, path: KeyPath) -> Any:
        if path in self._cache:
            return self._cache[path]
        if path in self._stack:
            cycle = [*self._stack[self._stack.index(path) :], path]
            raise self._error(CircularReferenceError(cycle))

        self._stack.append(path)
        try:
            resolved = self._convert(self._resolve_value(node, path), path)
        finally:
            self._stack.pop()

        self._cache[path] = resolved
        if path in self._origins:
            self._resolved_origins[path] = self._origins[path]
        return resolved

    def _convert(self, value: Any, path: KeyPath) -> Any:
        rule = self._converters.get(path)
        if rule is None:
            return value
        converter = rule.converter
        try:
            return converter(value)
        except Exception as error:
            target = getattr(converter, "__qualname__", None) or repr(converter)
            raise self._error(
                TypeConversionError(
                    path,
                    target,
                    f"{type(error).__name__}: {error}",
                    dependency_chain=tuple(self._stack),
                    selector=rule.selector,
                )
            ) from error

    def _resolve_value(self, node: Node, path: KeyPath) -> Any:
        if isinstance(node, str) and self._env.is_template(node):
            result = self._render(node, path)
            if locations := self._origins.get(path):
                self._record_produced_origins(result, path, locations)
            return result
        if isinstance(node, dict):
            result = self._mapping_cls()
            for key, value in node.items():
                result[key] = self._resolve_node(value, (*path, key))
            return result
        if isinstance(node, list):
            return [self._resolve_node(value, (*path, index)) for index, value in enumerate(node)]
        return node

    def _record_produced_origins(
        self,
        node: Any,
        path: KeyPath,
        locations: tuple[SourceLocation, ...],
    ) -> None:
        """Generated descendants belong to the template, not its dependencies."""
        active: set[int] = set()
        pending: list[tuple[Any, KeyPath, bool]] = [(node, path, False)]
        while pending:
            node, path, leaving = pending.pop()
            if leaving:
                active.remove(id(node))
                continue
            self._resolved_origins[path] = locations
            if id(node) in active:
                continue
            if isinstance(node, (Mapping, list)):
                active.add(id(node))
                pending.append((node, path, True))
                children = node.items() if isinstance(node, Mapping) else enumerate(node)
                pending.extend((value, (*path, key), False) for key, value in children)

    def _render(self, source: str, path: KeyPath) -> Any:
        # Static sources were validated during graph construction. Dynamic
        # loader targets can still fail at render time.
        context = self._build_context(source, path)
        try:
            template = self._env.from_string(source)
            result = template.render(context)
            _check_defined(result)
            return result
        except ResolutionError:
            # Preserve domain errors raised by caller-provided extensions.
            raise
        except UndefinedError as error:
            raise self._error(
                MissingReferenceError(path, message=str(error), dependency_chain=tuple(self._stack))
            ) from error
        except TemplateSyntaxError as error:
            raise self._error(
                _syntax_error(path, error, dependency_chain=tuple(self._stack))
            ) from error
        except Exception as error:
            # Jinja lets Python errors from operators, filters and globals escape.
            raise self._error(
                TemplateEvaluationError(
                    path,
                    f"Evaluation failed ({type(error).__name__}): {error}",
                    dependency_chain=tuple(self._stack),
                )
            ) from error

    def _build_context(self, source: str, path: KeyPath) -> dict[str, Any]:
        """Resolve exactly the dependencies a template needs, then expose them.

        A root that the template only reads through constant accesses, such as
        ``settings.host``, is exposed as a partial copy that holds just the
        resolved values it reads. Any other use exposes the whole root.

        Any referenced root variable that matches neither a document key nor an
        injected namespace is a missing reference and fails loudly. This is
        needed because a native, single-expression template renders an
        undefined value without triggering Jinja's ``StrictUndefined`` guard.
        """
        context: dict[str, Any] = dict(self._namespaces)
        plan: _Plan = {}
        for reference in self._referenced_paths(source, path):
            name: Any = reference[0]
            if name in self._document:
                target = self._locate(reference)
                _plan(plan, target.path, whole=not target.stub_only)
            elif name not in self._namespaces and name not in self._env.globals:
                raise self._error(
                    MissingReferenceError(path, name, dependency_chain=tuple(self._stack))
                )
        for name, subplan in plan.items():
            context[name] = self._expose((name,), subplan)
        return context

    def _locate(self, reference: KeyPath) -> _Target:
        """Find the document node that satisfies a constant access chain.

        The chain is followed through the source document for as long as it
        names a mapping key or a list index. It stops at the first value a
        template may produce (a leaf), because anything past it applies to the
        rendered result. It also stops at a container when the next step could
        be a method of the container (``items``, ``append``) or is not a valid
        key, so that the whole container is used instead.
        """
        node = self._node_at(reference[:1])
        path: KeyPath = (reference[0],)
        for key in reference[1:]:
            if isinstance(node, dict):
                if isinstance(key, str) and self._is_member(key, dict):
                    break
                if key not in node:
                    return _Target(path, stub_only=True)
            elif isinstance(node, list):
                if not isinstance(key, int):
                    break
                if key >= len(node):
                    return _Target(path, stub_only=True)
            else:
                break
            node = node[key]
            path = (*path, key)
        return _Target(path)

    def _is_member(self, key: str, container: type) -> bool:
        return hasattr(container, key) or hasattr(self._mapping_cls, key)

    def _node_at(self, path: KeyPath) -> Any:
        node: Any = self._document
        for key in path:
            node = node[key]
        return node

    def _expose(self, path: KeyPath, plan: _Plan | None) -> Any:
        """Resolve the planned part of the node at ``path`` for a template.

        ``None`` resolves the node completely. A mapping is a partial copy that
        keeps only the planned children, which is all the template can read.
        """
        node = self._node_at(path)
        if plan is None:
            return self._resolve_node(node, path)
        if isinstance(node, list):
            items: Any = [None] * (max(plan, default=-1) + 1)
            for key, subplan in plan.items():
                items[key] = self._expose((*path, key), subplan)
            return items
        partial: Any = self._mapping_cls()
        for key, subplan in plan.items():
            partial[key] = self._expose((*path, key), subplan)
        return partial


class _Target(NamedTuple):
    """The document node a reference needs.

    ``stub_only`` means the reference names a child that the container does not
    have, so the container only has to exist and none of its content is needed.
    """

    path: KeyPath
    stub_only: bool = False


type _Plan = dict[Any, _Plan | None]
"""The nodes to expose under a container: ``None`` stands for a whole node."""


def _plan(plan: _Plan, path: KeyPath, *, whole: bool) -> None:
    """Record that a template needs the node at ``path`` in ``plan``."""
    for key in path[:-1]:
        child = plan.setdefault(key, {})
        if child is None:
            return  # An ancestor is already exposed completely.
        plan = child
    if whole:
        plan[path[-1]] = None
    else:
        plan.setdefault(path[-1], {})


def _sort_key(path: KeyPath) -> tuple[tuple[bool, str], ...]:
    """Order paths deterministically even when they mix keys and list indices."""
    return tuple((isinstance(key, int), str(key)) for key in path)


def _check_defined(result: Any) -> None:
    """Check native containers without copying them or following cycles."""
    pending = [result]
    visited: set[int] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, Undefined):
            # Native rendering need not use the Undefined, even under StrictUndefined.
            raise UndefinedError(str(value) or "Template returned an undefined value")
        if id(value) in visited:
            continue
        if isinstance(value, Mapping):
            visited.add(id(value))
            pending.extend(value.keys())
            pending.extend(value.values())
        elif isinstance(value, (list, tuple, set, frozenset)):
            visited.add(id(value))
            pending.extend(value)
