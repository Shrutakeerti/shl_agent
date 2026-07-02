import os
import json
import pickle

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

model = SentenceTransformer("all-MiniLM-L6-v2")

catalog_path = os.path.join(os.path.dirname(__file__), "..", "data", "shl_product_catalog.json")

with open(catalog_path, "r", encoding="utf-8") as f:
    data = json.load(f)

texts = []

for item in data:
    text = f"""
    Name: {item.get('name')}
    Description: {item.get('description')}
    Keys: {' '.join(item.get('keys', []))}
    Job Levels: {' '.join(item.get('job_levels', []))}
    Languages: {' '.join(item.get('languages', []))}
    """
    texts.append(text)

embeddings = model.encode(texts, normalize_embeddings=True)  # unit vectors for cosine sim

dimension = embeddings.shape[1]

# IndexFlatIP (inner product) over normalized vectors = cosine similarity.
index = faiss.IndexFlatIP(dimension)
index.add(np.array(embeddings).astype("float32"))

output_dir = os.path.join(os.path.dirname(__file__), "..", "embeddings")
os.makedirs(output_dir, exist_ok=True)

faiss.write_index(index, os.path.join(output_dir, "faiss.index"))

with open(os.path.join(output_dir, "metadata.pkl"), "wb") as f:
    pickle.dump(data, f)

print(f"FAISS INDEX BUILT — {len(data)} items indexed")