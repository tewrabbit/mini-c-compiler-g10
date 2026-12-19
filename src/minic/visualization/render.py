"""把抽象语法树布局并渲染为可离线查看的 SVG。"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from minic.common import AST

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
CHAR_WIDTH = 8.4
NODE_HEIGHT = 30.0
NODE_PADDING_X = 10.0
SIBLING_GAP = 16.0
LEVEL_GAP = 36.0
MARGIN = 20.0

ET.register_namespace("", SVG_NAMESPACE)


@dataclass
class _Box:
    kind: str
    label: str
    children: list[_Box] = field(default_factory=list)
    index: int = 0
    width: float = 0.0
    box_width: float = 0.0
    x: float = 0.0
    y: float = 0.0


def _label(node: AST) -> str:
    value = node.get("value")
    if value is None or value == "":
        return node["kind"]
    return f"{node['kind']} {value}"


def _box_width(label: str) -> float:
    return len(label) * CHAR_WIDTH + 2 * NODE_PADDING_X


def _new_box(node: AST) -> _Box:
    label = _label(node)
    return _Box(kind=node["kind"], label=label, box_width=_box_width(label))


def _build_box(node: AST) -> _Box:
    """用显式栈按后序计算子树宽度，避免深树触发递归上限。"""

    root = _new_box(node)
    stack: list[tuple[AST, _Box, int]] = [(node, root, 0)]
    while stack:
        current, box, child_index = stack[-1]
        children = current["children"]
        if child_index < len(children):
            child = children[child_index]
            stack[-1] = (current, box, child_index + 1)
            child_box = _new_box(child)
            box.children.append(child_box)
            stack.append((child, child_box, 0))
        else:
            children_width = sum(child.width for child in box.children)
            children_width += SIBLING_GAP * max(len(box.children) - 1, 0)
            box.width = max(box.box_width, children_width)
            stack.pop()
    return root


def _place(root: _Box) -> list[_Box]:
    """按先序分配节点编号与坐标，同样使用显式栈。"""

    ordered: list[_Box] = []
    stack: list[tuple[_Box, float, int]] = [(root, MARGIN, 0)]
    while stack:
        box, left, depth = stack.pop()
        box.index = len(ordered)
        ordered.append(box)
        box.x = left + (box.width - box.box_width) / 2
        box.y = MARGIN + depth * (NODE_HEIGHT + LEVEL_GAP)
        if not box.children:
            continue
        children_width = sum(child.width for child in box.children)
        children_width += SIBLING_GAP * (len(box.children) - 1)
        cursor = left + (box.width - children_width) / 2
        pending: list[tuple[_Box, float, int]] = []
        for child in box.children:
            pending.append((child, cursor, depth + 1))
            cursor += child.width + SIBLING_GAP
        stack.extend(reversed(pending))
    return ordered


def _number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _element(tag: str, attributes: dict[str, str] | None = None) -> ET.Element:
    return ET.Element(f"{{{SVG_NAMESPACE}}}{tag}", attributes or {})


def _sub_element(
    parent: ET.Element, tag: str, attributes: dict[str, str] | None = None
) -> ET.Element:
    return ET.SubElement(parent, f"{{{SVG_NAMESPACE}}}{tag}", attributes or {})


def render_svg(root: AST) -> str:
    """渲染 `root`，节点标识按先序出现位置分配，每次出现互不相同。"""

    root_box = _build_box(root)
    ordered = _place(root_box)
    lowest_row = max(box.y for box in ordered)
    width = math.ceil(root_box.width + 2 * MARGIN)
    height = math.ceil(lowest_row + NODE_HEIGHT + MARGIN)

    svg = _element(
        "svg",
        {
            "width": str(width),
            "height": str(height),
            "viewBox": f"0 0 {width} {height}",
            "role": "img",
        },
    )
    _sub_element(svg, "title").text = "mini-C AST"
    style = _sub_element(svg, "style")
    style.text = (
        ".edge{fill:none;stroke:#8aa0b2;stroke-width:1.5}"
        ".node rect{fill:#eef3f8;stroke:#8aa0b2;stroke-width:1.2}"
        ".node text{font-family:Consolas,'Liberation Mono',monospace;font-size:14px;fill:#18344a}"
    )

    edges = _sub_element(svg, "g", {"class": "edges"})
    for parent in ordered:
        for child in parent.children:
            start_x = parent.x + parent.box_width / 2
            start_y = parent.y + NODE_HEIGHT
            end_x = child.x + child.box_width / 2
            end_y = child.y
            middle_y = (start_y + end_y) / 2
            path = (
                f"M {_number(start_x)} {_number(start_y)} "
                f"C {_number(start_x)} {_number(middle_y)} "
                f"{_number(end_x)} {_number(middle_y)} {_number(end_x)} {_number(end_y)}"
            )
            _sub_element(
                edges,
                "path",
                {
                    "class": "edge",
                    "data-from": str(parent.index),
                    "data-to": str(child.index),
                    "d": path,
                },
            )

    nodes = _sub_element(svg, "g", {"class": "nodes"})
    for box in ordered:
        group = _sub_element(
            nodes,
            "g",
            {
                "class": "node",
                "data-node": str(box.index),
                "data-kind": box.kind,
                "data-label": box.label,
            },
        )
        _sub_element(
            group,
            "rect",
            {
                "x": _number(box.x),
                "y": _number(box.y),
                "width": _number(box.box_width),
                "height": _number(NODE_HEIGHT),
                "rx": "6",
            },
        )
        text = _sub_element(
            group,
            "text",
            {
                "x": _number(box.x + box.box_width / 2),
                "y": _number(box.y + NODE_HEIGHT / 2),
                "text-anchor": "middle",
                "dominant-baseline": "central",
            },
        )
        text.text = box.label

    ET.indent(svg, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        svg, encoding="unicode"
    ) + "\n"
