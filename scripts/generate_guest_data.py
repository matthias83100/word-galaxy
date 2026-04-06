"""
Generate guest_galaxy.json from guest_data_rich.jsonl.
Applies UMAP 3D projection + hierarchical clustering.

Usage:
    python scripts/generate_guest_data.py
"""
import json
import os
import sys
import numpy as np

# Paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSONL_PATH = os.path.join(BASE_DIR, 'guest_data_rich.jsonl')
OUTPUT_PATH = os.path.join(BASE_DIR, 'vocab_app', 'static', 'vocab_app', 'data', 'guest_galaxy.json')


def load_jsonl(path):
    """Load all lines from a JSONL file."""
    entries = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def compute_umap_3d(vectors):
    """Compute 3D UMAP coordinates from high-dim vectors."""
    import umap
    reducer = umap.UMAP(
        n_neighbors=15,
        n_components=3,
        min_dist=0.1,
        metric='cosine',
        random_state=42
    )
    embeddings = reducer.fit_transform(vectors)
    # Normalize: center then unit-norm
    centered = embeddings - np.mean(embeddings, axis=0)
    norms = np.linalg.norm(centered, axis=1, keepdims=True)
    normalized = centered / np.where(norms == 0, 1, norms)
    return normalized


def compute_clusters(vectors, n_words):
    """Hierarchical clustering, max 11 clusters."""
    from scipy.cluster.hierarchy import linkage, fcluster
    n_clusters = min(11, n_words)
    Z = linkage(vectors, method='ward')
    cluster_ids = fcluster(Z, t=n_clusters, criterion='maxclust')

    # Generate labels
    labels = {}
    for i in range(1, n_clusters + 1):
        labels[i] = f"Cluster {i}"

    return {i: int(cid) for i, cid in enumerate(cluster_ids)}, labels


def normalize_infos(raw_infos):
    """Normalize info entries to consistent format."""
    normalized = []
    for info in raw_infos:
        entry = {
            "meaning_french": info.get('meaning_french', info.get('meanings_french', '')),
            "word_type": info.get('word_type', 'Autres'),
            "components": info.get('components', []),
            "example_french": info.get('example_french', ''),
            "example_thai": info.get('example_thai', ''),
            "tokenized_thai": info.get('tokenized_thai', []),
            "romanized_thai": info.get('romanized_thai', []),
        }
        normalized.append(entry)
    return normalized


def main():
    print(f"Loading JSONL from {JSONL_PATH}...")
    entries = load_jsonl(JSONL_PATH)
    print(f"Loaded {len(entries)} words.")

    # Extract vectors
    vectors = []
    valid_entries = []
    for entry in entries:
        vec = entry.get('vector', [])
        if len(vec) == 768:
            vectors.append(vec)
            valid_entries.append(entry)
        else:
            print(f"  Skipping '{entry.get('thai', '?')}': vector length {len(vec)}")

    print(f"Valid entries with 768-dim vectors: {len(valid_entries)}")

    vectors_np = np.array(vectors)

    # UMAP
    print("Computing UMAP 3D coordinates...")
    coords = compute_umap_3d(vectors_np)

    # Clustering
    print("Computing clusters...")
    idx_to_cluster, cluster_labels = compute_clusters(vectors_np, len(valid_entries))

    # Build output
    print("Building guest_galaxy.json...")
    output = []
    for i, entry in enumerate(valid_entries):
        infos = normalize_infos(entry.get('infos', []))

        # Determine romanization from entry or from first info's romanized_thai
        romanization = entry.get('romanization', '')
        if not romanization and infos:
            # Try to find romanization from example sentence tokens
            thai_word = entry['thai']
            for info in infos:
                tokens = info.get('tokenized_thai', [])
                roms = info.get('romanized_thai', [])
                for t, r in zip(tokens, roms):
                    if t == thai_word:
                        romanization = r
                        break
                if romanization:
                    break

        cluster_id = idx_to_cluster.get(i, 1)

        word_obj = {
            "id": i + 1,
            "thai": entry['thai'],
            "meanings": infos,
            "romanization": romanization,
        }

        item = {
            "id": i + 1,
            "word": word_obj,
            "x": float(coords[i][0]),
            "y": float(coords[i][1]),
            "z": float(coords[i][2]),
            "cluster_id": cluster_id,
            "cluster_label": cluster_labels.get(cluster_id, "General"),
            "active_meaning_index": 0,
            "flashcard_infos": {
                "romanization": romanization,
                "meanings": infos,
            },
            "is_favorite": False,
            "srs_level": 0,
            "tags": [],
            "add_date": "2026-03-27T10:00:00Z",
            "last_review_date": None,
        }
        output.append(item)

    # Write
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"Written {len(output)} words to {OUTPUT_PATH}")
    print("Done!")


if __name__ == '__main__':
    main()
