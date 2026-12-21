def save(store, row):
    name = row["name"].strip()
    if not name:
        raise ValueError("name required")
    store.insert(name)
