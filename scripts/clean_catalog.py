import os
import json

catalog_path = os.path.join(os.path.dirname(__file__), "..", "data", "shl_product_catalog.json")

with open(catalog_path, "r", encoding="utf-8") as f:
    data = json.load(f)

before = len(data)
removed = [item["name"] for item in data if item["name"].strip().endswith("Solution")]
data = [item for item in data if not item["name"].strip().endswith("Solution")]

print(f"Removed {len(removed)} out-of-scope Job Solution items:")
for name in removed:
    print(f"  - {name}")
print(f"{before} -> {len(data)} items remain")

with open(catalog_path, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)