import json
import os
import numpy as np
import pandas as pd
import umap
import joblib
import requests
import urllib.parse
from sklearn.metrics.pairwise import cosine_similarity
from google import genai
from google.genai import types
from pydantic import BaseModel
from typing import List, Optional, Any
from scipy.spatial.distance import cosine
from scipy.cluster.hierarchy import linkage, fcluster
from django.utils import timezone
from vocab_app.models import Word, UserWordInfo, Meaning

from django.conf import settings

# Initialize Gemini Client
client = genai.Client(api_key=settings.GEMINI_API_KEY)

# UMAP Reducer Path
REDUCER_PATH = os.path.join(os.path.dirname(__file__), 'umap_reducer.joblib')

# ==========================================
# 1. Pydantic Models for Gemini Responses
# ==========================================

class SentenceResponse(BaseModel):
    thai_sentence: str
    sub_words: List[str]
    sub_words_romanization: List[str]

class SentenceAndResponse(BaseModel):
    thai_sentence: str
    french_sentence: str
    sub_words: List[str]
    sub_words_romanization: List[str]

class ComponentFrenchStructure(BaseModel):
    word_thai: str
    meaning_french: str

class ComponentFrenchResponse(BaseModel):
    componants: List[ComponentFrenchStructure]

class CleanDict(BaseModel):
    clean: List[str]

class ComponentStructure(BaseModel):
    word_thai: str
    meaning_french: str

class ComponentResponse(BaseModel):
    componants: List[ComponentStructure]
    word_type: str
    meaning: str

class ComponantMulti(BaseModel):
    infos: List[ComponentResponse]


class ClusterLabel(BaseModel):
    # This represents a single cluster and its name
    cluster_id: int
    label: str

class ClusterLabelResponse(BaseModel):
    labels: List[ClusterLabel]

# ==========================================
# 2. Core AI Services (Gemini)
# ==========================================

def get_thai_embedding(text):
    """Get embedding for a Thai word. Checks database first."""
    word_obj = Word.objects.filter(thai=text).first()
    if word_obj and word_obj.vector and len(word_obj.vector) == 768:
        return np.array(word_obj.vector)

    try:
        response = client.models.embed_content(
            model="gemini-embedding-2-preview",
            contents=text,
            config=types.EmbedContentConfig(
                task_type="CLUSTERING",
                output_dimensionality=768
            )
        )
        vector = response.embeddings[0].values
        if word_obj:
            word_obj.vector = vector
            word_obj.save(update_fields=['vector'])
        return np.array(vector)
    except Exception as e:
        print(f"Embedding error for '{text}': {e}")
        return None

def get_sentence_data(thai_word: str, french_word: str, input_french_sentence: str = None):
    prompt = f"Target Word: '{thai_word}' (French: '{french_word}'). Translate sentence '{input_french_sentence}' to Thai, tokenize and romanize it."
    try:
        response = client.models.generate_content(
            model="gemini-3-flash-preview",
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": SentenceResponse, "temperature": 0.2}
        )
        return response.parsed
    except: return None

def get_sentence_and_data(thai_word: str, french_word: str):
    prompt = f"Target Word: '{thai_word}' (French: '{french_word}'). Generate a French example sentence, translate it to Thai, tokenize and romanize it."
    try:
        response = client.models.generate_content(
            model="gemini-3-flash-preview",
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": SentenceAndResponse, "temperature": 0.2}
        )
        return response.parsed
    except: return None

# ==========================================
# 3. Scraping & Dictionary Consolidation
# ==========================================

def scrape_thai2english(word):
    """Fetch dictionary data from Thai2English API."""
    encoded_word = urllib.parse.quote(word)
    url = f"https://www.thai2english.com/api/search?q={encoded_word}"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        data = response.json()
        firestore_word = data.get('processed', {}).get('firestoreWord', {})
        if not firestore_word: return None
        
        result = {"thai_word": firestore_word.get('word'), "transliteration": firestore_word.get('t2e'), "meanings": []}
        for m in firestore_word.get('meanings', []):
            meaning_data = {
                "meaning": m.get('meaning', '').split(';')[0].strip(),
                "type": m.get('partOfSpeech', 'Autres'),
                "components": [{"word": c.get('word'), "meaning": c.get('meaning')} for c in m.get('components', [])]
            }
            result["meanings"].append(meaning_data)
        return result
    except: return None

def map_type(type_en):
    MAPPING = {"Noun": "Nom", "Verb": "Verbe", "Adjective": "Adjectif", "Adverb": "Adverbe", "Pronoun": "Pronom"}
    for k, v in MAPPING.items():
        if k in str(type_en): return v
    return "Autres"

def get_componants(word_text):
    """
    Standardizes a word's meanings into a clean list of French Meaning objects.
    Checks the database first to avoid redundant scraping/AI calls.
    Falls back to Gemini if the scraper returns nothing.
    """
    # 1. Check DB first
    db_meanings = Meaning.objects.filter(word__thai=word_text)
    if db_meanings.exists():
        return [
            {
                "meaning_french": m.meaning_french,
                "word_type": m.word_type,
                "components": m.components,
                "example_french": "", "example_thai": "", "tokenized_thai": [], "romanized_thai": []
            } for m in db_meanings
        ]

    try:
        res = scrape_thai2english(word_text)
        if not res or not res.get('meanings'):
            raise ValueError("Scraper failed or returned no meanings")
        
        raw_meanings = []
        for m in res['meanings']:
            meaning_obj = {
                "meaning_french": m['meaning'], # Still English here
                "word_type": map_type(m['type']),
                "components": [{"word_thai": c['word'], "meaning_french": c['meaning']} for c in m['components']],
                "example_french": "", "example_thai": "", "tokenized_thai": [], "romanized_thai": []
            }
            raw_meanings.append(meaning_obj)
        
        # Translate meanings to French using Gemini
        english_list = [m['meaning_french'] for m in raw_meanings]
        french_translations = get_clean_dict(word_text, english_list)
        if french_translations:
            for i, trans in enumerate(french_translations.clean):
                raw_meanings[i]['meaning_french'] = trans
                
        return raw_meanings
    except Exception as e:
        print(f"Scraper/Translation failed for {word_text}: {e}. Falling back to pure Gemini.")
        # Fallback to Gemini
        return get_componants_from_gemini(word_text)

def get_componants_from_gemini(word_text):
    prompt = (f"Provide up to 3 distinct meanings for the Thai word '{word_text}'. "
              "For each meaning, provide the word_type in French (e.g. Verbe, Nom, Adjectif, Adverbe, Pronom, Autres), "
              "the meaning in French, and breakdown the word into its Thai components with their French translations. "
              "Must conform to the given JSON schema.")
    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite-preview",
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": ComponantMulti, "temperature": 0.2}
        )
        data = response.parsed
        raw_meanings = []
        for info in data.infos:
            raw_meanings.append({
                "meaning_french": info.meaning,
                "word_type": info.word_type,
                "components": [{"word_thai": c.word_thai, "meaning_french": c.meaning_french} for c in info.componants],
                "example_french": "", "example_thai": "", "tokenized_thai": [], "romanized_thai": []
            })
        return raw_meanings
    except Exception as gemini_e:
        print(f"Gemini fallback error for {word_text}: {gemini_e}")
        return []

def get_clean_dict(thai: str, english_list: List[str]):
    prompt = f"Translate these English meanings for Thai word '{thai}' into single, natural French words: {english_list}"
    try:
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite-preview",
            contents=prompt,
            config={"response_mime_type": "application/json", "response_schema": CleanDict, "temperature": 0.1}
        )
        return response.parsed
    except: return None

# ==========================================
# 4. Map, Suggestions & Clustering
# ==========================================

def get_word_vector(word_obj):
    if word_obj.vector and len(word_obj.vector) == 768:
        return np.array(word_obj.vector)
    return get_thai_embedding(word_obj.thai)

def _recompute_coordinates(user, num_clusters=None):
    """Centralized logic for UMAP and clustering."""
    if num_clusters is None:
        try:
            num_clusters = user.profile.preferred_clusters
        except:
            num_clusters = 7

    all_user_infos = list(UserWordInfo.objects.filter(user=user).select_related('word'))
    if len(all_user_infos) < 3: return
    
    valid_infos = []
    vectors = []
    for uwi in all_user_infos:
        vec = get_word_vector(uwi.word)
        if vec is not None:
            valid_infos.append(uwi)
            vectors.append(vec)
            
    if not vectors: return
    coords = get_optimized_3d_coordinates(vectors)
    word_to_cluster, cluster_labels = auto_clustering([u.word.thai for u in valid_infos], vectors, num_clusters=num_clusters)
    
    for i, uwi in enumerate(valid_infos):
        uwi.x, uwi.y, uwi.z = float(coords[i][0]), float(coords[i][1]), float(coords[i][2])
        cid = word_to_cluster.get(uwi.word.thai)
        if cid:
            uwi.cluster_id = cid
            uwi.cluster_label = cluster_labels.get(cid, "General")
            
    UserWordInfo.objects.bulk_update(valid_infos, ['x', 'y', 'z', 'cluster_id', 'cluster_label'])

def apply_repulsion(coords, min_dist=0.3, iterations=300):
    """
    Push coordinates away from each other if they are too close to prevent overlapping/touching.
    Iteratively relaxes the positions on the sphere.
    """
    new_coords = coords.copy()
    for it in range(iterations):
        moved = False
        for i in range(len(new_coords)):
            for j in range(i + 1, len(new_coords)):
                p1 = new_coords[i]
                p2 = new_coords[j]
                diff = p1 - p2
                dist = np.linalg.norm(diff)
                
                if dist < min_dist and dist > 1e-6:
                    correction = (diff / dist) * (min_dist - dist) * 0.5
                    new_coords[i] += correction
                    new_coords[j] -= correction
                    moved = True
        
        # Re-normalize to keep them tightly on the sphere
        norms = np.linalg.norm(new_coords, axis=1, keepdims=True)
        new_coords = new_coords / np.where(norms == 0, 1, norms)
        if not moved:
            break
    return new_coords

def get_optimized_3d_coordinates(vectors_list):
    reducer = get_umap_reducer(vectors_list)
    if not reducer:
        reducer = umap.UMAP(n_neighbors=15, n_components=3, min_dist=0.1, metric='cosine', random_state=42)
        embeddings = reducer.fit_transform(vectors_list)
    else:
        try: embeddings = reducer.transform(vectors_list)
        except: 
            reducer = umap.UMAP(n_neighbors=15, n_components=3, min_dist=0.1, metric='cosine', random_state=42)
            embeddings = reducer.fit_transform(vectors_list)
    
    # Simple normalization/centering
    centered = embeddings - np.mean(embeddings, axis=0)
    norms = np.linalg.norm(centered, axis=1, keepdims=True)
    initial_sphere_coords = centered / np.where(norms == 0, 1, norms)
    
    # Apply repulsion so words don't touch
    final_coords = apply_repulsion(initial_sphere_coords, min_dist=0.3, iterations=300)
    return final_coords

def get_umap_reducer(vectors=None):
    if os.path.exists(REDUCER_PATH):
        try: return joblib.load(REDUCER_PATH)
        except: pass
    return None



def auto_clustering(words_list, vectors_stack, num_clusters=7):
    """
    Groups words into up to num_clusters clusters and uses Gemini to generate French labels.
    """
    cluster_ids = []
    try:
        vectors_np = np.array(vectors_stack)
        words_np = np.array(words_list)
        
        # 1. Perform hierarchical clustering
        Z = linkage(vectors_np, method='ward')
        max_clusters = min(num_clusters, len(words_list)) if num_clusters else min(7, len(words_list))
        cluster_ids = fcluster(Z, t=max_clusters, criterion='maxclust')
        
        # Mapping for every word in the input list
        word_to_id = {w: int(cid) for w, cid in zip(words_list, cluster_ids)}
        
        # 2. Extract representative words for each UNIQUE cluster
        cluster_summaries = ""
        unique_cids = np.unique(cluster_ids)
        
        for cid in unique_cids:
            indices = np.where(cluster_ids == cid)[0]
            if len(indices) == 0: continue
            
            cluster_vecs = vectors_np[indices]
            cluster_words = words_np[indices]
            
            # Find the member closest to the centroid (representative)
            centroid = np.mean(cluster_vecs, axis=0)
            
            # Efficiently find most representative words
            if len(cluster_words) <= 5:
                representative_words = cluster_words.tolist()
            else:
                # Calculate similarities for all words in cluster vs centroid
                # Using dot product for normalized vectors or cosine_similarity
                norms = np.linalg.norm(cluster_vecs, axis=1)
                centroid_norm = np.linalg.norm(centroid)
                if centroid_norm > 0:
                    sims = np.dot(cluster_vecs, centroid) / (norms * centroid_norm + 1e-9)
                    top_indices = np.argsort(sims)[-5:][::-1]
                    representative_words = cluster_words[top_indices].tolist()
                else:
                    representative_words = cluster_words[:5].tolist()
            
            cluster_summaries += f"Groupe {cid}: {', '.join(representative_words)}\n"

        # 3. Request French labels from Gemini Flash
        prompt = (
            "Analyse ces groupes de mots thaïlandais (basés sur leurs vecteurs sémantiques).\n"
            "Propose un titre court (1-3 mots) en français décrivant le thème commun de chaque groupe.\n"
            "Réponds UNIQUEMENT avec une liste d'objets JSON contenant 'cluster_id' et 'label'.\n\n"
            f"{cluster_summaries}"
        )
        
        response = client.models.generate_content(
            model="gemini-3.1-flash-lite-preview",
            contents=prompt,
            config={
                "response_mime_type": "application/json", 
                "response_schema": ClusterLabelResponse, 
                "temperature": 0.1
            }
        )
        
        # Convert response to dictionary {id: label}
        final_labels = {item.cluster_id: item.label for item in response.parsed.labels}
        
        # Ensure all found clusters have a label (fallback to 'Groupe X' if Gemini missed some)
        for cid in unique_cids:
            if int(cid) not in final_labels:
                final_labels[int(cid)] = f"Groupe {cid}"
        
        return word_to_id, final_labels

    except Exception as e:
        print(f"Clustering error: {e}")
        # Robust fallback: return whatever clusters we have with generic labels
        fallback_labels = {i: f"Groupe {i}" for i in range(1, 8)}
        res_ids = {}
        if len(cluster_ids) > 0:
            res_ids = {w: int(cid) for w, cid in zip(words_list, cluster_ids)}
        return res_ids, fallback_labels


def suggest_new_words(current_thai_words: List[str], top_n=10):
    """Provides semantic recommendations for words to learn next."""
    if not current_thai_words:
        # Return random common words if nothing learned yet
        sample = Word.objects.all().order_by('?')[:top_n]
        suggestions = []
        for w in sample:
            first_m = Meaning.objects.filter(word=w).first()
            suggestions.append({
                "word": w.thai, 
                "french": first_m.meaning_french if first_m else ""
            })
        return suggestions
    
    # Get centroid of current vocabulary
    vectors = [get_thai_embedding(w) for w in current_thai_words]
    vectors = [v for v in vectors if v is not None]
    if not vectors: return []
    
    centroid = np.mean(vectors, axis=0).reshape(1, -1)
    
    # Candidate pool: All system words not in current list
    candidates = Word.objects.exclude(thai__in=current_thai_words).order_by('?')[:200]
    results = []
    for cand in candidates:
        v = get_word_vector(cand)
        if v is not None:
            sim = 1 - cosine(centroid.flatten(), v)
            first_m = Meaning.objects.filter(word=cand).first()
            results.append({
                "word": cand.thai, 
                "french": first_m.meaning_french if first_m else "", 
                "sim": sim
            })
            
    results.sort(key=lambda x: x['sim'], reverse=True)
    return [{"word": r['word'], "french": r['french']} for r in results[:top_n]]
