from sources import JsonFileSource

for name, typ, path in [
    ("grants", "grant", "grants.json"),
    ("accelerators", "accelerator", "accelerators.json"),
    ("loans", "loan", "loans.json"),
]:
    src = JsonFileSource(name, typ, path)
    items = src.fetch()
    print(f"{name}: {len(items)} item(s)")
    for it in items:
        print(f"  [{it['type']}] {it['title'][:50]} — closing {it['closing']} ({it['days_left']} days)")
