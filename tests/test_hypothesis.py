from hypothesis import given
from hypothesis import strategies as st

from traceforge.chaos.faults import choose_fault
from traceforge.chaos.profiles import PROFILES
from traceforge.collector.store import build_span_tree


@given(
    seed=st.integers(min_value=0, max_value=10_000),
    attempt=st.integers(min_value=1, max_value=8),
    profile=st.sampled_from(sorted(PROFILES)),
)
def test_fault_choice_is_deterministic(seed: int, attempt: int, profile: str) -> None:
    first = choose_fault(PROFILES[profile], seed, "ORD-1001", attempt)
    second = choose_fault(PROFILES[profile], seed, "ORD-1001", attempt)
    assert first == second


@given(st.lists(st.integers(min_value=1, max_value=20), min_size=1, max_size=12, unique=True))
def test_span_tree_keeps_every_span(ids: list[int]) -> None:
    spans = []
    for index, span_id in enumerate(ids):
        parent = None if index == 0 else str(ids[0])
        spans.append({"span_id": str(span_id), "parent_span_id": parent, "children": []})
    tree = build_span_tree(spans)
    seen: set[str] = set()

    def walk(nodes: list[dict]) -> None:
        for node in nodes:
            seen.add(node["span_id"])
            walk(node["children"])

    walk(tree)
    assert seen == {str(span_id) for span_id in ids}
