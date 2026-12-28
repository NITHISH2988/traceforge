from traceforge.eval.stats import bootstrap_percentile_ci, wilson_interval


def test_wilson_interval_bounds():
    interval = wilson_interval(50, 100)
    assert 0.0 <= interval["low"] < 0.5 < interval["high"] <= 1.0


def test_bootstrap_p95_ci():
    values = [float(n) for n in range(1, 101)]
    ci = bootstrap_percentile_ci(values, 0.95, draws=200, seed=1)
    assert ci["low"] <= ci["point"] <= ci["high"]
