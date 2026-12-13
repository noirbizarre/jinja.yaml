"""Tests for type conversion during value resolution."""

from __future__ import annotations

from ipaddress import IPv4Network
from typing import Any

import pytest

from jinja_yaml import TypeConversionError, load_dict, load_file, load_files


def test_converts_native_value() -> None:
    result = load_dict(
        {"ipv4": {"network": "192.168.0.0/24"}}, types={("ipv4", "network"): IPv4Network}
    )
    assert result["ipv4"]["network"] == IPv4Network("192.168.0.0/24")


def test_converts_template_produced_value() -> None:
    result = load_dict(
        {"prefix": "10.0.0", "net": "{{ prefix }}.0/24"}, types={("net",): IPv4Network}
    )
    assert result["net"] == IPv4Network("10.0.0.0/24")


def test_dependent_template_receives_converted_value() -> None:
    result = load_dict(
        {"net": "10.0.0.0/24", "size": "{{ net.num_addresses }}"}, types={("net",): IPv4Network}
    )
    assert result["size"] == 256


def test_dependent_on_parent_of_converted_node() -> None:
    result = load_dict(
        {"ipv4": {"network": "10.0.0.0/30"}, "size": "{{ ipv4.network.num_addresses }}"},
        types={("ipv4", "network"): IPv4Network},
    )
    assert result["size"] == 4


def test_converts_list_item_and_container() -> None:
    result = load_dict(
        {"nets": ["10.0.0.0/24", "10.0.1.0/24"], "pair": {"a": "1", "b": "2"}},
        types={("nets", 1): IPv4Network, ("pair",): lambda value: tuple(value.values())},
    )
    assert result["nets"] == ["10.0.0.0/24", IPv4Network("10.0.1.0/24")]
    assert result["pair"] == ("1", "2")


def test_converter_receives_resolved_children() -> None:
    result = load_dict(
        {"d": "x", "pair": {"a": "{{ d }}"}}, types={("pair",): lambda value: value["a"]}
    )
    assert result["pair"] == "x"


def test_conversion_failure_reports_path_target_and_cause() -> None:
    with pytest.raises(TypeConversionError) as info:
        load_dict({"ipv4": {"network": "nope"}}, types={("ipv4", "network"): IPv4Network})
    error = info.value
    assert error.key_path == ("ipv4", "network")
    assert error.target == "IPv4Network"
    assert "'ipv4.network'" in str(error)
    assert "IPv4Network" in str(error)
    assert isinstance(error.__cause__, ValueError)


def test_conversion_failure_includes_source_location(tmp_path: Any) -> None:
    path = tmp_path / "net.yaml"
    path.write_text("net: nope\n", encoding="utf-8")
    with pytest.raises(TypeConversionError) as info:
        load_file(path, types={("net",): IPv4Network})
    assert info.value.source_locations[0].line == 1


def test_types_supported_by_load_files(tmp_path: Any) -> None:
    first = tmp_path / "a.yaml"
    second = tmp_path / "b.yaml"
    first.write_text("net: 10.0.0.0/24\n", encoding="utf-8")
    second.write_text("other: 1\n", encoding="utf-8")
    result = load_files([first, second], types={("net",): IPv4Network})
    assert result["net"] == IPv4Network("10.0.0.0/24")


def test_omitted_types_leaves_values_unchanged() -> None:
    assert load_dict({"net": "10.0.0.0/24"}) == {"net": "10.0.0.0/24"}
    assert load_dict({"net": "10.0.0.0/24"}, types={}) == {"net": "10.0.0.0/24"}


@pytest.mark.parametrize(
    "types",
    [
        {(): dict},
        {"net": IPv4Network},
        {("net", 1.5): IPv4Network},
        {(True,): IPv4Network},
        {("missing",): IPv4Network},
        {("net", "child"): IPv4Network},
        {("items", 5): IPv4Network},
    ],
)
def test_invalid_configuration_raises_value_error(types: Any) -> None:
    with pytest.raises(ValueError, match=r"(?i)type conversion|types must|converter"):
        load_dict({"net": "10.0.0.0/24", "items": [1]}, types=types)


@pytest.mark.parametrize("types", [{("net",): "IPv4Network"}, [("net",)]])
def test_invalid_converter_or_types_argument_raises_type_error(types: Any) -> None:
    with pytest.raises(TypeError, match=r"(?i)types must|converter"):
        load_dict({"net": "10.0.0.0/24"}, types=types)
