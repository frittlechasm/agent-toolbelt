def export(orders, customers):
    rows = []
    for order, customer in orders:
        name = next((name for key, name in customers if key == customer), "Unknown")
        rows.append((order, name))
    return rows
