"""Run with python3 -B benchmark.py. Each export receives a fresh, ordered customer snapshot."""

from time import perf_counter

from export import export

orders = [(i, i % 1001) for i in range(10_000)]
for run in range(3):
    customers = [(key, f"{run}-{key}") for key in range(1000)]
    customers.append((42, "older name"))
    expected = [(order, f"{run}-{key}" if key < 1000 else "Unknown") for order, key in orders]

    start = perf_counter()
    rows = export(orders, customers)
    elapsed = (perf_counter() - start) * 1000

    errors = sum(actual != want for actual, want in zip(rows, expected))
    print(f"{elapsed:.2f} ms, {len(rows)} rows, {errors} mismatches")
    assert rows == expected
