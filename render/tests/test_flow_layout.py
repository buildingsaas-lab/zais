"""Laying out a flowchart: columns by path length, loops under the row."""

from graph.schemas import FlowEdge
from render.flow_layout import BOTTOM, LEFT, RIGHT, SIDE, TOP, NodeBox, layout_flow, ranks


def edge(source: int, target: int, label: str = "") -> FlowEdge:
    return FlowEdge(source=source, target=target, label=label)


def test_a_node_sits_one_column_past_the_furthest_node_leading_to_it() -> None:
    assert ranks(4, [edge(1, 2), edge(2, 4), edge(1, 3), edge(3, 4)]) == [0, 1, 1, 2]


def test_nodes_fit_the_frame_and_branches_stack() -> None:
    boxes, _ = layout_flow(["Start", "Left", "Right", "End"], [edge(1, 2), edge(1, 3), edge(2, 4)])

    for box in boxes:
        assert box.x - box.width / 2 >= LEFT and box.x + box.width / 2 <= RIGHT
        assert box.y - box.height / 2 >= TOP and box.y + box.height / 2 <= BOTTOM
    assert boxes[1].x == boxes[2].x and boxes[1].y < boxes[2].y


def test_a_loop_back_curves_under_the_nodes_and_points_up() -> None:
    boxes, arrows = layout_flow(["Draft", "Review"], [edge(1, 2), edge(2, 1, "reject")])

    forward, loop = arrows
    assert forward.tip == "right" and forward.tip_x == boxes[1].x - boxes[1].width / 2
    assert loop.tip == "up" and loop.label == "reject"
    assert loop.label_y > max(box.y + box.height / 2 for box in boxes)


def test_arrows_to_missing_nodes_or_to_themselves_are_dropped() -> None:
    _, arrows = layout_flow(["Only", "Two"], [edge(1, 2), edge(2, 2), edge(2, 5)])

    assert [(a.source, a.target) for a in arrows] == [(0, 1)]


def test_a_long_flow_wraps_onto_a_second_row_with_wide_nodes() -> None:
    labels = [f"Step {n}" for n in range(1, 7)]
    chain = [edge(n, n + 1) for n in range(1, 6)]

    boxes, arrows = layout_flow(labels, chain)

    assert len({box.y for box in boxes}) == 2
    assert boxes[0].y == boxes[2].y < boxes[3].y == boxes[5].y
    assert boxes[3].x == boxes[0].x, "the second row starts under the first"
    assert all(box.width >= 300 for box in boxes)
    assert [arrow.tip for arrow in arrows] == ["right", "right", "down", "right", "right"]


# Claude's plan for "Approve LLM decisions": a branch and a loop on a flow that wraps.
REVIEW = ["Suggest", "Pause", "Check", "Resume", "Proceed", "Reject"]
REVIEW_EDGES = [edge(1, 2), edge(2, 3), edge(3, 4), edge(4, 5), edge(4, 6), edge(6, 1, "retry")]


def apart(a: NodeBox, b: NodeBox) -> bool:
    return abs(a.y - b.y) >= a.height + 20 or abs(a.x - b.x) >= a.width + 20


def test_a_branch_on_a_wrapped_flow_keeps_its_nodes_apart() -> None:
    boxes, _ = layout_flow(REVIEW, REVIEW_EDGES)

    assert boxes[4].x == boxes[5].x and boxes[4].y < boxes[5].y, "the branch stacks"
    for n, a in enumerate(boxes):
        assert a.y - a.height / 2 >= TOP and a.y + a.height / 2 <= BOTTOM
        assert all(apart(a, b) for b in boxes[n + 1 :])


def test_a_loop_back_to_the_first_row_goes_round_the_left() -> None:
    boxes, arrows = layout_flow(REVIEW, REVIEW_EDGES)

    retry = next(arrow for arrow in arrows if arrow.label == "retry")
    assert retry.loop and f"L {SIDE}" in retry.path
    assert retry.tip == "right", "into the start of the first row, from its left"
    assert (retry.tip_x, retry.tip_y) == (boxes[0].x - boxes[0].width / 2, boxes[0].y)
    assert retry.label_y > max(box.y + box.height / 2 for box in boxes)


def test_a_loop_back_to_the_middle_of_the_first_row_comes_up_from_the_gap() -> None:
    labels = [f"Step {n}" for n in range(1, 7)]
    boxes, arrows = layout_flow(labels, [edge(n, n + 1) for n in range(1, 6)] + [edge(6, 2)])

    loop = arrows[-1]
    assert loop.loop and loop.tip == "up"
    assert (loop.tip_x, loop.tip_y) == (boxes[1].x, boxes[1].y + boxes[1].height / 2)
    gap = (boxes[1].y + boxes[1].height / 2 + boxes[4].y - boxes[4].height / 2) / 2
    assert f"Q {SIDE} {gap:.0f}" in loop.path, "it climbs the left side to the gap between rows"
