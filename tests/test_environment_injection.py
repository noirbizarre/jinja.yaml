"""Injecting filters, tests and globals into the loading entry points."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from jinja2 import DictLoader

from jinja_yaml import Environment, load, load_dict, load_file, load_files
from jinja_yaml.resolver import resolve
from jinja_yaml.types import Document

TEMPLATE = {"x": "{{ 'hi' | shout }}", "y": "{{ 4 is big }}", "z": "{{ answer }}"}
EXPECTED = {"x": "HI", "y": True, "z": 42}
EXTRAS: dict[str, Any] = {
    "filters": {"shout": str.upper},
    "tests": {"big": lambda value: value > 3},
    "globals": {"answer": 42},
}


@pytest.fixture
def yaml_file(tmp_path: Path) -> Path:
    path = tmp_path / "a.yaml"
    path.write_text('x: "{{ \'hi\' | shout }}"\ny: "{{ 4 is big }}"\nz: "{{ answer }}"\n')
    return path


def test_dict_default_environment() -> None:
    assert load_dict(TEMPLATE, **EXTRAS) == EXPECTED


def test_file_default_environment(yaml_file: Path) -> None:
    assert load_file(yaml_file, **EXTRAS) == EXPECTED


def test_files_default_environment(yaml_file: Path, tmp_path: Path) -> None:
    other = tmp_path / "b.yaml"
    other.write_text("w: 1\n")
    assert load_files([yaml_file, other], **EXTRAS) == {**EXPECTED, "w": 1}


def test_load_dispatch(yaml_file: Path) -> None:
    assert load(TEMPLATE, **EXTRAS) == EXPECTED
    assert load(yaml_file, **EXTRAS) == EXPECTED
    assert load([yaml_file], **EXTRAS) == EXPECTED


def test_resolve(yaml_file: Path) -> None:
    assert resolve(cast("Document", TEMPLATE), **EXTRAS) == EXPECTED


def test_supplied_entries_override_environment_entries() -> None:
    env = Environment(
        filters={"shout": str.lower},
        tests={"big": lambda value: False},
        globals={"answer": 1},
    )
    assert load_dict(TEMPLATE, environment=env, **EXTRAS) == EXPECTED


def test_environment_entries_are_kept_when_not_overridden() -> None:
    env = Environment(filters={"other": str.title}, globals={"base": "kept"})
    result = load_dict(
        {"a": "{{ 'x' | other }}", "b": "{{ base }}", "c": "{{ answer }}"},
        environment=env,
        globals={"answer": 42},
    )
    assert result == {"a": "X", "b": "kept", "c": 42}


def test_environment_is_not_mutated() -> None:
    env = Environment(filters={"shout": str.lower}, globals={"answer": 1})
    filters, tests, globals_ = dict(env.filters), dict(env.tests), dict(env.globals)

    load_dict(TEMPLATE, environment=env, **EXTRAS)

    assert env.filters == filters
    assert env.tests == tests
    assert env.globals == globals_
    assert env.filters["shout"] is str.lower


def test_isolation_across_successive_calls() -> None:
    env = Environment()
    load_dict({"x": "{{ answer }}"}, environment=env, globals={"answer": 1})
    assert load_dict({"x": "{{ answer }}"}, environment=env, globals={"answer": 2}) == {"x": 2}
    with pytest.raises(Exception, match="answer"):
        load_dict({"x": "{{ answer }}"}, environment=env)


def test_default_environment_isolation_across_calls() -> None:
    assert load_dict({"x": "{{ answer }}"}, globals={"answer": 1}) == {"x": 1}
    with pytest.raises(Exception, match="answer"):
        load_dict({"x": "{{ answer }}"})


def test_subclass_and_configuration_are_preserved() -> None:
    seen: list[type] = []

    class Custom(Environment):
        def is_template(self, value: str) -> bool:
            seen.append(type(self))
            return super().is_template(value)

    env = Custom(loader=DictLoader({"part": "{{ answer }}"}))
    result = load_dict({"x": '{% include "part" %}'}, environment=env, globals={"answer": 42})

    assert result == {"x": 42}
    assert seen
    assert set(seen) == {Custom}


def test_load_files_configures_the_environment_once(
    yaml_file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import jinja_yaml.resolver as resolver_module

    calls: list[Environment] = []
    original = resolver_module._configure_environment

    def spy(*args: Any, **kwargs: Any) -> Environment:
        calls.append(original(*args, **kwargs))
        return calls[-1]

    monkeypatch.setattr(resolver_module, "_configure_environment", spy)
    other = tmp_path / "b.yaml"
    other.write_text("w: 1\n")

    load_files([yaml_file, other], **EXTRAS)

    assert len(calls) == 1
