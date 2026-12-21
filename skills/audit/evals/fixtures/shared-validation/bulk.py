from catalog import save


def import_rows(store, rows):
    for row in rows:
        save(store, row)
