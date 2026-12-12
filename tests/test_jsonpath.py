"""Tests for JSONPath selectors in type conversion."""

from __future__ import annotations

import sys

from ipaddress import IPv4Network, IPv6Network
from typing import Any

import pytest

pytest.importorskip("jsonpath")

from jinja_yaml import TypeConversionError, load_dict, load_file


def test_exact_jsonpath() -> None:
    result = load_dict(
        {"ipv4": {"network": "192.168.0.0/24"}}, types={"$.ipv4.network": IPv4Network}
    )
    assert result["ipv4"]["network"] == IPv4Network("192.168.0.0/24")


def test_wildcard_across_mappings() -> None:
    document = {
        "vlans": {
            "a": {"ipv4": {"subnet": "10.0.0.0/24"}, "ipv6": {"prefix": "fd00::/64"}},
            "b": {"ipv4": {"subnet": "10.0.1.0/24"}, "ipv6": {"prefix": "fd00:1::/64"}},
        }
    }
    result = load_dict(
        document,
        types={"$.vlans.*.ipv4.subnet": IPv4Network, "$.vlans.*.ipv6.prefix": IPv6Network},
    )
    assert result["vlans"]["a"]["ipv4"]["subnet"] == IPv4Network("10.0.0.0/24")
    assert result["vlans"]["b"]["ipv4"]["subnet"] == IPv4Network("10.0.1.0/24")
    assert result["vlans"]["b"]["ipv6"]["prefix"] == IPv6Network("fd00:1::/64")


def test_multiple_matches_in_lists() -> None:
    result = load_dict(
        {"nets": [{"cidr": "10.0.0.0/24"}, {"cidr": "10.0.1.0/24"}]},
        types={"$.nets[*].cidr": IPv4Network},
    )
    assert [net["cidr"] for net in result["nets"]] == [
        IPv4Network("10.0.0.0/24"),
        IPv4Network("10.0.1.0/24"),
    ]


def test_converts_template_produced_value_and_feeds_dependents() -> None:
    result = load_dict(
        {
            "prefix": "10.0.0",
            "nets": {"a": "{{ prefix }}.0/24"},
            "size": "{{ nets.a.num_addresses }}",
        },
        types={"$.nets.*": IPv4Network},
    )
    assert result["nets"]["a"] == IPv4Network("10.0.0.0/24")
    assert result["size"] == 256


def test_selector_matching_nothing_is_ignored() -> None:
    assert load_dict({"a": 1}, types={"$.missing.*": int}) == {"a": 1}


def test_selector_can_mix_with_tuple_paths() -> None:
    result = load_dict(
        {"a": "10.0.0.0/24", "b": {"c": "10.0.1.0/24"}},
        types={("a",): IPv4Network, "$.b.c": IPv4Network},
    )
    assert result["a"] == IPv4Network("10.0.0.0/24")
    assert result["b"]["c"] == IPv4Network("10.0.1.0/24")


@pytest.mark.parametrize("selector", ["$..[", "$.a[", "net"])
def test_invalid_expression(selector: str) -> None:
    with pytest.raises(ValueError, match="Invalid type conversion selector"):
        load_dict({"a": 1}, types={selector: int})


def test_selector_matching_root_is_rejected() -> None:
    with pytest.raises(ValueError, match="root"):
        load_dict({"a": 1}, types={"$": dict})


def test_selector_requires_callable() -> None:
    with pytest.raises(ValueError, match="not callable"):
        load_dict({"a": 1}, types={"$.a": "int"})  # ty: ignore[invalid-argument-type]


def test_conversion_failure_reports_path_selector_and_target() -> None:
    with pytest.raises(TypeConversionError) as info:
        load_dict(
            {"vlans": {"a": {"subnet": "10.0.0.0/24"}, "b": {"subnet": "nope"}}},
            types={"$.vlans.*.subnet": IPv4Network},
        )
    error = info.value
    assert error.key_path == ("vlans", "b", "subnet")
    assert error.target == "IPv4Network"
    assert error.selector == "$.vlans.*.subnet"
    assert "'vlans.b.subnet'" in str(error)
    assert "$.vlans.*.subnet" in str(error)


def test_conversion_failure_includes_source_location(tmp_path: Any) -> None:
    path = tmp_path / "net.yaml"
    path.write_text("nets:\n  a: nope\n", encoding="utf-8")
    with pytest.raises(TypeConversionError) as info:
        load_file(path, types={"$.nets.*": IPv4Network})
    assert info.value.source_locations[0].line == 2


@pytest.mark.parametrize(
    "types",
    [
        {"$.a.*": int, "$.a.b": str},
        {("a", "b"): str, "$.a.*": int},
        {"$.a.b": int, "$['a']['b']": str},
    ],
)
def test_overlapping_rules_raise(types: Any) -> None:
    with pytest.raises(ValueError, match=r"Conflicting type conversion rules for 'a.b'"):
        load_dict({"a": {"b": "1"}}, types=types)


def test_compiles_each_expression_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import jsonpath

    calls: list[str] = []
    original = jsonpath.compile

    def counting(expression: str) -> Any:
        calls.append(expression)
        return original(expression)

    monkeypatch.setattr(jsonpath, "compile", counting)
    load_dict({"a": {"x": "1", "y": "2", "z": "3"}}, types={"$.a.*": int})
    assert calls == ["$.a.*"]


def test_missing_dependency_gives_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "jsonpath", None)
    with pytest.raises(ImportError, match=r"jinja\.yaml\[jsonpath\]"):
        load_dict({"a": "1"}, types={"$.a": int})


def test_tuple_paths_work_without_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "jsonpath", None)
    result = load_dict({"a": "1"}, types={("a",): int})
    assert result == {"a": 1}
    assert load_dict({"a": "1"}) == {"a": "1"}
