"""References depend on the keys they read, not on the whole root key."""

from __future__ import annotations

from collections import OrderedDict
from ipaddress import IPv4Network

import pytest

from jinja2 import DictLoader

from jinja_yaml import load_dict
from jinja_yaml.environment import Environment
from jinja_yaml.exceptions import CircularReferenceError, MissingReferenceError
from jinja_yaml.types import KeyPath


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("{{ a.b.c }}", {("a", "b", "c")}),
        ("{{ a['b']['c'] }}", {("a", "b", "c")}),
        ("{{ a.b[0].c }}", {("a", "b", 0, "c")}),
        ("{{ a }}", {("a",)}),
        ("{{ a.b }} {{ a }}", {("a", "b"), ("a",)}),
        ("{{ a.b.c }} {{ a.d }}", {("a", "b", "c"), ("a", "d")}),
        ("{{ a[k].c }}", {("a",), ("k",)}),
        ("{{ a.b[k].c }}", {("a", "b"), ("k",)}),
        ("{{ a[-1] }}", {("a",)}),
        ("{{ a[1.5] }}", {("a",)}),
        ("{{ a[true] }}", {("a",)}),
        ("{{ a[1:2] }}", {("a",)}),
        ("{{ a.b | length }}", {("a", "b")}),
        ("{{ a.b.items() }}", {("a", "b", "items")}),
        ("{% for x in a.b %}{{ x.c }}{% endfor %}", {("a", "b")}),
        ("{% set a = {} %}{{ a.b }}", set()),
        ("{{ f(a.b).c }}", {("a", "b"), ("f",)}),
        ("{{ a.b if c.d else e }}", {("a", "b"), ("c", "d"), ("e",)}),
    ],
)
def test_referenced_paths(source: str, expected: set[KeyPath]) -> None:
    assert Environment().referenced_paths(source) == expected


def test_referenced_paths_of_loader_templates_are_whole_roots() -> None:
    env = Environment(loader=DictLoader({"part": "{{ value.inner }}"}))
    assert env.referenced_paths('{% include "part" %}{{ other.key }}') == {
        ("value",),
        ("other", "key"),
    }


def test_sibling_reference_inside_the_same_root() -> None:
    document = {"settings": {"host": "localhost", "port": 8080, "url": "{{ settings.host }}"}}
    assert load_dict(document)["settings"]["url"] == "localhost"


def test_sibling_reference_through_a_subscript() -> None:
    document = {"settings": {"host": "localhost", "url": "{{ settings['host'] }}"}}
    assert load_dict(document)["settings"]["url"] == "localhost"


def test_nested_sibling_and_cousin_references() -> None:
    document = {
        "vlans": {
            "trusted": {
                "id": 10,
                "name": "Trusted",
                "label": "{{ vlans.trusted.name }} ({{ vlans.trusted.id }})",
                "peer": "{{ vlans.servers.label }}",
            },
            "servers": {"id": 20, "label": "servers-{{ vlans.servers.id }}"},
        }
    }
    resolved = load_dict(document)
    assert resolved["vlans"]["trusted"]["label"] == "Trusted (10)"
    assert resolved["vlans"]["trusted"]["peer"] == "servers-20"


def test_references_into_a_templated_value_use_the_rendered_result() -> None:
    document = {
        "net": {"base": "{{ '10.0.0.0/8' }}", "first": "{{ net.base.split('/')[0] }}"},
    }
    assert load_dict(document)["net"]["first"] == "10.0.0.0"


def test_reference_to_a_converted_value_receives_the_converted_object() -> None:
    document = {
        "ipv4": {"network": "192.168.0.0/16"},
        "vlans": {
            "id": 10,
            "subnet": "{{ (ipv4.network.subnets(8) | list)[vlans.id] }}",
        },
    }
    resolved = load_dict(document, types={("ipv4", "network"): IPv4Network})
    assert str(resolved["vlans"]["subnet"]) == "192.168.10.0/24"


def test_list_items_can_reference_their_siblings() -> None:
    document = {"hosts": ["alpha", "{{ hosts[0] }}-copy", "{{ hosts[1] }}!"]}
    assert load_dict(document)["hosts"] == ["alpha", "alpha-copy", "alpha-copy!"]


def test_reference_into_a_list_of_mappings() -> None:
    document = {
        "servers": [
            {"name": "alpha", "fqdn": "{{ servers[0].name }}.example.org"},
            {"name": "beta", "peer": "{{ servers[0].fqdn }}"},
        ]
    }
    assert load_dict(document)["servers"][1]["peer"] == "alpha.example.org"


def test_a_mapping_method_in_the_same_mapping_is_a_cycle() -> None:
    document = {"a": {"items": 1, "other": 2, "total": "{{ a.items() | list | length }}"}}
    with pytest.raises(CircularReferenceError):
        load_dict(document)


def test_a_mapping_method_applies_to_the_complete_mapping() -> None:
    document = {"a": {"x": 1, "y": "{{ b.y }}"}, "b": {"y": 2}, "c": "{{ a.keys() | list }}"}
    assert load_dict(document)["c"] == ["x", "y"]


def test_a_list_method_applies_to_the_complete_list() -> None:
    document = {"a": ["x", "{{ b }}"], "b": "y", "c": "{{ a.index('y') }}"}
    assert load_dict(document)["c"] == 1


def test_a_computed_key_depends_on_the_whole_root() -> None:
    document = {"a": {"k": "x", "x": 1, "y": "{{ a[a.k] }}"}}
    with pytest.raises(CircularReferenceError):
        load_dict(document)


def test_a_computed_key_in_another_root_is_resolved() -> None:
    document = {"a": {"x": 1, "y": 2}, "k": "y", "b": "{{ a[k] }}"}
    assert load_dict(document)["b"] == 2


def test_iterating_a_root_depends_on_the_whole_root() -> None:
    document = {"a": {"x": 1, "total": "{% for v in a.values() %}{{ v }}{% endfor %}"}}
    with pytest.raises(CircularReferenceError):
        load_dict(document)


def test_a_whole_value_use_wins_over_a_partial_one() -> None:
    document = {
        "a": {"x": 1, "y": "{{ b.x }}"},
        "b": {"x": "{{ a.x }}", "z": 3},
        "c": "{{ b.x }}-{{ b | length }}",
    }
    assert load_dict(document)["c"] == "1-2"


def test_a_missing_key_is_a_missing_reference_not_a_cycle() -> None:
    document = {"a": {"x": 1, "y": "{{ a.absent }}"}}
    with pytest.raises(MissingReferenceError):
        load_dict(document)


def test_a_missing_nested_key_is_a_missing_reference() -> None:
    document = {"a": {"x": {"y": 1}, "z": "{{ a.x.absent.deeper }}"}}
    with pytest.raises(MissingReferenceError):
        load_dict(document)


def test_a_missing_key_can_have_a_default() -> None:
    document = {"a": {"x": 1, "y": "{{ a.absent | default('fallback') }}"}}
    assert load_dict(document)["a"]["y"] == "fallback"


def test_a_missing_list_index_is_a_missing_reference() -> None:
    document = {"a": ["x", "{{ a[5] }}"]}
    with pytest.raises(MissingReferenceError):
        load_dict(document)


def test_a_missing_root_is_still_a_missing_reference() -> None:
    with pytest.raises(MissingReferenceError):
        load_dict({"a": {"x": "{{ nowhere.key }}"}})


def test_the_reported_case_resolves() -> None:
    document = {
        "ipv4": {"network": "192.168.0.0/16"},
        "vlans": {
            "trusted": {
                "id": 10,
                "ipv4": {"subnet": "{{ (ipv4.network.subnets(8) | list)[vlans.trusted.id] }}"},
            },
            "servers": {
                "id": 20,
                "ipv4": {"subnet": "{{ (ipv4.network.subnets(8) | list)[vlans.servers.id] }}"},
            },
        },
    }
    resolved = load_dict(document, types={"$.ipv4.network": IPv4Network})
    assert str(resolved["vlans"]["trusted"]["ipv4"]["subnet"]) == "192.168.10.0/24"
    assert str(resolved["vlans"]["servers"]["ipv4"]["subnet"]) == "192.168.20.0/24"


def test_resolved_mappings_use_the_requested_mapping_class() -> None:
    document = {"a": {"x": 1, "y": "{{ a.x }}"}}
    resolved = load_dict(document, mapping_cls=OrderedDict)
    assert isinstance(resolved["a"], OrderedDict)
    assert resolved["a"]["y"] == 1
