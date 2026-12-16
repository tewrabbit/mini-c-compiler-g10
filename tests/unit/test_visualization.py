"""核对 AST 的 SVG 渲染结果。"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from minic.common import AST
from minic.visualization import render_svg

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
SVG = "{http://www.w3.org/2000/svg}"


def make_node(
    kind: str,
    value: str | None = None,
    children: list[AST] | None = None,
    at: int = 0,
) -> AST:
    return AST(kind=kind, value=value, at=at, children=list(children or []))


def label_of(node: AST) -> str:
    value = node["value"]
    if value is None or value == "":
        return node["kind"]
    return f"{node['kind']} {value}"


def expected_structure(node: AST) -> dict[str, Any]:
    return {
        "kind": node["kind"],
        "label": label_of(node),
        "children": [expected_structure(child) for child in node["children"]],
    }


def parse(svg_text: str) -> tuple[ET.Element, dict[str, ET.Element], list[ET.Element]]:
    svg = ET.fromstring(svg_text)
    nodes = {
        element.attrib["data-node"]: element
        for element in svg.iter()
        if "data-node" in element.attrib
    }
    edges = [element for element in svg.iter() if "data-from" in element.attrib]
    return svg, nodes, edges


def rebuild(svg_text: str) -> tuple[ET.Element, dict[str, ET.Element], list[ET.Element], dict[str, Any]]:
    svg, nodes, edges = parse(svg_text)
    assert len(nodes) == sum(1 for element in svg.iter() if "data-node" in element.attrib)
    assert all(edge.attrib["data-to"] in nodes for edge in edges)
    children: dict[str, list[str]] = {}
    for edge in edges:
        children.setdefault(edge.attrib["data-from"], []).append(edge.attrib["data-to"])
    targets = {edge.attrib["data-to"] for edge in edges}
    roots = [node_id for node_id in nodes if node_id not in targets]
    assert len(roots) == 1

    def build(node_id: str) -> dict[str, Any]:
        element = nodes[node_id]
        return {
            "kind": element.attrib["data-kind"],
            "label": element.attrib["data-label"],
            "children": [build(child) for child in children.get(node_id, [])],
        }

    return svg, nodes, edges, build(roots[0])


def test_smoke_ast_has_nine_nodes_and_eight_edges() -> None:
    tree = json.loads((FIXTURES / "smoke" / "ast.json").read_text(encoding="utf-8"))
    _, nodes, edges, structure = rebuild(render_svg(tree))

    assert len(nodes) == 9
    assert len(edges) == 8
    assert structure == expected_structure(tree)
    top_level = structure["children"]
    assert [child["kind"] for child in top_level] == ["VarDecl", "Write"]
    plus = top_level[0]["children"][0]
    assert plus["label"] == "Binary +"
    assert plus["children"][1]["label"] == "Binary *"


def test_same_value_nodes_keep_distinct_identifiers() -> None:
    tree = make_node(
        "Program",
        children=[
            make_node(
                "Binary",
                "+",
                [
                    make_node("Identifier", "x"),
                    make_node("Identifier", "x"),
                ],
            )
        ],
    )
    _, nodes, _, structure = rebuild(render_svg(tree))

    identifiers = [
        node_id for node_id, element in nodes.items()
        if element.attrib["data-label"] == "Identifier x"
    ]
    assert len(identifiers) == 2
    assert len(set(identifiers)) == 2
    assert structure == expected_structure(tree)


def test_empty_program_only_draws_the_root() -> None:
    tree = make_node("Program")
    _, nodes, edges, structure = rebuild(render_svg(tree))

    assert len(nodes) == 1
    assert edges == []
    assert structure == expected_structure(tree)


def test_if_without_else_has_only_two_children() -> None:
    condition = make_node("Identifier", "a")
    true_branch = make_node("Write", children=[make_node("Identifier", "b")])
    tree = make_node(
        "Program",
        children=[make_node("If", children=[condition, true_branch])],
    )
    _, _, _, structure = rebuild(render_svg(tree))

    if_node = structure["children"][0]
    assert if_node["kind"] == "If"
    assert len(if_node["children"]) == 2
    assert if_node["children"][0]["label"] == "Identifier a"
    assert if_node["children"][1]["kind"] == "Write"


def test_operators_are_escaped_and_parse_as_xml() -> None:
    tree = make_node(
        "Program",
        children=[
            make_node("Binary", "<", [make_node("Number", "1"), make_node("Number", "2")]),
            make_node("Binary", "<=", [make_node("Number", "1"), make_node("Number", "2")]),
        ],
    )
    svg_text = render_svg(tree)
    svg, _, _, structure = rebuild(svg_text)

    assert structure == expected_structure(tree)
    texts = [element.text for element in svg.iter(f"{SVG}text")]
    assert "Binary <" in texts
    assert "Binary <=" in texts


def tree_of_depth(depth: int, prefix: str) -> AST:
    if depth == 0:
        return make_node("Identifier", f"{prefix}_long_identifier_name")
    return make_node(
        "Binary",
        "+",
        [
            tree_of_depth(depth - 1, f"{prefix}L"),
            tree_of_depth(depth - 1, f"{prefix}R"),
        ],
    )


def test_labels_stay_inside_the_canvas_and_siblings_do_not_overlap() -> None:
    tree = tree_of_depth(3, "root")
    svg, nodes, edges, structure = rebuild(render_svg(tree))

    assert structure == expected_structure(tree)
    width = float(svg.attrib["width"])
    height = float(svg.attrib["height"])
    rectangles: dict[str, tuple[float, float, float, float]] = {}
    for node_id, element in nodes.items():
        rectangle = element.find(f"{SVG}rect")
        assert rectangle is not None
        x = float(rectangle.attrib["x"])
        y = float(rectangle.attrib["y"])
        node_width = float(rectangle.attrib["width"])
        node_height = float(rectangle.attrib["height"])
        assert 0 <= x and x + node_width <= width
        assert 0 <= y and y + node_height <= height
        rectangles[node_id] = (x, y, node_width, node_height)

    rows: dict[float, list[tuple[float, float]]] = {}
    for x, y, node_width, _ in rectangles.values():
        rows.setdefault(y, []).append((x, node_width))
    for intervals in rows.values():
        intervals.sort()
        for (left, left_width), (right, _) in zip(intervals, intervals[1:]):
            assert left + left_width <= right

    children: dict[str, list[str]] = {}
    for edge in edges:
        children.setdefault(edge.attrib["data-from"], []).append(edge.attrib["data-to"])
    for child_ids in children.values():
        centers = [rectangles[child_id][0] + rectangles[child_id][2] / 2 for child_id in child_ids]
        assert centers == sorted(centers)
        assert len(centers) == len(set(centers))


def test_deep_tree_is_rendered_without_recursion_error() -> None:
    children: list[AST] = []
    for index in reversed(range(600)):
        children = [make_node("Block", children=children, at=index)]
    tree = make_node("Program", children=children)

    _, nodes, edges = parse(render_svg(tree))

    assert len(nodes) == 601
    assert len(edges) == 600
    assert all(edge.attrib["data-to"] in nodes for edge in edges)
    children_by_parent: dict[str, list[str]] = {}
    for edge in edges:
        children_by_parent.setdefault(edge.attrib["data-from"], []).append(
            edge.attrib["data-to"]
        )
    assert len(children_by_parent) == 600
    assert all(len(child_ids) == 1 for child_ids in children_by_parent.values())
