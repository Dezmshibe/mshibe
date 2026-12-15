import json
from sources import JsonFileSource

for name, typ, path in [
    ("grants", "grant", "grants.json"),
    ("accelerators", "accelerator", "accelerators.json"),
    ("loans", "loan", "loans.json"),
]:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    src = JsonFileSource(name, typ, path)
    loaded = src.fetch()
    print(f"{name}: raw={len(raw)} loaded={len(loaded)}")
