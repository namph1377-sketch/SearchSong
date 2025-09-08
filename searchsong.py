import json
import re
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Tuple


import numpy as np
from loguru import logger

_GLOBAL = {
    "initialized": False,
    "model": None,
    "data_path": None,
    "indices": {},
}
try:
    import faiss  # type: ignore
except Exception as exc:  # pragma: no cover - import error path
    raise RuntimeError(
        "faiss is required. Install with: pip install faiss-cpu"
    ) from exc

try:
    from sentence_transformers import SentenceTransformer  # type: ignore
except Exception as exc:  # pragma: no cover - import error path
    raise RuntimeError(
        "sentence-transformers is required. Install with: pip install sentence-transformers"
    ) from exc


DEFAULT_MODEL_NAME: str = "AITeamVN/Vietnamese_Embedding_v2"
DEFAULT_TOP_K: int = 10
NORMALIZE_EMBEDDINGS: bool = True  # Use cosine similarity via dot product



@dataclass
class SongRecord:
    title: str
    composer: str
    artist: str
    genre: str
    description: str
    story: str
    purpose: str


def load_json_records(json_path: Path) -> List[SongRecord]:
    with json_path.open("r", encoding="utf-8") as f:
        raw: List[Dict[str, Any]] = json.load(f)
    records: List[SongRecord] = []
    for item in raw:
        records.append(
            SongRecord(
                title=str(item.get("title", "")),
                composer=str(item.get("composer", "")),
                artist=str(item.get("artist", "")),
                genre=str(item.get("genre", "")),
                description=str(item.get("description", "")),
                story=str(item.get("story", "")),
                purpose=str(item.get("purpose", "")),
            )
        )
    return records


def _normalize_for_match(text: str) -> str:
    """Normalize Vietnamese text for keyword matching.

    - Lowercase
    - Strip accents/diacritics
    - Replace non-alnum with single spaces
    - Collapse whitespace
    """
    if not isinstance(text, str):
        return ""
    text_nfkd = unicodedata.normalize("NFKD", text)
    text_no_acc = "".join(ch for ch in text_nfkd if not unicodedata.combining(ch))
    text_lower = text_no_acc.lower()
    text_spaces = re.sub(r"[^a-z0-9]+", " ", text_lower)
    text_clean = re.sub(r"\s+", " ", text_spaces).strip()
    return text_clean

def preprocess_query_clean(query: str, dataset: List[Dict[str, Any]]) -> dict:
    """Tiền xử lý query, nhận biết metadata, normalize cho matching."""
    clean_q_orig = query.strip()
    q_norm = _normalize_for_match(clean_q_orig)

    result = {"mode": "semantic", "filters": {}, "top_k": DEFAULT_TOP_K, "clean_query": clean_q_orig}

    # Lấy top_k từ query nếu có số
    for tok in clean_q_orig.split():
        if tok.isdigit():
            result["top_k"] = int(tok)
            break
    clean_q = re.sub(r"\b(top|bài hát|\d+)\b", "", q_norm).strip()

    # Chuẩn hóa dataset để match
    title_set = {_normalize_for_match(d["title"]): d["title"] for d in dataset}
    artist_set = {_normalize_for_match(d["artist"]): d["artist"] for d in dataset}
    composer_set = {_normalize_for_match(d.get("composer", "")): d.get("composer", "") for d in dataset if
                    d.get("composer")}
    genre_set = {_normalize_for_match(d.get("genre", "")): d.get("genre", "") for d in dataset if d.get("genre")}

    clean_q = q_norm

    # Artist match
    for pat in [r"của ca sĩ\s+(.+)", r"của\s+(.+)", r"với ca sĩ\s+(.+)"]:
        m = re.search(pat, clean_q_orig, flags=re.IGNORECASE)
        if m:
            artist_raw = m.group(1).strip()
            artist_norm = _normalize_for_match(artist_raw)
            for a in artist_set:
                if a in artist_norm:
                    result["filters"]["artist"] = artist_set[a]  # dùng key gốc a
                    clean_q = _normalize_for_match(
                        re.sub(pat, "", clean_q_orig, flags=re.IGNORECASE)
                    )
                    break

    # Composer match
    for pat in [r"của nhạc sĩ\s+(.+)", r"sáng tác bởi\s+(.+)"]:
        m = re.search(pat, clean_q_orig, flags=re.IGNORECASE)
        if m:
            composer_raw = m.group(1).strip()
            composer_norm = _normalize_for_match(composer_raw)
            for c in composer_set:
                if c in composer_norm:
                    result["filters"]["composer"] = composer_set[c]
                    clean_q = _normalize_for_match(
                        re.sub(pat, "", clean_q_orig, flags=re.IGNORECASE)
                    )
                    break

    # Genre match
    for g_norm, g_raw in genre_set.items():
        if g_norm in q_norm:
            result["filters"]["genre"] = g_raw
            clean_q = q_norm.replace(g_norm, "").strip()
            break

    result["clean_query"] = clean_q or q_norm
    return result


def get_model(model_name: str = DEFAULT_MODEL_NAME) -> SentenceTransformer:
    model = SentenceTransformer(model_name)
    model.max_seq_length = 2048
    return model


def build_embeddings(
    model: SentenceTransformer,
    texts: List[str],
    batch_size: int = 32,
    normalize: bool = NORMALIZE_EMBEDDINGS,
) -> np.ndarray:
    doc_embeddings: np.ndarray = model.encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        show_progress_bar=False,
        normalize_embeddings=normalize,
    ).astype("float32")
    return doc_embeddings


def build_faiss_index(doc_embeddings: np.ndarray) -> faiss.Index:
    dim: int = doc_embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(doc_embeddings)
    return index #tạo faiss index từ embedding


def build_index_for_field(
    data_path: Path,
    field: str,
    model: SentenceTransformer,
    normalize: bool = NORMALIZE_EMBEDDINGS,
) -> Tuple[faiss.Index, List[SongRecord]]:
    docs_all = load_json_records(data_path)
    docs = [d for d in docs_all if getattr(d, field).strip() != ""]

    # build texts from that field
    texts = [f"{field}: {getattr(d, field)}" for d in docs]
    doc_embeddings = build_embeddings(model, texts, normalize=normalize)
    index = build_faiss_index(doc_embeddings)
    return index, docs # xây dựng faiss index cho các feild

def _ensure_initialized(data: str, model_name=DEFAULT_MODEL_NAME, rebuild_index=False):
    global _GLOBAL
    if _GLOBAL["initialized"] and not rebuild_index:
        return _GLOBAL["model"], _GLOBAL["data_path"], _GLOBAL["indices"]

    data_path = Path(data).expanduser().resolve()
    if not data_path.exists():
        raise FileNotFoundError(f"Data file not found: {data_path}")

    model = _GLOBAL["model"] or get_model(model_name)   # dùng get_model thay vì tạo trực tiếp
    _GLOBAL["model"] = model
    _GLOBAL["data_path"] = data_path

    records = load_json_records(data_path)

    indices = {}
    for field in ["description", "story", "purpose"]:
        docs = [r for r in records if getattr(r, field).strip() != ""]
        # Khớp “tone” giữa query và doc (query có tiền tố "field: ...")
        texts = [f"{field}: {getattr(r, field)}" for r in docs]
        emb = build_embeddings(model, texts)
        idx = build_faiss_index(emb)
        indices[field] = (idx, docs)

    _GLOBAL["indices"] = indices
    _GLOBAL["initialized"] = True
    return model, data_path, indices


def search(
    index: faiss.Index,
    model: SentenceTransformer,
    docs: List[SongRecord],
    query: str,
    field: str,
    top_k: int = DEFAULT_TOP_K,
    normalize: bool = NORMALIZE_EMBEDDINGS,
) -> List[Dict[str, Any]]:
    query_text = f"Tìm bài hát có {field}: {query}"
    query_embedding: np.ndarray = model.encode(
        [query_text],
        convert_to_numpy=True,
        normalize_embeddings=normalize,
    ).astype("float32")

    scores, indices = index.search(query_embedding, top_k)
    scores = scores[0]
    indices = indices[0]
    results: List[Dict[str, Any]] = []
    for rank, (idx, score) in enumerate(zip(indices.tolist(), scores.tolist()), start=1):#lặp qua một iterable  vừa có thêm chỉ số (index) đi kèm.
        if idx == -1:
            continue
        rec = docs[idx]
        results.append({
            "rank": rank,
            "score": float(score),
            "title": rec.title,
            "composer": rec.composer,
            "artist": rec.artist,
            "genre": rec.genre,
            "description": rec.description,
            "story": rec.story,
            "purpose": rec.purpose,
        })
    return results





def search_generic(query: str, field: str, top_k=DEFAULT_TOP_K) -> List[Dict[str, Any]]:
    model, data_path, indices = _ensure_initialized("songs.json")
    index_full, docs_full = indices[field]
    dataset_dict = [asdict(d) for d in docs_full]

    qinfo = preprocess_query_clean(query, dataset_dict)
    top_k = qinfo.get("top_k", top_k)
    filters = qinfo.get("filters", {})
    clean_query = qinfo.get("clean_query", query)

    # Filter dataset
    filtered_docs = [
        docs_full[i]
        for i, d in enumerate(dataset_dict)
        if all(
            _normalize_for_match(d.get(k, "")) == _normalize_for_match(v)
            for k, v in filters.items()
        )
    ]

    fallback_notice = None
    if filters and not filtered_docs:
        logger.info("Filter không match, fallback semantic search toàn bộ dataset")
        filtered_docs = docs_full
        filtered_index = index_full
        fallback_notice = "Không tìm thấy bài bạn kiếm, dưới đây là một số đề xuất tương tự"
    elif filtered_docs:
        emb_filtered = build_embeddings(model, [getattr(d, field) for d in filtered_docs])
        filtered_index = build_faiss_index(emb_filtered)
    else:
        filtered_docs = docs_full
        filtered_index = index_full

    results = search(filtered_index, model, filtered_docs, clean_query, field=field, top_k=top_k)

    for i, r in enumerate(results):
        r["rank"] = i + 1
        if fallback_notice:
            r["_fallback_notice"] = fallback_notice

    return results[:top_k]


def search_by_description(query: str, top_k: int = DEFAULT_TOP_K):
    return search_generic(query, field="description", top_k=top_k)

def search_by_story(query: str, top_k: int = DEFAULT_TOP_K):
    return search_generic(query, field="story", top_k=top_k)

def search_by_purpose(query: str, top_k: int = DEFAULT_TOP_K):
    return search_generic(query, field="purpose", top_k=top_k)


if __name__ == "__main__":
    queries = [
        ("description", "nhạc buồn"),
        ("story", "tình yêu tan vỡ"),
        ("purpose", "giúp người nghe thư giãn"),
    ]

    for field, q in queries:
        print(f"\n===== Search by {field}: '{q}' =====")
        results = search_generic(q, field=field, top_k=5)
        if not results:
            print("Không tìm thấy kết quả nào.")
        else:
            for r in results:
                print(f"Rank {r['rank']}: {r['title']} ({r['artist']})")
                print(f"Score: {r['score']:.4f}")
                if "_fallback_notice" in r:
                    print(f"Note: {r['_fallback_notice']}")
                print(f"Description: {r['description']}")
                print(f"Story: {r['story']}")
                print(f"Purpose: {r['purpose']}")
                print("-" * 50)
