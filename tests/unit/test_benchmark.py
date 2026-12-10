from benchmarks.run import simulate


def test_benchmark_is_deterministic_for_fixed_seed():
    first = simulate("cars", candidate_count=5, seed=7)
    second = simulate("cars", candidate_count=5, seed=7)
    assert first == second
    assert first["task_count"] == 25
    assert first["makespan_seconds"] > 0
