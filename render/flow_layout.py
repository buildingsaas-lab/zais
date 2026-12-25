"""Where a flowchart's nodes and arrows go: columns left to right, in the order things happen.

An arrow to a later node moves right; nodes that share a column (a branch) stack, and each row is
as tall as its tallest stack. An arrow back to an earlier node (a loop, like "resume") curves
underneath. A flow longer than 4 steps wraps onto a second row, so its nodes stay wide enough to
read: the arrow from the end of the first row runs through the gap between the rows into the start
of the second, and a loop back to the first row goes round the left of the nodes.
"""

import math
from dataclasses import dataclass
from typing import Literal

from graph.schemas import FlowEdge

# The area between the headline and the captions, on a 1920×1080 frame.
LEFT, TOP, RIGHT, BOTTOM = 170, 300, 1750, 790
NODE_HEIGHT = 112
SLOT = NODE_HEIGHT + 24  # the least height a stacked node gets, so a branch's nodes never touch
MAX_NODE_WIDTH = 360
COLUMN_GAP = 170  # room for an arrow and its label
LOOP_DROP = 110  # how far below the nodes a loop arrow dips
ROW_COLUMNS = 4  # more columns than this wrap onto a second row
SIDE = LEFT - 64  # where a loop back to an earlier row climbs, left of every node
CORNER = 24  # the radius of a routed arrow's corners

Tip = Literal["right", "up", "down"]  # which way an arrow's head points


@dataclass(frozen=True)
class NodeBox:
    label: str
    x: float  # centre
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Arrow:
    source: int  # node index, 0 for the first
    target: int
    path: str  # SVG path data
    tip_x: float
    tip_y: float
    tip: Tip  # forward arrows point right, row wraps down into a node, loops up (or right)
    label: str
    label_x: float
    label_y: float

    @property
    def loop(self) -> bool:
        """Back to an earlier node, like "retry"."""
        return self.target < self.source


@dataclass(frozen=True)
class Rows:
    """Where each node sits among the rows, and the space between the rows."""

    row: list[int]  # each node's row, 0 for the first
    column: list[int]  # each node's column within its row
    gaps: list[float]  # the middle of the gap under each row but the last
    bottoms: list[float]  # the lowest node edge on each row


def ranks(count: int, edges: list[FlowEdge]) -> list[int]:
    """Each node's column: one past the furthest node that leads to it."""
    rank = [0] * count
    forward = [(e.source - 1, e.target - 1) for e in edges if e.source < e.target <= count]
    for _ in range(count):
        for source, target in forward:
            rank[target] = max(rank[target], rank[source] + 1)
    return rank


def layout_flow(labels: list[str], edges: list[FlowEdge]) -> tuple[list[NodeBox], list[Arrow]]:
    count = len(labels)
    rank = ranks(count, edges)
    if not any(rank):  # no arrows forward: the nodes sit in one row
        rank = list(range(count))
    columns = max(rank) + 1
    per_row = columns if columns <= ROW_COLUMNS else math.ceil(columns / 2)
    stacks = [[i for i in range(count) if rank[i] == column] for column in range(columns)]
    tallest = [
        max(len(stack) for stack in stacks[start : start + per_row])
        for start in range(0, columns, per_row)
    ]
    spare = (BOTTOM - TOP - SLOT * sum(tallest)) / len(tallest)
    bands = [SLOT * stack + spare for stack in tallest]  # the height each row has
    width = min(MAX_NODE_WIDTH, (RIGHT - LEFT - COLUMN_GAP * (per_row - 1)) / per_row)
    step = (RIGHT - LEFT - width) / max(per_row - 1, 1)
    boxes = []
    for index, label in enumerate(labels):
        row, column = divmod(rank[index], per_row)
        stack = stacks[rank[index]]
        spacing = max(SLOT, bands[row] / (len(stack) + 1))
        middle = TOP + sum(bands[:row]) + bands[row] / 2
        x = LEFT + width / 2 + column * step if per_row > 1 else (LEFT + RIGHT) / 2
        y = middle + spacing * (stack.index(index) - (len(stack) - 1) / 2)
        boxes.append(NodeBox(label=label, x=x, y=y, width=width, height=NODE_HEIGHT))
    rows = _rows(boxes, [r // per_row for r in rank], [r % per_row for r in rank])
    arrows = [
        _arrow(boxes, rows, edge.source - 1, edge.target - 1, edge.label)
        for edge in edges
        if edge.source != edge.target and max(edge.source, edge.target) <= count
    ]
    return boxes, arrows


def _rows(boxes: list[NodeBox], row: list[int], column: list[int]) -> Rows:
    on_row = [
        [box for box, r in zip(boxes, row, strict=True) if r == n] for n in range(max(row) + 1)
    ]
    tops = [min(box.y - box.height / 2 for box in line) for line in on_row]
    bottoms = [max(box.y + box.height / 2 for box in line) for line in on_row]
    gaps = [(bottom + top) / 2 for bottom, top in zip(bottoms, tops[1:], strict=False)]
    return Rows(row=row, column=column, gaps=gaps, bottoms=bottoms)


def _arrow(boxes: list[NodeBox], rows: Rows, source: int, target: int, label: str) -> Arrow:
    a, b = boxes[source], boxes[target]
    if rows.row[target] > rows.row[source]:  # onto the next row: through the gap between them
        x1, y1, x2, y2 = a.x, a.y + a.height / 2, b.x, b.y - b.height / 2
        gap = rows.gaps[rows.row[source]]
        path = _curve(x1, y1, x1, gap, x2, gap, x2, y2)
        label_y = (y1 + 6 * gap + y2) / 8  # on the curve, at its middle
        return Arrow(source, target, path, x2, y2, "down", label, (x1 + x2) / 2, label_y)
    if rows.row[target] < rows.row[source]:
        return _loop_up(a, b, rows, source, target, label)
    if b.x > a.x:  # forward: right edge of one node to the left edge of the next
        x1, y1, x2, y2 = a.x + a.width / 2, a.y, b.x - b.width / 2, b.y
        middle = (x1 + x2) / 2
        path = _curve(x1, y1, middle, y1, middle, y2, x2, y2)
        # A branch down has its label under its end, clear of the arrows it splits from.
        label_y = y2 + 34 if y2 > y1 else y2 - 34
        return Arrow(source, target, path, x2, y2, "right", label, middle, label_y)
    # A loop back: bottom of one node, under the row, up into the bottom of the other.
    x1, y1 = a.x, a.y + a.height / 2
    x2, y2 = b.x, b.y + b.height / 2
    low = max(y1, y2) + LOOP_DROP
    path = _curve(x1, y1, x1, low, x2, low, x2, y2)
    return Arrow(source, target, path, x2, y2, "up", label, (x1 + x2) / 2, low + 4)


def _loop_up(a: NodeBox, b: NodeBox, rows: Rows, source: int, target: int, label: str) -> Arrow:
    """A loop back to an earlier row: down under its own row, up the left of every node, then
    into the target: from the left if it starts its row, else from the gap beneath it."""
    x1, y1 = a.x, a.y + a.height / 2
    low = rows.bottoms[rows.row[source]] + 40
    route = [(x1, y1), (x1, low), (SIDE, low)]
    tip: Tip
    if rows.column[target] == 0:
        x2, y2, tip = b.x - b.width / 2, b.y, "right"
        route += [(SIDE, y2), (x2, y2)]
    else:
        x2, y2, tip = b.x, b.y + b.height / 2, "up"
        gap = rows.gaps[rows.row[target]]
        route += [(SIDE, gap), (x2, gap), (x2, y2)]
    return Arrow(source, target, _rounded(route), x2, y2, tip, label, (x1 + SIDE) / 2, low)


def _curve(*points: float) -> str:
    """SVG path data for one cubic curve: start, two control points, end."""
    x1, y1, cx1, cy1, cx2, cy2, x2, y2 = (f"{value:.0f}" for value in points)
    return f"M {x1} {y1} C {cx1} {cy1}, {cx2} {cy2}, {x2} {y2}"


def _rounded(points: list[tuple[float, float]]) -> str:
    """SVG path data for straight runs through `points`, with rounded corners."""
    (x, y), *_ = points
    parts = [f"M {x:.0f} {y:.0f}"]
    for before, corner, after in zip(points, points[1:], points[2:], strict=False):
        start, end = _toward(corner, before), _toward(corner, after)
        parts.append(
            f"L {start[0]:.0f} {start[1]:.0f} "
            f"Q {corner[0]:.0f} {corner[1]:.0f}, {end[0]:.0f} {end[1]:.0f}"
        )
    x, y = points[-1]
    parts.append(f"L {x:.0f} {y:.0f}")
    return " ".join(parts)


def _toward(corner: tuple[float, float], other: tuple[float, float]) -> tuple[float, float]:
    """The point a corner's rounding starts at: CORNER from the corner toward `other` (or half
    way, on a short run)."""
    dx, dy = other[0] - corner[0], other[1] - corner[1]
    length = math.hypot(dx, dy) or 1
    reach = min(CORNER, length / 2)
    return corner[0] + dx / length * reach, corner[1] + dy / length * reach
