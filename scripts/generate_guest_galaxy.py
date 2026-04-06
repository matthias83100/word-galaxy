from vocab_app.models import Word, Meaning
from vocab_app import services
import json
import os
import numpy as np

def generate():
    output_path = os.path.join('vocab_app', 'static', 'vocab_app', 'data', 'guest_galaxy.json')
    
    if not os.path.exists(output_path):
        print(f"Error: {output_path} does not exist. Cannot use existing data.")
        return

    print(f"Loading existing data from {output_path}...")
    with open(output_path, 'r', encoding='utf-8') as f:
        guest_data = json.load(f)

    if not guest_data:
        print("Error: guest_galaxy.json is empty.")
        return

    word_texts = [item['word']['thai'] for item in guest_data]
    print(f"Fetching vectors for {len(word_texts)} words...")
    
    vectors = []
    valid_indices = []
    
    for i, thai in enumerate(word_texts):
        # We need to find the Word object to get the vector
        word_obj = Word.objects.filter(thai=thai).first()
        if word_obj:
            vec = services.get_word_vector(word_obj)
            if vec is not None:
                vectors.append(vec)
                valid_indices.append(i)
        else:
            # Fallback to embedding direct if word not in DB
            vec = services.get_thai_embedding(thai)
            if vec is not None:
                vectors.append(vec)
                valid_indices.append(i)

    if not vectors:
        print("No vectors found!")
        return
        
    print(f"Computing coordinates for {len(vectors)} words...")
    coords = services.get_optimized_3d_coordinates(vectors)
    
    print("Computing clusters...")
    valid_word_texts = [word_texts[i] for i in valid_indices]
    word_to_cluster, cluster_labels = services.auto_clustering(valid_word_texts, vectors, num_clusters=7)
    
    # Update current guest_data
    for idx_in_valid, original_idx in enumerate(valid_indices):
        item = guest_data[original_idx]
        thai = item['word']['thai']
        
        item['x'] = float(coords[idx_in_valid][0])
        item['y'] = float(coords[idx_in_valid][1])
        item['z'] = float(coords[idx_in_valid][2])
        
        cid = word_to_cluster.get(thai, 1)
        item['cluster_id'] = cid
        item['cluster_label'] = cluster_labels.get(cid, f"Cluster {cid}")

    print(f"Writing updated data back to {output_path}...")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(guest_data, f, ensure_ascii=False, indent=2)
        
    print(f"Successfully updated {len(valid_indices)} words in {output_path}")

if __name__ == "__main__":
    generate()
