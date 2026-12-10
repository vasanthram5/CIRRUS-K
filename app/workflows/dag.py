from collections import defaultdict, deque
from collections.abc import Iterable


class DAGError(ValueError):
    pass


def validate_dag(nodes: Iterable[str], edges: Iterable[tuple[str, str]]) -> list[str]:
    """Validate (task, dependency) edges and return a dependency-first topological order."""
    node_set = set(nodes)
    outgoing: dict[str, list[str]] = defaultdict(list)
    indegree = {node: 0 for node in node_set}
    for task, dependency in edges:
        if task not in node_set or dependency not in node_set:
            raise DAGError("Dependency references an unknown task")
        if task == dependency:
            raise DAGError("A task cannot depend on itself")
        outgoing[dependency].append(task)
        indegree[task] += 1
    ready = deque(sorted(node for node, degree in indegree.items() if degree == 0))
    order: list[str] = []
    while ready:
        node = ready.popleft()
        order.append(node)
        for dependent in outgoing[node]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)
    if len(order) != len(node_set):
        raise DAGError("Workflow dependencies contain a cycle")
    return order
