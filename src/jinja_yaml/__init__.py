"""jinja.yaml — YAML configuration with dependency-aware Jinja templating."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from .api import load, load_dict, load_file, load_files
from .environment import Environment
from .exceptions import (
    CircularReferenceError,
    DuplicateKeyError,
    InvalidTemplateError,
    JinjaYamlError,
    LoadError,
    MergeError,
    MissingReferenceError,
    NamespaceCollisionError,
    ResolutionError,
    SourceLocation,
    TemplateEvaluationError,
    TypeConversionError,
)
from .merger import merge
from .resolver import resolve
from .types import MergeStrategy, TypeConverters

try:
    # The installed distribution's metadata is the single source of truth,
    # whichever stack wrote it: on this one the version comes from
    # `project.version` in pyproject.toml, and metadata is where
    # it lands either way. Reading a `VERSION` file written into the package —
    # what the previous generation of this template did — reports the version of
    # the *source tree*, which stops being the same thing the moment the package
    # is installed from a wheel.
    __version__ = version("jinja.yaml")
except PackageNotFoundError:  # pragma: no cover - only when running uninstalled
    __version__ = "0.0.0.dev0"

__all__ = [
    "CircularReferenceError",
    "DuplicateKeyError",
    "Environment",
    "InvalidTemplateError",
    "JinjaYamlError",
    "LoadError",
    "MergeError",
    "MergeStrategy",
    "MissingReferenceError",
    "NamespaceCollisionError",
    "ResolutionError",
    "SourceLocation",
    "TemplateEvaluationError",
    "TypeConversionError",
    "TypeConverters",
    "__version__",
    "load",
    "load_dict",
    "load_file",
    "load_files",
    "merge",
    "resolve",
]
