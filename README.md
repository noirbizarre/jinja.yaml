<!-- markdownlint-disable MD013 MD033 MD041 -->
<h1 align="center">jinja.yaml</h1>

<p align="center"><strong>YAML configuration with dependency-aware Jinja templating</strong></p>

<p align="center">
  <a href="https://github.com/noirbizarre/jinja.yaml/actions/workflows/ci.yaml">
    <img src="https://github.com/noirbizarre/jinja.yaml/actions/workflows/ci.yaml/badge.svg" alt="CI">
  </a>
  <a href="https://codecov.io/gh/noirbizarre/jinja.yaml">
    <img src="https://codecov.io/gh/noirbizarre/jinja.yaml/graph/badge.svg" alt="Codecov">
  </a>
  <a href="https://pypi.org/project/jinja.yaml/">
    <img src="https://img.shields.io/pypi/v/jinja.yaml" alt="PyPI">
  </a>
  <img src="https://img.shields.io/github/v/release/noirbizarre/jinja.yaml" alt="Release">
  <a href="https://github.com/j178/prek">
    <img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/j178/prek/master/docs/assets/badge-v0.json" alt="prek">
  </a>
  <img src="https://img.shields.io/github/license/noirbizarre/jinja.yaml" alt="License">
</p>

<!-- markdownlint-enable MD013 MD033 MD041 -->

---

<!-- One paragraph: what this does and why it exists. Lead with the problem, -->
YAML configuration with dependency-aware Jinja templating.

`jinja.yaml` loads one or more YAML documents containing [Jinja2][jinja]
expressions, merges them into a single logical document, and resolves the
references between keys — regardless of the order in which they are declared.

```yaml
domain: home.arpa
fqdn: "nas.{{ domain }}"
```

```python
from jinja_yaml import load_file

load_file("config.jinja.yaml")
# {"domain": "home.arpa", "fqdn": "nas.home.arpa"}
```

## Motivation

Configuration often contains values derived from other values: a fully-qualified
domain name built from a base domain, a connection string assembled from a host
and a port, a URL composed of several parts. Expressing these relationships by
hand is repetitive and error-prone.

`jinja.yaml` lets you express them as templates and resolves them for you. It is
a **generic library**: it knows nothing about hosts, inventories, environments
or any other domain-specific concept. Those belong to the consumers of the
library, which can inject them as [namespaces](#external-namespaces).

Key properties:

- **Declaration-order independent** — a key may reference another key defined
  later in the document.
- **Dependency-aware** — references are discovered statically and resolved
  lazily through a dependency graph, with caching.
- **Native rendering** — templates can produce Python values (`int`, `list`,
  `dict`, ...), including conversion of literal-looking strings.
- **Strict by default** — missing references, conflicting definitions and circular
  references raise errors; cross-source overrides are explicitly opt-in.

<!-- not the implementation. -->

## Installation

```Shell
pip install jinja.yaml
```

Requires Python 3.12 or later.

## Quick start

```python
from jinja_yaml import load, load_dict, load_file, load_files

# From a single file
config = load_file("config.jinja.yaml")

# From several files, with later sources overriding earlier values
config = load_files(["base.jinja.yaml", "overrides.jinja.yaml"], merge_strategy="override")

# From an in-memory mapping
config = load_dict({"fqdn": "nas.{{ domain }}", "domain": "home.arpa"})

# `load` dispatches on the type of its argument: a path, an iterable of paths,
# or a `dict` (other mapping types are treated as iterables of paths).
# Any other type raises `TypeError`.
config = load("config.jinja.yaml")
config = load(["base.jinja.yaml", "overrides.jinja.yaml"], merge_strategy="override")
config = load({"key": "{{ other }}", "other": "value"})
```

By default, every function returns a fully resolved plain `dict`. Pass a
zero-argument `MutableMapping` subclass as `mapping_cls` to customize the document
and its structural nested mappings. Mappings produced by template evaluation
retain their native type and identity; they are not converted by `mapping_cls`.

> [!TIP]
> Any file extension works, but we recommend `.jinja.yaml` (e.g.
> `config.jinja.yaml`): it makes the templated nature of the file explicit and
> enables proper syntax highlighting in most editors.

## Examples

### Declaration order does not matter

```python
load_dict({"fqdn": "nas.{{ domain }}", "domain": "home.arpa"})
# {"fqdn": "nas.home.arpa", "domain": "home.arpa"}

load_dict({"domain": "home.arpa", "fqdn": "nas.{{ domain }}"})
# {"fqdn": "nas.home.arpa", "domain": "home.arpa"}
```

### Nested structures and dotted access

```python
load_dict(
    {
        "net": {"domain": "home.arpa"},
        "url": "https://{{ net.domain }}",
        "hosts": ["{{ net.domain }}", "www.{{ net.domain }}"],
    }
)
# {
#     "net": {"domain": "home.arpa"},
#     "url": "https://home.arpa",
#     "hosts": ["home.arpa", "www.home.arpa"],
# }
```

### Templates render native Python values

Jinja's native rendering can return Python values rather than text:

```python
load_dict({"port": "{{ base }}", "base": 8080})
# {"port": 8080, "base": 8080}    <- port is an int, not "8080"
```

This is not a guarantee that a referenced string keeps its type: rendered text
that looks like a Python literal can be converted to that literal's value.
Plain strings without template syntax bypass rendering and remain unchanged:

```python
load_dict({"base": "8080", "copy": "{{ base }}"})
# {"base": "8080", "copy": 8080}
```

### Merge strategies

`load_files()` and `load()` accept the keyword-only `merge_strategy` option:

- `"strict"` (default) combines compatible sources and raises `DuplicateKeyError`
  for conflicting values.
- `"override"` recursively combines mappings while letting **later sources win**
  for lists, scalars, and incompatible value categories.

| Values at the same path | `strict` | `override` |
| --- | --- | --- |
| Key present in only one source | Copy its value | Copy its value |
| Two mappings | Recursively merge children | Recursively merge children |
| Two lists | Accept equal lists; otherwise raise | Replace the entire list |
| Scalars (strings, numbers, booleans, null) | Accept equal values; otherwise raise | Replace with the later value |
| Different categories | Accept Python-equal values; otherwise raise | Replace the entire earlier subtree |

For example, the low-level merge operation works on raw mappings:

```python
from jinja_yaml import merge

merge(
    [
        {"service": {"port": 80, "host": "localhost"}, "items": [1, 2]},
        {"service": {"port": 443}, "items": [3]},
    ],
    merge_strategy="override",
)
# {"service": {"port": 443, "host": "localhost"}, "items": [3]}
```

`resolve()` is the matching low-level operation: it renders the templates of a
raw document, such as the output of `merge()`, and returns a new document. It
accepts the same `namespaces`, `environment`, `filters`, `tests`, `globals` and
`types` options as `load()`.

The same policy applies across any number of sources, in iterable order.
Unmentioned mapping children survive; an empty mapping does not clear an earlier
mapping. Lists are atomic: they are never concatenated or merged by index. An
empty list replaces an earlier list, and explicit null replaces an earlier value
under `"override"`; null is not a deletion marker.

Strict merging uses Python equality (`==`) and retains the first equal value.
Consequently, `True`, `1`, and `1.0` are accepted as equal, including inside lists,
but their retained concrete type depends on source order. Override merging always
retains the later non-mapping value and its type, even when it compares equal.
Both modes copy containers without mutating inputs. An empty iterable produces
an empty mapping.

Merging happens **before template resolution**. Surviving templates see the final
merged values, and replaced templates are not evaluated. In strict mode, different
raw template strings conflict even if they would render to the same value.
`merge()` does not resolve templates itself.

The public `MergeStrategy` type alias describes the two supported strings.
Unknown strategies raise `ValueError` before sources are consumed or files read.
For a single path or `dict` passed to `load()`, the strategy is
validated but has no effect. `load_file()` and `load_dict()` do not need a merge
option. Duplicate keys within one YAML mapping remain errors under either policy.

### External namespaces

The loader accepts externally injected namespaces. Templates may reference them,
but the library itself knows nothing about their meaning:

```python
import os

load_dict(
    {"url": "https://{{ data.domain }}", "user": "{{ env.USER }}"},
    namespaces={"data": {"domain": "example.com"}, "env": os.environ},
)
```

Namespace names are reserved: defining a top-level key that shadows an injected
namespace raises `NamespaceCollisionError`.

### Type conversion

By default, resolved values are YAML scalars, lists, mappings or whatever a
template produces. To receive a specific Python type, pass `types`: a mapping
from an exact key path (a tuple of keys and list indices) to a callable.

```python
from ipaddress import IPv4Network

from jinja_yaml import load_dict

config = load_dict(
    {
        "ipv4": {"network": "192.168.0.0/24"},
        "size": "{{ ipv4.network.num_addresses }}",
    },
    types={("ipv4", "network"): IPv4Network},
)
# config["ipv4"]["network"] == IPv4Network("192.168.0.0/24")
# config["size"] == 256
```

- The callable receives the fully resolved value at that path, including a
  value produced by a template, and its result replaces that value.
- Conversion happens before the value is cached, so templates that depend on the
  node receive the converted object.
- A callable that raises produces a `TypeConversionError` with the key path
  (`key_path`), the callable's name (`target`) and the original exception as its
  cause.
- A path that is empty, malformed or not present in the source document raises
  `ValueError`. A converter that is not callable, or a `types` argument that is
  not a mapping, raises `TypeError`. Paths inside a
  template-produced value are not in the source document, so convert the
  template's own path instead.
- Tuple paths are exact. To match several nodes, use a JSONPath selector (see
  below).
- Without `types`, behavior is unchanged. `types` is accepted by `load`,
  `load_file`, `load_files`, `load_dict` and `resolve`.

#### JSONPath selectors

A key of `types` can also be a [JSONPath][jsonpath] expression, written as a
string that starts with `$`. One rule then converts every value the expression
matches. JSONPath support is optional. Install the `jsonpath` extra to use it:

```bash
pip install "jinja.yaml[jsonpath]"
```

```python
from ipaddress import IPv4Network, IPv6Network

from jinja_yaml import load_file

config = load_file(
    "network.yaml",
    types={
        "$.ipv4.network": IPv4Network,  # exact path
        "$.vlans.*.ipv4.subnet": IPv4Network,  # every VLAN
        "$.vlans.*.ipv6.prefix": IPv6Network,
    },
)
```

- Tuple paths and JSONPath selectors can be mixed in the same mapping.
- Each expression is compiled once. Selectors are matched against the source
  document, before templates are rendered. A template's own node can be matched
  and converted, but a node that exists only inside a template's output cannot.
- A selector that matches nothing is ignored.
- Every string key is read as a selector. A string that does not start with `$`,
  an invalid expression, and the selector `$` (which matches the whole document)
  each raise `ValueError`. If `python-jsonpath` is not
  installed, using a selector raises `ImportError` with the install command.
  Tuple paths and documents without `types` never need it.
- If two rules match the same value, `ValueError` names the value and both
  rules.
- When a converter fails on a value matched by a selector, `TypeConversionError`
  also exposes the expression as `selector`.

[jsonpath]: https://github.com/jg-rp/python-jsonpath

### Custom filters, tests and globals

The Jinja environment is configurable and is the single extension point:

```python
from jinja_yaml import Environment, load_dict

env = Environment(
    filters={"shout": str.upper},
    globals={"answer": 42},
)
load_dict({"x": "{{ 'hi' | shout }}-{{ answer }}"}, environment=env)
# {"x": "HI-42"}
```

For simple cases, pass `filters`, `tests` and `globals` directly to `load`,
`load_file`, `load_files`, `load_dict` and `resolve`, without building an
environment:

```python
load_dict(
    {"x": "{{ 'hi' | shout }}-{{ answer }}"},
    filters={"shout": str.upper},
    globals={"answer": 42},
)
# {"x": "HI-42"}
```

When `environment` is also given, it is the base: the supplied entries are added
to it and replace same-named entries. The environment you pass is not modified;
each call works on an isolated copy that keeps its class (including subclasses
of `Environment`) and its configuration.

### Errors

```python
from jinja_yaml import CircularReferenceError, load_dict

try:
    load_dict({"a": "{{ b }}", "b": "{{ c }}", "c": "{{ a }}"})
except CircularReferenceError as error:
    print(error)
# Circular reference detected: a -> b -> c -> a
```

#### Resolution diagnostics

All resolution failures derive from `ResolutionError` (and `JinjaYamlError`):

- `MissingReferenceError`: an unknown root key/namespace or an undefined nested
  attribute/item. `.reference` contains the missing root name when statically
  known, otherwise `None`.
- `InvalidTemplateError`: invalid syntax or failed static template analysis.
- `TemplateEvaluationError`: evaluation failed, including Python exceptions from
  filters, globals, or template operators. Also an `InvalidTemplateError`.
- `CircularReferenceError`: a dependency cycle; `.cycle` is the ordered, closed
  list of key paths, such as `[("a",), ("b",), ("a",)]`.

Errors expose `.key_path` (the failing key as a tuple), `.dependency_chain`
(a tuple of active key paths, or the closed cycle), and optional `.location`
metadata. Static analysis failures have no active resolution chain. These fields
let applications build their own diagnostics without parsing exception messages:

```python
from jinja_yaml import MissingReferenceError, load_dict

try:
    load_dict({"url": "{{ host }}", "host": "{{ domain }}"})
except MissingReferenceError as error:
    print(error)
    print(error.key_path, error.reference, error.dependency_chain)
# Missing reference at 'host': reference to undefined key or namespace 'domain'
# ('host',) domain (('url',), ('host',))
```

Wrapped failures retain the original exception in `error.__cause__`. Statically
detected missing roots and configuration cycles have no underlying exception.
File-based loads retain YAML origins through merging and resolution. Pipeline-generated
resolution errors expose `.source_locations`, a tuple of `SourceLocation` objects with the
source filename and one-based line/column of each contributing YAML value. For
missing references, evaluation failures, and cycles, `.location` is the first
available configuration origin. Messages also include these origins.
Caller-raised `ResolutionError` instances from filters, globals, or other extensions
pass through unchanged, retaining their original metadata.

Syntax errors keep their separate template coordinates in `.location`: a
one-based template line and, for loader-backed templates, the template source
when available. `.source_locations` identifies the YAML declaration as well.
YAML marks refer to the start of the value (including a block scalar's `|` or
`>`), not the exact failing character inside its template text.

```python
from jinja_yaml import MissingReferenceError, load_files

try:
    load_files(["base.yaml", "service.yaml"])
except MissingReferenceError as error:
    for origin in error.source_locations:
        print(origin.source, origin.line, origin.column)
```

Recursive merges retain the contributing origins of each container and its
individual children. Under `"strict"`, identical definitions retain all their
origins in input order; conflicting definitions raise an error. Under
`"override"`, replaced values (including equal leaves and lists) retain only the
winning source's origins. Discarded subtree origins are removed; unchanged
siblings retain theirs. A rendered value belongs
to its template declaration, including any mapping/list descendants it produces,
rather than to its dependencies. Alias origins refer to the anchor definition.
In-memory loads have no source coordinates, and `.source_locations` is empty.
Metadata stays internal to the load pipeline; successful calls return ordinary
configuration mappings as before. Direct low-level operations on plain mappings
do not recover discarded file metadata.

#### Loading and validation errors

Input documents must be mappings with string keys at every depth. Values may
be nested mappings, lists, strings, integers, floats, booleans, or nulls. Empty
files and explicit YAML null documents (`null` or `~`) load as empty mappings.
Other top-level values, including lists, are rejected.

These rules also apply to `load_dict`, which copies its input without mutating
it. Dates/timestamps, binary data, sets, tuples, arbitrary Python objects, and
unsupported YAML tags are rejected. Quote date-like values such as
`"2026-01-01"` to keep them as strings. Nonrecursive YAML aliases and shared
in-memory containers are accepted; recursive structures are rejected. YAML
merge keys (`<<`) are unsupported; a quoted `"<<"` is an ordinary string key.
Validation here concerns loaded document data, not injected namespaces or
values produced by template evaluation.

Repeated keys within a YAML mapping raise `DuplicateKeyError`, even when their
values are identical. Its `.path` identifies the full nested key, including
list indices. When merging separate documents with the default `"strict"`
strategy, identical leaf values are allowed, but conflicting values raise
`DuplicateKeyError`. The `"override"` strategy replaces cross-source conflicts.
Its `.existing_locations` and `.incoming_locations` tuples identify both sides
when source metadata is available, including earlier identical definitions in a
cross-file conflict. Within a single file, these locations point to key tokens.

File-reading failures, invalid YAML, and unsupported document shapes raise
`LoadError` (`DuplicateKeyError` is also a `LoadError`). File errors identify
the source filename; validation errors include a logical key path and, when
available, one-based line and column numbers. Duplicate errors also identify
the first definition. Alias diagnostics use the anchor's definition location.
In-memory errors identify the logical path without source coordinates.
Underlying parser, filesystem, and decoding exceptions are preserved as
`error.__cause__`.

```python
from jinja_yaml import LoadError, load_file

try:
    load_file("config.jinja.yaml")
except LoadError as error:
    print(error)
# For a repeated key, for example:
# Duplicate key in config.jinja.yaml, line 3, column 5 at 'items[0].key'; first defined at line 2, column 5
```

## Architecture

The library operates in four independent phases, each backed by a focused
module under `src/jinja_yaml/`:

| Phase        | Module           | Responsibility |
|--------------|------------------|----------------|
| **Load**     | `loader.py`      | Read YAML (file, files or mapping) into raw document trees. Rejects duplicate keys within a document. |
| **Merge**    | `merger.py`      | Recursively combine documents with explicit strict or later-source-wins override semantics, independent of filenames. |
| **Resolve**  | `resolver.py`    | Evaluate templated values against the merged document. |
| **Validate** | *(future)*       | Optional schema validation. The architecture is designed to accommodate it without a redesign. |

Supporting modules:

- `graph.py` — a generic dependency graph using `graphlib` for dependency-first
  ordering and cycle detection.
- `environment.py` — the configurable Jinja `Environment` (native types,
  strict undefined, custom filters/tests/globals).
- `exceptions.py` — the exception hierarchy.
- `types.py` — shared type aliases.
- `provenance.py` — private source-aware documents that carry YAML origins
  between phases.
- `_analysis.py` — static analysis of the root variables and key paths that
  templates reference, including loader-backed templates.
- `_jsonpath.py` — optional JSONPath selectors for type conversion.
- `api.py` — the small public API.

### How resolution works

1. The merged document is walked to collect every value and its key path.
2. For each leaf, the referenced keys are discovered **statically** from the
   template's syntax tree, and recorded as edges in a dependency graph.
   Containers also depend on their immediate children. An edge `a -> b` means
   that `a` depends on `b`.
3. Cycles are detected up-front and reported as `CircularReferenceError` with
   a deterministic closed path (`a -> b -> c -> a`), including nested keys and
   list indices where applicable.
4. Values are resolved **lazily** and **cached**, rendering through a
   `NativeEnvironment` so single-expression values keep their native type. A
   runtime resolution stack acts as a defensive net for dependencies introduced
   by custom filters or globals that static analysis cannot see.

### Static template analysis and its limits

A reference depends on the keys it reads. `{{ settings.host }}` depends on
`settings.host` only, so a field can read a sibling or a value elsewhere in its
own top-level mapping:

```yaml
vlans:
  trusted:
    id: 10
    subnet: "{{ base.subnets(8)[vlans.trusted.id] }}"
```

The template receives a partial copy of `vlans` that holds the resolved
`vlans.trusted.id`. Constant attribute access (`a.b.c`), constant subscripts
(`a['b']`) and non-negative list indices (`a[0]`) narrow a reference. The
reference stops narrowing at a templated value, because what follows applies to
the rendered result.

A reference depends on the **whole value** at the point where it stops being a
constant access:

- The value is used as a whole: `{{ settings }}`, `{{ settings | length }}`,
  `{% for item in settings %}`.
- The key is computed: `{{ settings[name] }}`, `{{ items[-1] }}`.
- The next name is a method of the container: `{{ settings.items() }}`,
  `{{ names.index('a') }}`.
- The root is read by a statically referenced loader template.

A field that depends on a container holding that field is circular, for example
`copy: "{{ settings }}"` inside `settings`. Injected namespaces and Jinja
environment globals are not configuration graph nodes.

Configure a Jinja loader that provides template source to discover dependencies
in statically named templates:

```python
from jinja2 import DictLoader
from jinja_yaml import Environment, load_dict

env = Environment(loader=DictLoader({"message": "Hello {{ name }}!"}))
result = load_dict(
    {"greeting": '{% include "message" %}', "name": "world"},
    environment=env,
)
assert result["greeting"] == "Hello world!"
```

Static `include`, `import`, `from ... import`, and `extends` references are
followed transitively. Includes share context by default; imports do not.
Explicit `with context` and `without context` are respected, and caller-local
variables (such as loop variables or preceding assignments) do not become
configuration dependencies. Include fallback lists use the first available
template; missing includes with `ignore missing` contribute no dependencies.
Analysis results are reused when constructing each value's render context.

Analysis is conservative, not execution-path-aware: references in untaken
branches and overridden parent blocks can still introduce dependencies or
missing-key errors. Required static templates are checked before rendering;
missing templates and invalid syntax report the owning configuration path.
Recursive static template-reference chains are unsupported and report the
template chain rather than recursing indefinitely during analysis.

Dynamic references such as `{% include template_name %}` retain Jinja's runtime
behavior. The name expression is analyzed, but additional variables used only
inside the selected template are **not** discovered automatically. Such targets
can use Jinja globals or context already supplied by the caller; otherwise they
may fail at render time. Runtime dependency discovery is not provided.

## Roadmap

- Optional schema validation (the `Validate` phase).
- A richer `Document` return type exposing raw data and the dependency graph,
  alongside the current plain-`dict` API.
- Dependency graph inspection and visualisation helpers.

## Development

The project uses [uv][uv] for dependency management, [mise][mise] for task
automation, [Ruff][ruff] for linting and formatting, [ty][ty] for type
checking, and [prek][prek] for pre-commit hooks.

```console
# Install the toolchain and the hooks
mise install

# Install the project with every dependency group
mise run install

# Run the test suite
mise run test

# Run the test suite with coverage
mise run cover

# Lint (Ruff) and type-check
mise run lint
mise run typecheck

# Run the file-validation hooks
mise run hooks

# Format the code
mise run format

# Run the core Python quality checks (format, lint, types, coverage)
mise run ci
```

Commits follow the [Conventional Commits][conventional] specification, enforced
via [Commitizen][commitizen] with the [Emotional][emotional] plugin.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Released under the [MIT License](LICENSE).

[jinja]: https://jinja.palletsprojects.com/
[uv]: https://docs.astral.sh/uv/
[mise]: https://mise.jdx.dev/
[ruff]: https://docs.astral.sh/ruff/
[ty]: https://docs.astral.sh/ty/
[prek]: https://github.com/j178/prek
[commitizen]: https://commitizen-tools.github.io/commitizen/
[emotional]: https://github.com/noirbizarre/emotional
[conventional]: https://www.conventionalcommits.org/
