import pytest

from app.workflows.dag import DAGError, validate_dag


def test_dag_returns_dependency_first_order():
    order = validate_dag(["a", "b", "c"], [("b", "a"), ("c", "b")])
    assert order.index("a") < order.index("b") < order.index("c")


@pytest.mark.parametrize(
    "edges",
    [[("a", "a")], [("a", "missing")], [("a", "b"), ("b", "a")]],
)
def test_dag_rejects_invalid_edges_and_cycles(edges):
    with pytest.raises(DAGError):
        validate_dag(["a", "b"], edges)
