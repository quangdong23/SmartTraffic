"""Multimodal RAG engine for SmartTraffic.

Text is extracted directly from PDF files. Images are rendered from candidate
pages and observed by Gemini. Gemini is only used to compose the final
answer from retrieved document evidence.
"""

from __future__ import annotations

import asyncio
import ctypes
import gc
import hashlib
import io
import json
import os
import pickle
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any, Iterable

os.environ["SENTENCE_TRANSFORMERS_HOME"] = "D:/DATT/AI_Models"
os.environ["HUGGINGFACE_HUB_CACHE"] = "D:/DATT/AI_Models"
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import faiss
import numpy as np
import PyPDF2
try:
    from google import genai
except ImportError as exc:
    raise ImportError(
        "Thieu package google-genai trong Python env hien tai. "
        "Hay kich hoat dung env roi chay: python -m pip install google-genai"
    ) from exc
from PIL import Image
from sentence_transformers import CrossEncoder, SentenceTransformer

import config as API
from vision_rag import VisionServiceError, vision_client

try:
    from rank_bm25 import BM25Okapi
except ImportError:
    BM25Okapi = None

try:
    import pymupdf as fitz  # type: ignore
except ImportError:
    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None


SCHEMA_VERSION = 2
VISION_INDEX_VERSION = 3
TEXT_CHUNK_SIZE = 1300
TEXT_CHUNK_OVERLAP = 180
VISUAL_CONTEXT_LIMIT = 1800

INDEX_PATH = os.path.join(API.VECTOR_DB_DIR, "faiss.index")
CORPUS_PATH = os.path.join(API.VECTOR_DB_DIR, "corpus_stable.pkl")
MANIFEST_PATH = os.path.join(API.VECTOR_DB_DIR, "document_manifest.json")
VISUAL_MANIFEST_PATH = os.path.join(API.VECTOR_DB_DIR, "visual_manifest.json")
KNOWLEDGE_JOBS_PATH = API.KNOWLEDGE_JOBS_FILE

print(f">>> DANG KHOI DONG BO NAO AI VOI MO HINH: {API.GEMINI_MODEL}")


def _resolve_rag_device() -> str:
    return "cpu"


rag_device = _resolve_rag_device()
print(f">>> EMBEDDING SE DUOC NAP KHI CAN TREN: {rag_device.upper()}")


def _local_model_path(model_id: str) -> str:
    cache_root = Path(os.environ["SENTENCE_TRANSFORMERS_HOME"])
    cache_name = f"models--{model_id.replace('/', '--')}"
    snapshots = cache_root / cache_name / "snapshots"
    if snapshots.is_dir():
        candidates = sorted(
            (path for path in snapshots.iterdir() if path.is_dir()),
            key=lambda path: path.stat().st_mtime_ns,
            reverse=True,
        )
        if candidates:
            return str(candidates[0])
    return model_id


embedder = None
embedder_lock = threading.RLock()
reranker = None
reranker_lock = threading.Lock()


def _available_ram_mb() -> int:
    if os.name != "nt":
        return 999999

    class MemoryStatusEx(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MemoryStatusEx()
    status.dwLength = ctypes.sizeof(MemoryStatusEx)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return 999999
    return int(status.ullAvailPhys / (1024 * 1024))


def _get_embedder() -> SentenceTransformer:
    global embedder
    with embedder_lock:
        if embedder is None:
            if rag_device == "cpu":
                free_ram_mb = _available_ram_mb()
                min_free_ram_mb = int(getattr(API, "RAG_MIN_FREE_RAM_MB", 5500))
                if free_ram_mb < min_free_ram_mb:
                    raise RuntimeError(
                        f"RAM trong con {free_ram_mb} MB, thap hon nguong "
                        f"{min_free_ram_mb} MB de nap embedding."
                    )
            _set_status(
                state="running",
                phase="embedding",
                message=f"Dang nap embedding model tren {rag_device.upper()}...",
                error="",
            )
            print(f">>> DANG NAP EMBEDDING TREN {rag_device.upper()}...")
            embedder = SentenceTransformer(
                _local_model_path(API.EMBEDDING_MODEL),
                device=rag_device,
                local_files_only=True,
            )
            _set_status(
                state="running",
                phase="embedding",
                message=f"Da nap xong embedding model tren {rag_device.upper()}.",
                error="",
            )
    return embedder


def _release_embedder() -> None:
    global embedder
    with embedder_lock:
        if embedder is None:
            return
        print(">>> TAM GIAI PHONG EMBEDDING DE DOC ANH...")
        embedder = None
        gc.collect()


def _get_reranker() -> CrossEncoder | None:
    global reranker
    if not getattr(API, "RERANKER_ENABLED", False):
        return None
    with reranker_lock:
        if reranker is None:
            print(">>> DANG NAP RERANKER THEO YEU CAU...")
            reranker = CrossEncoder(
                _local_model_path(API.RERANKER_MODEL),
                device=rag_device,
                local_files_only=True,
            )
    return reranker

gemini_client = genai.Client(
    api_key=API.GEMINI_API_KEY,
    http_options=genai.types.HttpOptions(
        timeout=int(getattr(API, "GEMINI_TIMEOUT_SECONDS", 45) * 1000)
    ),
)

faiss_index = None
bm25_index = None
bm25_tokens: list[list[str]] = []
CORPUS_DATA: list[dict[str, Any]] = []
lock = threading.RLock()
status_lock = threading.Lock()
job_lock = threading.RLock()
index_worker: threading.Thread | None = None
text_index_needs_rebuild = False
knowledge_jobs: dict[str, dict[str, Any]] = {}
cancelled_documents: set[str] = set()


class KnowledgeJobCancelled(Exception):
    pass

INDEX_STATUS: dict[str, Any] = {
    "state": "idle",
    "message": "San sang.",
    "current_file": "",
    "current_page": 0,
    "total_pages": 0,
    "processed_pages": 0,
    "visual_records": 0,
    "error": "",
}

VISUAL_HINT_PATTERN = re.compile(
    r"(?:"
    r"h[ìi]nh[^\n]{0,100}bi[ểe]n\s+s[ốo]\s+[A-ZĐPIRSW]\.?\s*\d+"
    r"|^\s*[A-ZĐ]\.\d+[a-z]?\s+bi[ểe]n\s+s[ốo]\s+[A-ZĐPIRSW]\.?\s*\d+"
    r")",
    re.IGNORECASE | re.MULTILINE,
)


def _set_status(**values: Any) -> None:
    with status_lock:
        INDEX_STATUS.update(values)


def _load_json(path: str) -> dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            value = json.load(handle)
        return value if isinstance(value, dict) else {}
    except Exception:
        return {}


def _save_json(path: str, value: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def _load_knowledge_jobs_from_disk() -> dict[str, dict[str, Any]]:
    raw = _load_json(KNOWLEDGE_JOBS_PATH)
    if not raw:
        return {}
    if isinstance(raw.get("jobs"), dict):
        raw = raw["jobs"]
    return {
        str(filename): job
        for filename, job in raw.items()
        if isinstance(job, dict)
    }


def _persist_knowledge_jobs_locked() -> None:
    _save_json(KNOWLEDGE_JOBS_PATH, knowledge_jobs)


def _job_default(filename: str, signature: str = "") -> dict[str, Any]:
    return {
        "filename": filename,
        "signature": signature,
        "state": "queued",
        "phase": "queued",
        "message": "Dang cho hoc tai lieu.",
        "current": 0,
        "total": 0,
        "percent": 0,
        "text_records": 0,
        "visual_records": 0,
        "error": "",
        "updated_at": time.time(),
    }


def _update_job(filename: str, **values: Any) -> dict[str, Any]:
    global knowledge_jobs
    with job_lock:
        if not knowledge_jobs:
            knowledge_jobs.update(_load_knowledge_jobs_from_disk())
        path = Path(API.RAW_KNOWLEDGE_DIR) / filename
        signature = values.pop("signature", "")
        if not signature and path.exists():
            signature = _document_signature(path)
        job = dict(knowledge_jobs.get(filename, _job_default(filename, signature)))
        job.update(values)
        job["filename"] = filename
        job["signature"] = signature or job.get("signature", "")
        job["updated_at"] = time.time()
        knowledge_jobs[filename] = job
        _persist_knowledge_jobs_locked()
        return dict(job)


def mark_document_uploaded(filename: str) -> dict[str, Any]:
    cancelled_documents.discard(filename)
    return _update_job(
        filename,
        state="queued",
        phase="queued",
        message="Dang cho hoc tai lieu.",
        current=0,
        total=0,
        percent=0,
        text_records=0,
        visual_records=0,
        error="",
    )


def cancel_document_job(filename: str) -> dict[str, Any]:
    cancelled_documents.add(filename)
    return _update_job(
        filename,
        state="cancelled",
        phase="cancelled",
        message="Da dung hoc tai lieu.",
        current=0,
        total=0,
        percent=0,
        error="",
    )


def _is_document_cancelled(filename: str) -> bool:
    with job_lock:
        job = knowledge_jobs.get(filename)
        if isinstance(job, dict) and job.get("state") == "cancelled":
            return True
    return filename in cancelled_documents


def _knowledge_completed_files() -> list[str]:
    manifest = _load_json(MANIFEST_PATH)
    visual_manifest = _load_json(VISUAL_MANIFEST_PATH)
    completed: list[str] = []
    for path in _pdf_files():
        signature = _document_signature(path)
        text_entry = manifest.get(path.name, {})
        visual_entry = visual_manifest.get(path.name, {})
        if (
            isinstance(text_entry, dict)
            and isinstance(visual_entry, dict)
            and text_entry.get("signature") == signature
            and visual_entry.get("signature") == signature
            and visual_entry.get("state") == "complete"
        ):
            completed.append(path.name)
    return completed


def _has_pending_knowledge_documents() -> bool:
    manifest = _load_json(MANIFEST_PATH)
    visual_manifest = _load_json(VISUAL_MANIFEST_PATH)
    for path in _pdf_files():
        if _is_document_cancelled(path.name):
            continue
        signature = _document_signature(path)
        text_entry = manifest.get(path.name, {})
        visual_entry = visual_manifest.get(path.name, {})
        if (
            not isinstance(text_entry, dict)
            or text_entry.get("signature") != signature
            or not isinstance(visual_entry, dict)
            or visual_entry.get("signature") != signature
            or visual_entry.get("state") != "complete"
        ):
            return True
    return False


def _knowledge_job_snapshot() -> list[dict[str, Any]]:
    manifest = _load_json(MANIFEST_PATH)
    visual_manifest = _load_json(VISUAL_MANIFEST_PATH)
    with job_lock:
        cached_jobs = dict(knowledge_jobs)
    disk_jobs = _load_knowledge_jobs_from_disk()
    cached_jobs.update(disk_jobs)

    snapshot: list[dict[str, Any]] = []
    for path in _pdf_files():
        signature = _document_signature(path)
        text_entry = manifest.get(path.name, {})
        visual_entry = visual_manifest.get(path.name, {})
        job = dict(_job_default(path.name, signature))
        job.update(cached_jobs.get(path.name, {}))
        job["filename"] = path.name
        job["signature"] = signature

        text_ready = (
            isinstance(text_entry, dict)
            and text_entry.get("signature") == signature
        )
        visual_ready = (
            isinstance(visual_entry, dict)
            and visual_entry.get("signature") == signature
            and visual_entry.get("state") == "complete"
        )

        if _is_document_cancelled(path.name) or job.get("state") == "cancelled":
            job["state"] = "cancelled"
            job["phase"] = "cancelled"
            job["message"] = "Da dung hoc tai lieu."
            job["percent"] = 0
        elif visual_ready and text_ready:
            job["state"] = "complete"
            job["phase"] = "complete"
            job["current"] = max(
                int(job.get("current", 0)),
                int(job.get("total", 0)),
                int(visual_entry.get("processed_pages", 0)),
            )
            job["total"] = max(
                int(job.get("total", 0)),
                int(visual_entry.get("processed_pages", 0)),
            )
            job["percent"] = 100
            job["visual_records"] = int(
                visual_entry.get("visual_records", job.get("visual_records", 0))
            )
            job["message"] = job.get("message") or "Da hoc xong."
        elif visual_entry.get("state") == "running":
            job["state"] = "running"
            job["phase"] = "vision"
            job["current"] = int(visual_entry.get("processed_pages", job.get("current", 0)))
            job["total"] = max(
                int(visual_entry.get("total_pages", job.get("total", 0))),
                int(job.get("total", 0)),
            )
            if job["total"] <= 0:
                job["current"] = 0
                job["percent"] = 0
            else:
                job["percent"] = int(job["current"] * 100 / max(job["total"], 1))
            job["message"] = (
                visual_entry.get("message")
                or job.get("message")
                or "Dang hoc hinh anh."
            )
            job["visual_records"] = int(
                visual_entry.get("visual_records", job.get("visual_records", 0))
            )
        elif job.get("state") == "running":
            job["phase"] = job.get("phase") or "text"
            job["message"] = job.get("message") or "Dang hoc tai lieu."
            job["current"] = int(job.get("current", 0) or 0)
            job["total"] = int(job.get("total", 0) or 0)
            if job["total"] <= 0:
                job["current"] = 0
                job["percent"] = 0
            else:
                job["percent"] = int(job.get("percent", 0) or 0)
        else:
            job["state"] = "queued"
            job["phase"] = "queued"
            job["percent"] = 0
            job["message"] = job.get("message") or "Dang cho hoc tai lieu."

        if job["state"] != "complete":
            snapshot.append(job)

    order = {"running": 0, "queued": 1, "error": 2, "cancelled": 3}
    snapshot.sort(key=lambda item: (order.get(item.get("state", ""), 9), item["filename"].lower()))
    return snapshot


def _document_signature(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def _source_folder(source: str) -> str:
    return hashlib.sha1(source.encode("utf-8")).hexdigest()[:16]


def _record_text(record: dict[str, Any]) -> str:
    return str(record.get("text", "")).strip()


def _tokenize(text: str) -> list[str]:
    # Keep traffic-sign identifiers such as I.406 and P.132 intact. Splitting
    # them into "i" and "406" makes BM25 rank unrelated legal text too highly.
    return re.findall(
        r"\b[a-zđ]+\.\d+[a-z]?\b|\w+",
        text.lower(),
        flags=re.UNICODE,
    )


def _fold_vietnamese(text: str) -> str:
    normalized = unicodedata.normalize("NFD", str(text or "").casefold())
    normalized = "".join(
        char for char in normalized if unicodedata.category(char) != "Mn"
    )
    return normalized.replace("đ", "d")


def _normalize_search_text(text: str) -> str:
    normalized = _fold_vietnamese(text)
    return " ".join(re.findall(r"\w+", normalized, flags=re.UNICODE))


def _has_folded_phrase(text: str, phrase: str) -> bool:
    folded_text = f" {_normalize_search_text(text)} "
    folded_phrase = f" {_normalize_search_text(phrase)} "
    return folded_phrase in folded_text


def _tokenize(text: str) -> list[str]:
    # Index both original Vietnamese tokens and folded no-accent tokens. Users
    # often type without accents, while legal PDFs are accented.
    original_tokens = re.findall(
        r"\b[\w]+\.\d+[a-z]?\b|\w+",
        str(text or "").lower(),
        flags=re.UNICODE,
    )
    folded_tokens = re.findall(
        r"\b[a-z]+\.\d+[a-z]?\b|\w+",
        _normalize_search_text(text),
        flags=re.UNICODE,
    )
    return original_tokens + [
        token for token in folded_tokens if token not in original_tokens
    ]


def _lexical_coverage(query: str, document: str) -> float:
    ignored = {
        "cua", "co", "la", "duoc", "nhu", "nao", "gi", "ve", "cho",
        "thi", "va", "hay", "toi", "hoi", "quy", "dinh",
    }
    query_tokens = {
        token
        for token in _normalize_search_text(query).split()
        if len(token) > 1 and token not in ignored
    }
    if not query_tokens:
        return 0.0
    document_tokens = set(_normalize_search_text(document).split())
    return len(query_tokens & document_tokens) / len(query_tokens)


def _intent_match_score(query: str, document: str, source: str = "") -> float:
    q = _normalize_search_text(query)
    body = _normalize_search_text(document)
    d = _normalize_search_text(f"{source} {document}")
    score = 0.0

    asks_penalty = any(
        term in q
        for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat")
    )
    if asks_penalty and any(term in d for term in ("phat tien tu", "nghi dinh 168", "xu phat vi pham")):
        score += 0.55

    asks_car = (
        _has_folded_phrase(query, "o to")
        or any(term in q for term in ("xe hoi", "xe con", "oto"))
    )
    asks_motorbike = any(term in q for term in ("xe may", "mo to", "moto", "gan may"))
    if asks_car and any(term in d for term in ("xe o to", "nguoi dieu khien xe o to", "dieu 6")):
        score += 0.75
    if asks_motorbike and any(term in d for term in ("xe mo to", "xe gan may", "nguoi dieu khien xe mo to", "nguoi dieu khien xe mo")):
        score += 0.75
    if asks_motorbike and any(term in d for term in ("dieu 7", "xe tuong tu xe mo to")):
        score += 0.75
    if asks_car and any(term in d for term in ("xe mo to", "xe gan may", "xe may chuyen dung", "nguoi dieu khien xe mo", "dieu 7")):
        score -= 2.8
    if asks_car and "4 000 000" in d and "6 000 000" in d:
        score -= 2.0
    if asks_motorbike and any(
        term in d
        for term in (
            "xe o to",
            "nguoi dieu khien xe o to",
            "dieu 6",
            "xe may chuyen dung",
            "xe dap",
            "xe dap may",
            "nguoi di bo",
            "xe tho so",
            "dieu 8",
            "dieu 9",
            "dieu 10",
        )
    ):
        score -= 2.8
    if asks_motorbike and "18 000 000" in d and "20 000 000" in d:
        score -= 2.0

    if any(term in q for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu")):
        if "di nguoc chieu cua duong mot chieu" in d:
            score += 1.15
        if "di nguoc chieu tren duong co bien" in d or "cam di nguoc chieu" in d:
            score += 0.85

    if any(term in q for term in ("vuot den do", "den do", "tin hieu giao thong")):
        if (
            "khong chap hanh hieu lenh cua den tin hieu giao thong" in d
            or ("khong chap hanh" in d and "den tin hieu" in d)
        ):
            score += 1.0
        if asks_motorbike and "khoan 7" in d and "diem c" in d:
            score += 0.75
        if asks_motorbike and "4 000 000" in d and "6 000 000" in d:
            score += 0.75
        if asks_car and "khoan 9" in d and "diem b" in d:
            score += 0.75
        if asks_car and "18 000 000" in d and "20 000 000" in d:
            score += 0.75

    if any(term in q for term in ("sai lan", "lan duong", "vach ke")):
        if "khong chap hanh hieu lenh chi dan" in d or "vach ke duong" in d:
            score += 0.8

    return score


def _query_identifiers(query: str) -> set[str]:
    return {
        value.upper()
        for value in re.findall(
            r"\b[A-ZĐ]+\.\d+[A-Z]?\b",
            query,
            flags=re.IGNORECASE,
        )
    }


def _build_bm25_locked() -> None:
    global bm25_index, bm25_tokens
    if BM25Okapi is None or not CORPUS_DATA:
        bm25_index = None
        bm25_tokens = []
        return
    bm25_tokens = [_tokenize(_record_text(item)) for item in CORPUS_DATA]
    bm25_index = BM25Okapi(bm25_tokens)


def _save_index_locked() -> None:
    os.makedirs(API.VECTOR_DB_DIR, exist_ok=True)
    if faiss_index is not None:
        faiss.write_index(faiss_index, INDEX_PATH)
    elif os.path.exists(INDEX_PATH):
        os.remove(INDEX_PATH)
    with open(CORPUS_PATH, "wb") as handle:
        pickle.dump(CORPUS_DATA, handle)


def _rebuild_index_locked() -> None:
    global faiss_index
    embeddings = []
    items_to_encode = []
    
    for item in CORPUS_DATA:
        if "embedding" in item:
            embeddings.append(item["embedding"])
        else:
            items_to_encode.append(item)
            
    if items_to_encode:
        texts_to_encode = [_record_text(item) for item in items_to_encode]
        
        # Giai phong lock trong khi encode de khong lam treo may chu
        released = False
        try:
            lock.release()
            released = True
        except RuntimeError:
            pass
            
        new_embeddings = []
        try:
            new_embeddings = _get_embedder().encode(
                texts_to_encode,
                normalize_embeddings=True,
                batch_size=int(getattr(API, "EMBEDDING_BATCH_SIZE", 4)),
                show_progress_bar=False,
            )
        finally:
            if released:
                lock.acquire()
                
        if len(new_embeddings) == len(items_to_encode):
            for item, emb in zip(items_to_encode, new_embeddings):
                item["embedding"] = emb
            
        if released:
            embeddings = []
            for item in CORPUS_DATA:
                if "embedding" in item:
                    embeddings.append(item["embedding"])
            
    if not embeddings:
        faiss_index = None
        _build_bm25_locked()
        _save_index_locked()
        return

    embeddings = np.asarray(embeddings, dtype=np.float32)
    new_index = faiss.IndexFlatIP(embeddings.shape[1])
    new_index.add(embeddings)
    faiss_index = new_index
    _build_bm25_locked()
    _save_index_locked()


def _load_existing_index() -> None:
    global faiss_index, CORPUS_DATA, text_index_needs_rebuild
    if not (os.path.exists(INDEX_PATH) and os.path.exists(CORPUS_PATH)):
        return
    try:
        faiss_index = faiss.read_index(INDEX_PATH)
        with open(CORPUS_PATH, "rb") as handle:
            loaded = pickle.load(handle)
        CORPUS_DATA = loaded if isinstance(loaded, list) else []
        if faiss_index.ntotal != len(CORPUS_DATA):
            raise ValueError("So vector khong khop so ban ghi.")
        _build_bm25_locked()
        text_index_needs_rebuild = any(
            item.get("schema_version") != SCHEMA_VERSION for item in CORPUS_DATA
        )
        print(
            f">>> DA NAP VECTOR DB: {len(CORPUS_DATA)} ban ghi"
            + (" (can hoc lai theo trang)." if text_index_needs_rebuild else ".")
        )
    except Exception as exc:
        print(f">>> VECTOR DB CU KHONG DOC DUOC: {exc}")
        faiss_index = None
        CORPUS_DATA = []
        text_index_needs_rebuild = True


def _pdf_files() -> list[Path]:
    raw_dir = Path(API.RAW_KNOWLEDGE_DIR)
    if not raw_dir.exists():
        return []
    return sorted(raw_dir.glob("*.pdf"), key=lambda item: item.name.lower())


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\x08", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _chunk_text(text: str) -> Iterable[str]:
    text = _clean_text(text)
    if not text:
        return
    start = 0
    length = len(text)
    while start < length:
        end = min(start + TEXT_CHUNK_SIZE, length)
        if end < length:
            split_at = max(
                text.rfind("\n", start + 700, end),
                text.rfind(". ", start + 700, end),
            )
            if split_at > start:
                end = split_at + 1
        chunk = text[start:end].strip()
        if len(chunk) >= 40:
            yield chunk
        if end >= length:
            break
        start = max(end - TEXT_CHUNK_OVERLAP, start + 1)


def _printed_page_number(text: str) -> str:
    candidates = re.findall(r"(?m)^\s*(\d{1,4})\s*$", text)
    return candidates[-1] if candidates else ""


def _logical_regions(page: Any) -> list[tuple[str, Any]]:
    rect = page.rect
    if rect.width > rect.height * 1.15:
        middle = rect.x0 + rect.width / 2
        return [
            ("left", fitz.Rect(rect.x0, rect.y0, middle, rect.y1)),
            ("right", fitz.Rect(middle, rect.y0, rect.x1, rect.y1)),
        ]
    return [("full", rect)]


def _extract_text_records_pymupdf(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with fitz.open(path) as document:
        for pdf_page, page in enumerate(document, start=1):
            for side, clip in _logical_regions(page):
                page_text = _clean_text(page.get_text("text", clip=clip, sort=True))
                printed_page = _printed_page_number(page_text)
                for chunk_index, chunk in enumerate(_chunk_text(page_text)):
                    records.append(
                        {
                            "schema_version": SCHEMA_VERSION,
                            "type": "text",
                            "text": chunk,
                            "source": path.name,
                            "pdf_page": pdf_page,
                            "printed_page": printed_page,
                            "spread_side": side,
                            "chunk_index": chunk_index,
                        }
                    )
    return records


def _extract_text_records_pypdf(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("rb") as handle:
        reader = PyPDF2.PdfReader(handle)
        for pdf_page, page in enumerate(reader.pages, start=1):
            page_text = _clean_text(page.extract_text() or "")
            printed_page = _printed_page_number(page_text)
            for chunk_index, chunk in enumerate(_chunk_text(page_text)):
                records.append(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "type": "text",
                        "text": chunk,
                        "source": path.name,
                        "pdf_page": pdf_page,
                        "printed_page": printed_page,
                        "spread_side": "full",
                        "chunk_index": chunk_index,
                    }
                )
    return records


def _extract_text_records(path: Path) -> list[dict[str, Any]]:
    if fitz is not None:
        return _extract_text_records_pymupdf(path)
    return _extract_text_records_pypdf(path)


def _replace_records(
    source: str, record_type: str, new_records: list[dict[str, Any]]
) -> None:
    global CORPUS_DATA, faiss_index
    with lock:
        remove_indices = [
            index
            for index, item in enumerate(CORPUS_DATA)
            if (
                item.get("source") == source and item.get("type", "text") == record_type
            )
        ]
        if remove_indices and faiss_index is not None:
            try:
                faiss_index.remove_ids(
                    np.asarray(remove_indices, dtype=np.int64)
                )
                remove_set = set(remove_indices)
                CORPUS_DATA = [
                    item
                    for index, item in enumerate(CORPUS_DATA)
                    if index not in remove_set
                ]
                _build_bm25_locked()
                _save_index_locked()
            except Exception:
                CORPUS_DATA = [
                    item
                    for item in CORPUS_DATA
                    if not (
                        item.get("source") == source
                        and item.get("type", "text") == record_type
                    )
                ]
                _rebuild_index_locked()
        elif remove_indices:
            remove_set = set(remove_indices)
            CORPUS_DATA = [
                item
                for index, item in enumerate(CORPUS_DATA)
                if index not in remove_set
            ]
            _build_bm25_locked()
            _save_index_locked()
    _append_records(new_records)


def _append_records(new_records: list[dict[str, Any]]) -> None:
    global faiss_index
    if not new_records:
        return
    texts = [_record_text(item) for item in new_records]
    embeddings = _get_embedder().encode(
        texts,
        normalize_embeddings=True,
        batch_size=int(getattr(API, "EMBEDDING_BATCH_SIZE", 4)),
        show_progress_bar=False,
    )
    for r, emb in zip(new_records, embeddings):
        r["embedding"] = emb
    embeddings = np.asarray(embeddings, dtype=np.float32)
    with lock:
        if faiss_index is None:
            faiss_index = faiss.IndexFlatIP(embeddings.shape[1])
        faiss_index.add(embeddings)
        CORPUS_DATA.extend(new_records)
        _build_bm25_locked()
        _save_index_locked()


def rebuild_text_index() -> int:
    global CORPUS_DATA, text_index_needs_rebuild
    all_records: list[dict[str, Any]] = []
    manifest: dict[str, Any] = {}
    pdfs = _pdf_files()

    for index, path in enumerate(pdfs, start=1):
        if _is_document_cancelled(path.name):
            _update_job(
                path.name,
                state="cancelled",
                phase="cancelled",
                message="Da dung hoc tai lieu.",
                percent=0,
            )
            continue
        _set_status(
            message=f"Dang trich van ban: {path.name}",
            current_file=path.name,
            current_page=index,
            total_pages=len(pdfs),
        )
        _update_job(
            path.name,
            state="running",
            phase="text",
            message=f"Dang trich van ban: {path.name}",
            current=index,
            total=len(pdfs),
            percent=int(index * 100 / max(len(pdfs), 1)),
            error="",
        )
        records = _extract_text_records(path)
        all_records.extend(records)
        manifest[path.name] = {
            "signature": _document_signature(path),
            "schema_version": SCHEMA_VERSION,
            "text_records": len(records),
        }
        _update_job(
            path.name,
            state="running",
            phase="text",
            message=f"Da trich xong van ban: {path.name}",
            current=index,
            total=len(pdfs),
            percent=int(index * 100 / max(len(pdfs), 1)),
            text_records=len(records),
        )

    with lock:
        visual_records = [
            item for item in CORPUS_DATA if item.get("type") == "visual"
        ]
        CORPUS_DATA = all_records + visual_records
        _rebuild_index_locked()
    _save_json(MANIFEST_PATH, manifest)
    text_index_needs_rebuild = False
    return len(all_records)


def update_knowledge_base() -> bool:
    """Incrementally index new/changed PDF text without blocking on vision."""
    global CORPUS_DATA, text_index_needs_rebuild
    pdfs = _pdf_files()
    if not pdfs:
        return False

    if faiss_index is None or not CORPUS_DATA:
        rebuild_text_index()
        return True

    if text_index_needs_rebuild:
        # The old index remains usable until the admin starts the full learning job.
        return False

    manifest = _load_json(MANIFEST_PATH)
    current_sources = {path.name for path in pdfs}
    changed = [
        path
        for path in pdfs
        if manifest.get(path.name, {}).get("signature") != _document_signature(path)
    ]
    removed = set(manifest) - current_sources
    if not changed and not removed:
        return False

    with lock:
        CORPUS_DATA = [
            item for item in CORPUS_DATA if item.get("source") not in removed
        ]

    for source in removed:
        manifest.pop(source, None)

    for path in changed:
        if _is_document_cancelled(path.name):
            _update_job(
                path.name,
                state="cancelled",
                phase="cancelled",
                message="Da dung hoc tai lieu.",
                percent=0,
            )
            continue
        _update_job(
            path.name,
            state="running",
            phase="text",
            message=f"Dang cap nhat van ban: {path.name}",
            percent=25,
            error="",
        )
        records = _extract_text_records(path)
        with lock:
            CORPUS_DATA = [
                item
                for item in CORPUS_DATA
                if not (
                    item.get("source") == path.name
                    and item.get("type", "text") == "text"
                )
            ]
            CORPUS_DATA.extend(records)
        manifest[path.name] = {
            "signature": _document_signature(path),
            "schema_version": SCHEMA_VERSION,
            "text_records": len(records),
        }
        _update_job(
            path.name,
            state="running",
            phase="text",
            message=f"Da cap nhat van ban: {path.name}",
            percent=50,
            text_records=len(records),
        )

    with lock:
        _rebuild_index_locked()
    _save_json(MANIFEST_PATH, manifest)
    return True


def _candidate_visual_page(text: str) -> bool:
    return bool(VISUAL_HINT_PATTERN.search(text))


def _render_region(page: Any, clip: Any) -> tuple[bytes, Image.Image]:
    dpi = int(getattr(API, "VISION_RENDER_DPI", 180))
    scale = max(dpi / 72.0, 1.0)
    pixmap = page.get_pixmap(
        matrix=fitz.Matrix(scale, scale),
        clip=clip,
        alpha=False,
    )
    image = Image.open(io.BytesIO(pixmap.tobytes("png"))).convert("RGB")
    max_dim = int(getattr(API, "VISION_DOCUMENT_MAX_DIMENSION", 900))
    image.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88, optimize=True)
    return output.getvalue(), image


def _confidence(value: Any) -> float:
    try:
        return max(0.0, min(float(value), 1.0))
    except (TypeError, ValueError):
        return 0.0


def _signs_from_page_text(
    page_text: str,
    page_summary: str,
) -> list[dict[str, Any]]:
    """Recover sign metadata from the PDF text layer when VLM JSON is sparse."""
    code_pattern = r"[A-ZĐ]\.\s*\d+(?:[a-z]|(?:\([a-z,]+\)))?"
    layout_pattern = re.compile(
        rf"(?im)^\s*(?:"
        rf"h[ìi]nh[^\n]{{0,80}}bi[ểe]n\s+s[ốo]|"
        rf"[A-ZĐ]\.\d+[a-z]?\s+bi[ểe]n\s+s[ốo]"
        rf")\s+({code_pattern})"
    )
    visible_codes = {
        re.sub(r"\s+", "", value).upper()
        for value in layout_pattern.findall(page_text)
    }
    visible_codes.update(
        re.sub(r"\s+", "", value).upper()
        for value in re.findall(code_pattern, page_summary, flags=re.IGNORECASE)
    )

    pattern = re.compile(
        r"bi[ểe]n\s+s[ốo]\s+"
        rf"({code_pattern})"
        r"\s*[\u201c\"]([^\u201d\"\n]{2,120})[\u201d\"]",
        re.IGNORECASE,
    )
    signs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in pattern.finditer(page_text):
        code = re.sub(r"\s+", "", match.group(1)).upper()
        base_code = re.sub(r"\([A-Z,]+\)$", "", code)
        if visible_codes and not any(
            code == visible
            or base_code == visible
            or code.startswith(visible)
            or visible.startswith(base_code)
            for visible in visible_codes
        ):
            continue
        name = _clean_text(match.group(2))
        key = f"{code}|{name.lower()}"
        if key in seen:
            continue
        seen.add(key)
        start = max(0, match.start() - 250)
        end = min(len(page_text), match.end() + 700)
        context = _clean_text(page_text[start:end])
        signs.append(
            {
                "code": code,
                "name": name,
                "visual_description": page_summary,
                "visible_text": "",
                "document_context": context,
                "confidence": 0.82,
            }
        )
    return signs


def _merge_document_signs(
    model_signs: list[Any],
    text_signs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    unnamed: list[dict[str, Any]] = []

    for raw in model_signs:
        if not isinstance(raw, dict):
            continue
        sign = dict(raw)
        code = re.sub(r"\s+", "", str(sign.get("code", ""))).upper()
        if code:
            sign["code"] = code
            merged[code] = sign
        else:
            unnamed.append(sign)

    for sign in text_signs:
        code = str(sign.get("code", "")).upper()
        if code in merged:
            existing = merged[code]
            existing_name = str(existing.get("name", "")).strip().lower()
            if existing_name in {
                code.lower(),
                f"biển số {code.lower()}",
                f"bien so {code.lower()}",
            }:
                existing["name"] = sign.get("name", "")
            for field in (
                "visual_description",
                "visible_text",
                "document_context",
            ):
                if not str(existing.get(field, "")).strip():
                    existing[field] = sign.get(field, "")
            existing["confidence"] = max(
                _confidence(existing.get("confidence")),
                _confidence(sign.get("confidence")),
            )
        else:
            merged[code] = sign
    return list(merged.values()) + unnamed


def _visual_record(
    sign: dict[str, Any],
    source: str,
    pdf_page: int,
    printed_page: str,
    side: str,
    image_path: str,
    page_text: str,
    model: str,
) -> dict[str, Any]:
    code = str(sign.get("code", "")).strip()
    name = str(sign.get("name", "")).strip()
    description = str(sign.get("visual_description", "")).strip()
    visible_text = str(sign.get("visible_text", "")).strip()
    document_context = str(sign.get("document_context", "")).strip()
    context = document_context or page_text[:VISUAL_CONTEXT_LIMIT]
    searchable = (
        f"Hinh anh bien bao giao thong. Ma hieu: {code or 'khong ro'}. "
        f"Ten trong tai lieu: {name or 'khong ro'}. "
        f"Mo ta truc quan: {description}. Chu trong hinh: {visible_text}. "
        f"Noi dung tai lieu cung trang: {context}"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "type": "visual",
        "text": searchable,
        "source": source,
        "pdf_page": pdf_page,
        "printed_page": printed_page,
        "spread_side": side,
        "image_path": image_path.replace("\\", "/"),
        "code": code,
        "name": name,
        "visual_description": description,
        "visible_text": visible_text,
        "document_context": context,
        "confidence": _confidence(sign.get("confidence")),
        "vision_model": model,
    }


def _index_visual_document(
    path: Path,
    skipped_regions: set[str] | None = None,
    on_region: Any | None = None,
) -> tuple[int, int]:
    if fitz is None:
        raise RuntimeError(
            "Chua cai PyMuPDF. Hay chay: pip install PyMuPDF"
        )

    skipped_regions = skipped_regions or set()
    output_dir = Path(API.EXTRACTED_IMAGES_DIR) / _source_folder(path.name)
    output_dir.mkdir(parents=True, exist_ok=True)
    record_count = 0
    processed = 0

    with fitz.open(path) as document:
        candidates: list[tuple[int, str, Any, str]] = []
        for pdf_page, page in enumerate(document, start=1):
            for side, clip in _logical_regions(page):
                page_text = _clean_text(page.get_text("text", clip=clip, sort=True))
                if not _candidate_visual_page(page_text):
                    continue
                region_key = f"{pdf_page}:{side}"
                if region_key in skipped_regions:
                    continue
                candidates.append((pdf_page, side, clip, page_text))
        logical_total = len(candidates)
        _set_status(total_pages=logical_total, processed_pages=0)
        _update_job(
            path.name,
            state="running",
            phase="vision",
            message=f"Gemini dang doc {path.name}.",
            current=0,
            total=logical_total,
            percent=0,
            error="",
        )

        for pdf_page, side, clip, page_text in candidates:
            if _is_document_cancelled(path.name):
                raise KnowledgeJobCancelled(path.name)

            processed += 1
            printed_page = _printed_page_number(page_text)
            page_label = (
                f"PDF {pdf_page}, trang in {printed_page or 'khong ro'}, {side}"
            )
            percent = int(processed * 100 / max(logical_total, 1))
            _set_status(
                message=f"Gemini dang doc {path.name} - {page_label}",
                current_file=path.name,
                current_page=pdf_page,
                processed_pages=processed,
            )
            _update_job(
                path.name,
                state="running",
                phase="vision",
                message=f"Gemini dang doc {path.name} - {page_label}",
                current=processed,
                total=logical_total,
                percent=percent,
                visual_records=record_count,
                error="",
            )

            page = document[pdf_page - 1]
            image_bytes, image = _render_region(page, clip)
            image_name = f"pdf_{pdf_page:04d}_{side}.jpg"
            image_file = output_dir / image_name
            image.save(image_file, format="JPEG", quality=88, optimize=True)

            result = vision_client.analyze_document_page(
                image_bytes=image_bytes,
                extracted_text=page_text,
                source=path.name,
                page_label=page_label,
            )
            model = str(result.get("vision_model", ""))
            text_signs = _signs_from_page_text(
                page_text,
                str(result.get("page_summary", "")).strip(),
            )
            signs = _merge_document_signs(
                result.get("signs", []),
                text_signs,
            )
            if not signs:
                generic_summary = str(
                    result.get("page_summary")
                    or result.get("visual_summary")
                    or result.get("summary")
                    or ""
                ).strip()
                if generic_summary:
                    signs = [
                        {
                            "code": "",
                            "name": str(
                                result.get("page_kind")
                                or result.get("image_kind")
                                or "Hinh anh / bang / so do"
                            ).strip(),
                            "visual_description": generic_summary,
                            "visible_text": "",
                            "document_context": page_text,
                            "confidence": float(result.get("confidence", 0) or 0),
                        }
                    ]
            page_records: list[dict[str, Any]] = []
            for sign in signs:
                record = _visual_record(
                    sign=sign,
                    source=path.name,
                    pdf_page=pdf_page,
                    printed_page=printed_page,
                    side=side,
                    image_path=str(image_file),
                    page_text=page_text,
                    model=model,
                )
                if record["visual_description"] or record["code"] or record["name"]:
                    page_records.append(record)
            record_count += len(page_records)
            _update_job(
                path.name,
                state="running",
                phase="vision",
                message=f"Gemini dang doc {path.name} - {page_label}",
                current=processed,
                total=logical_total,
                percent=percent,
                visual_records=record_count,
                error="",
            )
            if on_region:
                on_region(page_records, region_key := f"{pdf_page}:{side}")

    return record_count, processed


def _index_visual_documents(force: bool = False) -> tuple[int, int]:
    manifest = _load_json(VISUAL_MANIFEST_PATH)
    total_records = 0
    total_pages = 0

    for path in _pdf_files():
        if _is_document_cancelled(path.name):
            _update_job(
                path.name,
                state="cancelled",
                phase="cancelled",
                message="Da dung hoc tai lieu.",
                percent=0,
            )
            continue
        signature = _document_signature(path)
        previous = manifest.get(path.name, {})
        if (
            not force
            and previous.get("signature") == signature
            and previous.get("version") == VISION_INDEX_VERSION
            and previous.get("state") == "complete"
        ):
            total_records += int(previous.get("visual_records", 0))
            total_pages += int(previous.get("processed_pages", 0))
            _update_job(
                path.name,
                state="complete",
                phase="complete",
                message=f"Da hoc xong {path.name}.",
                current=int(previous.get("processed_pages", 0)),
                total=int(previous.get("processed_pages", 0)),
                percent=100,
                visual_records=int(previous.get("visual_records", 0)),
            )
            continue

        can_resume = (
            not force
            and previous.get("signature") == signature
            and previous.get("version") == VISION_INDEX_VERSION
            and previous.get("state") == "running"
        )
        if can_resume:
            entry = dict(previous)
            processed_regions = set(entry.get("processed_regions", []))
        else:
            has_old_records = any(
                item.get("source") == path.name and item.get("type") == "visual"
                for item in CORPUS_DATA
            )
            if has_old_records:
                _replace_records(path.name, "visual", [])
            extracted_dir = Path(API.EXTRACTED_IMAGES_DIR) / _source_folder(path.name)
            if extracted_dir.exists():
                shutil.rmtree(extracted_dir)
            processed_regions = set()
            entry = {
                "signature": signature,
                "version": VISION_INDEX_VERSION,
                "state": "running",
                "vision_model": vision_client.primary_model,
                "visual_records": 0,
                "processed_pages": 0,
                "processed_regions": [],
            }
            manifest[path.name] = entry
            _save_json(VISUAL_MANIFEST_PATH, manifest)
            _update_job(
                path.name,
                state="running",
                phase="vision",
                message=f"Bat dau hoc hinh anh: {path.name}",
                current=0,
                total=0,
                percent=0,
                visual_records=0,
            )

        pending_records: list[dict[str, Any]] = []
        pending_regions: list[str] = []

        def flush_pending() -> None:
            if not pending_regions:
                return
            _append_records(list(pending_records))
            entry["visual_records"] = int(entry.get("visual_records", 0)) + len(
                pending_records
            )
            entry["processed_pages"] = int(entry.get("processed_pages", 0)) + len(
                pending_regions
            )
            saved_regions = list(entry.get("processed_regions", []))
            saved_regions.extend(pending_regions)
            entry["processed_regions"] = saved_regions
            manifest[path.name] = entry
            _save_json(VISUAL_MANIFEST_PATH, manifest)
            pending_records.clear()
            pending_regions.clear()

        def checkpoint(
            page_records: list[dict[str, Any]],
            region_key: str,
        ) -> None:
            pending_records.extend(page_records)
            pending_regions.append(region_key)
            if len(pending_regions) >= 5:
                flush_pending()

        try:
            _, processed_pages = _index_visual_document(
                path,
                skipped_regions=processed_regions,
                on_region=checkpoint,
            )
        except KnowledgeJobCancelled:
            entry["state"] = "cancelled"
            manifest[path.name] = entry
            _save_json(VISUAL_MANIFEST_PATH, manifest)
            _update_job(
                path.name,
                state="cancelled",
                phase="cancelled",
                message="Da dung hoc tai lieu.",
                current=0,
                total=0,
                percent=0,
            )
            continue
        flush_pending()

        entry["state"] = "complete"
        manifest[path.name] = entry
        _save_json(VISUAL_MANIFEST_PATH, manifest)
        total_records += int(entry.get("visual_records", 0))
        total_pages += int(entry.get("processed_pages", 0))
        _set_status(visual_records=total_records, processed_pages=total_pages)
        _update_job(
            path.name,
            state="complete",
            phase="complete",
            message=f"Da hoc xong {path.name}.",
            current=int(entry.get("processed_pages", 0)),
            total=int(entry.get("processed_pages", 0)),
            percent=100,
            visual_records=int(entry.get("visual_records", 0)),
        )

    return total_records, total_pages


def _knowledge_worker(force: bool) -> None:
    try:
        cycle_force = force
        while True:
            _set_status(
                state="running",
                message="Dang chuan bi lap chi muc tai lieu...",
                error="",
                current_file="",
                processed_pages=0,
                visual_records=0,
            )
            if cycle_force or text_index_needs_rebuild:
                text_count = rebuild_text_index()
            else:
                update_knowledge_base()
                text_count = sum(
                    1 for item in CORPUS_DATA if item.get("type", "text") == "text"
                )

            visual_count, processed_pages = _index_visual_documents(force=cycle_force)
            if _has_pending_knowledge_documents():
                cycle_force = False
                _set_status(
                    state="running",
                    message="Phat hien tai lieu moi, dang tiep tuc hoc tiep...",
                    error="",
                    current_file="",
                    processed_pages=processed_pages,
                    visual_records=visual_count,
                )
                time.sleep(0.2)
                continue
            time.sleep(0.3)
            if _has_pending_knowledge_documents():
                cycle_force = False
                _set_status(
                    state="running",
                    message="Phat hien tai lieu moi, dang tiep tuc hoc tiep...",
                    error="",
                    current_file="",
                    processed_pages=processed_pages,
                    visual_records=visual_count,
                )
                continue

            _set_status(
                state="complete",
                message=(
                    f"Da hoc xong {text_count} doan van ban va "
                    f"{visual_count} ban ghi hinh anh."
                ),
                current_file="",
                processed_pages=processed_pages,
                visual_records=visual_count,
            )
            break
    except Exception as exc:
        _set_status(
            state="error",
            message="Qua trinh hoc tai lieu bi dung.",
            error=str(exc),
        )
        print(f">>> LOI LAP CHI MUC DA PHUONG THUC: {exc}")


def start_knowledge_indexing(force: bool = False) -> bool:
    global index_worker
    with status_lock:
        if index_worker is not None and index_worker.is_alive():
            return False
        index_worker = threading.Thread(
            target=_knowledge_worker,
            args=(force,),
            daemon=True,
            name="knowledge-indexer",
        )
        index_worker.start()
    return True


def get_knowledge_index_status() -> dict[str, Any]:
    with status_lock:
        status = dict(INDEX_STATUS)
    with lock:
        status["text_records"] = sum(
            1 for item in CORPUS_DATA if item.get("type", "text") == "text"
        )
        status["stored_visual_records"] = sum(
            1 for item in CORPUS_DATA if item.get("type") == "visual"
        )
        status["total_records"] = len(CORPUS_DATA)
    status["text_index_needs_rebuild"] = text_index_needs_rebuild
    status["jobs"] = _knowledge_job_snapshot()
    status["queued_documents"] = len(
        [job for job in status["jobs"] if job.get("state") in {"queued", "running"}]
    )
    status["completed_documents"] = len(_knowledge_completed_files())
    if status.get("state") != "running" and status["queued_documents"]:
        start_knowledge_indexing(force=False)
        status["message"] = "Dang co tai lieu trong hang doi hoc."
    return status


def delete_document(filename: str) -> bool:
    global CORPUS_DATA
    with lock:
        original_count = len(CORPUS_DATA)
        CORPUS_DATA = [
            item for item in CORPUS_DATA if item.get("source") != filename
        ]
        removed_count = original_count - len(CORPUS_DATA)
        _rebuild_index_locked()

    manifest = _load_json(MANIFEST_PATH)
    visual_manifest = _load_json(VISUAL_MANIFEST_PATH)
    manifest.pop(filename, None)
    visual_manifest.pop(filename, None)
    _save_json(MANIFEST_PATH, manifest)
    _save_json(VISUAL_MANIFEST_PATH, visual_manifest)
    with job_lock:
        knowledge_jobs.pop(filename, None)
        _persist_knowledge_jobs_locked()

    extracted_dir = Path(API.EXTRACTED_IMAGES_DIR) / _source_folder(filename)
    if extracted_dir.exists():
        shutil.rmtree(extracted_dir)
    return removed_count > 0


def _source_label(record: dict[str, Any]) -> str:
    source = str(record.get("source", "Tai lieu khong ro"))
    printed = str(record.get("printed_page", "")).strip()
    pdf_page = record.get("pdf_page")
    if printed:
        return f"{source}, trang {printed} (trang PDF {pdf_page})"
    if pdf_page:
        return f"{source}, trang PDF {pdf_page}"
    return source


def _expand_query(query: str) -> str:
    lowered = query.lower()
    expansions = {
        "vượt đèn đỏ": "không chấp hành hiệu lệnh của đèn tín hiệu giao thông",
        "vuot den do": "khong chap hanh hieu lenh cua den tin hieu giao thong",
        "đi ngược chiều": "đi ngược chiều của đường một chiều",
        "di nguoc chieu": "di nguoc chieu cua duong mot chieu",
        "sai làn": "không chấp hành hiệu lệnh chỉ dẫn của biển báo hiệu vạch kẻ đường",
        "sai lan": "khong chap hanh hieu lenh chi dan cua bien bao hieu vach ke duong",
    }
    additions = [value for key, value in expansions.items() if key in lowered]
    return f"{query} {' '.join(additions)}".strip()


def _expand_query(query: str) -> str:
    folded = _normalize_search_text(query)
    additions: list[str] = []

    if any(term in folded for term in ("vuot den do", "den do", "tin hieu giao thong")):
        additions.extend([
            "không chấp hành hiệu lệnh của đèn tín hiệu giao thông",
            "khong chap hanh hieu lenh cua den tin hieu giao thong",
        ])

    if any(term in folded for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu")):
        additions.extend([
            "đi ngược chiều của đường một chiều",
            "đi ngược chiều trên đường có biển Cấm đi ngược chiều",
            "di nguoc chieu cua duong mot chieu",
            "di nguoc chieu tren duong co bien cam di nguoc chieu",
            "P.102 Cấm đi ngược chiều",
        ])

    if any(term in folded for term in ("sai lan", "lan duong", "vach ke")):
        additions.extend([
            "không chấp hành hiệu lệnh chỉ dẫn của biển báo hiệu vạch kẻ đường",
            "khong chap hanh hieu lenh chi dan cua bien bao hieu vach ke duong",
        ])

    if _has_folded_phrase(query, "o to") or any(term in folded for term in ("xe hoi", "xe con", "oto")):
        additions.extend(["người điều khiển xe ô tô", "xe ô tô"])
    if any(term in folded for term in ("xe may", "mo to", "moto", "gan may")):
        additions.extend(["người điều khiển xe mô tô", "xe gắn máy"])

    if any(term in folded for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat")):
        additions.extend([
            "phạt tiền từ",
            "Nghị định 168 xử phạt vi phạm hành chính",
            "người điều khiển xe thực hiện hành vi vi phạm",
        ])

    asks_red_light = any(term in folded for term in ("vuot den do", "den do", "den tin hieu giao thong"))
    asks_reverse = any(term in folded for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu"))
    asks_car = _has_folded_phrase(query, "o to") or any(term in folded for term in ("xe hoi", "xe con", "oto"))
    asks_motorbike = any(term in folded for term in ("xe may", "mo to", "moto", "gan may"))

    if asks_red_light and asks_car:
        additions.extend([
            "Điều 6 khoản 9 điểm b",
            "người điều khiển xe ô tô không chấp hành hiệu lệnh của đèn tín hiệu giao thông",
        ])
    if asks_red_light and asks_motorbike:
        additions.extend([
            "Điều 7 khoản 7 điểm c",
            "người điều khiển xe mô tô xe gắn máy không chấp hành hiệu lệnh của đèn tín hiệu giao thông",
            "phạt tiền từ 4.000.000 đồng đến 6.000.000 đồng",
        ])
    if asks_reverse and asks_car:
        additions.extend([
            "Điều 6 khoản 9 điểm d",
            "người điều khiển xe ô tô đi ngược chiều của đường một chiều",
        ])
    if asks_reverse and asks_motorbike:
        additions.extend([
            "Điều 7 khoản 7 điểm a",
            "người điều khiển xe mô tô xe gắn máy đi ngược chiều của đường một chiều",
        ])

    return f"{query} {' '.join(additions)}".strip()


def _retrieve(
    query: str,
    limit: int = 12,
    prefer_visual: bool = False,
) -> list[dict[str, Any]]:
    if not CORPUS_DATA:
        return []
    search_query = _expand_query(query)
    pool_size = min(max(limit * 3, 30), len(CORPUS_DATA))

    def bm25_candidates() -> list[dict[str, Any]]:
        if bm25_index is None:
            return []
        lexical_scores = bm25_index.get_scores(_tokenize(search_query))
        lexical_indices = np.argsort(lexical_scores)[-pool_size:][::-1]
        max_lexical = float(max(lexical_scores)) if len(lexical_scores) else 0.0
        results: list[dict[str, Any]] = []
        for index in lexical_indices:
            score = float(lexical_scores[index])
            if score <= 0:
                continue
            item = dict(CORPUS_DATA[int(index)])
            item["_corpus_index"] = int(index)
            item["retrieval_score"] = 0.0
            item["bm25_score"] = score / max_lexical if max_lexical > 0 else 0.0
            results.append(item)
        return results

    try:
        if faiss_index is None:
            raise RuntimeError("FAISS index chua san sang.")
        query_embedding = _get_embedder().encode(
            [search_query],
            normalize_embeddings=True,
        )
        query_embedding = np.asarray(query_embedding, dtype=np.float32)
    except Exception as exc:
        print(f">>> KHONG DUNG DUOC EMBEDDING, CHUYEN SANG BM25: {exc}")
        candidates = bm25_candidates()
    else:
        with lock:
            distances, indices = faiss_index.search(query_embedding, k=pool_size)
            candidate_map: dict[int, dict[str, Any]] = {}
            for distance, index in zip(distances[0], indices[0]):
                if index < 0 or index >= len(CORPUS_DATA):
                    continue
                item = dict(CORPUS_DATA[index])
                item["_corpus_index"] = int(index)
                item["retrieval_score"] = float(distance)
                candidate_map[int(index)] = item

            if bm25_index is not None:
                lexical_scores = bm25_index.get_scores(_tokenize(search_query))
                lexical_indices = np.argsort(lexical_scores)[-pool_size:][::-1]
                max_lexical = (
                    float(max(lexical_scores)) if len(lexical_scores) else 0.0
                )
                for index in lexical_indices:
                    score = float(lexical_scores[index])
                    if score <= 0:
                        continue
                    item = candidate_map.setdefault(
                        int(index),
                        dict(CORPUS_DATA[int(index)]),
                    )
                    item["_corpus_index"] = int(index)
                    item["bm25_score"] = (
                        score / max_lexical if max_lexical > 0 else 0.0
                    )
            candidates = list(candidate_map.values())

    folded_search = _normalize_search_text(search_query)
    should_anchor_scan = any(
        term in folded_search
        for term in (
            "muc phat",
            "phat tien",
            "phat bao nhieu",
            "bao nhieu tien",
            "vuot den do",
            "nguoc chieu",
            "xe may",
            "mo to",
            " o to ",
        )
    )
    if should_anchor_scan:
        existing_indices = {
            int(item["_corpus_index"])
            for item in candidates
            if isinstance(item.get("_corpus_index"), int)
        }
        anchors: list[tuple[float, int, dict[str, Any]]] = []
        for index, record in enumerate(CORPUS_DATA):
            if index in existing_indices or record.get("type", "text") != "text":
                continue
            item = dict(record)
            item["_corpus_index"] = index
            context_text = _context_for_candidate(item, max_chars=12000)
            folded_context = _normalize_search_text(context_text)
            if "den tin hieu" in folded_search and not (
                "den tin hieu" in folded_context or "khong chap hanh" in folded_context
            ):
                continue
            if "nguoc chieu" in folded_search and "nguoc chieu" not in folded_context:
                continue
            if _query_mentions_motorbike_vehicle(search_query) and not (
                "dieu 7" in folded_context
                or "xe mo to" in folded_context
                or "xe gan may" in folded_context
            ):
                continue
            if _has_folded_phrase(folded_search, "o to") and not (
                "dieu 6" in folded_context
                or "xe o to" in folded_context
            ):
                continue
            anchor_score = _intent_match_score(
                search_query,
                context_text,
                str(item.get("source", "")),
            )
            if anchor_score >= 1.5:
                anchors.append((anchor_score, index, item))
        anchors.sort(key=lambda value: value[0], reverse=True)
        for anchor_score, _index, item in anchors[:12]:
            item["retrieval_score"] = 0.0
            item["bm25_score"] = 0.0
            item["anchor_score"] = anchor_score
            candidates.append(item)

    exact_anchor_specs = []
    if "den tin hieu" in folded_search and "xe may" in folded_search:
        exact_anchor_specs.append(("dieu 7", "4 000 000", "6 000 000", "den tin hieu"))
    if "den tin hieu" in folded_search and _has_folded_phrase(folded_search, "o to"):
        exact_anchor_specs.append(("dieu 6", "18 000 000", "20 000 000", "den tin hieu"))
    if "nguoc chieu" in folded_search and "xe may" in folded_search:
        exact_anchor_specs.append(("dieu 7", "4 000 000", "6 000 000", "nguoc chieu"))
    if "nguoc chieu" in folded_search and _has_folded_phrase(folded_search, "o to"):
        exact_anchor_specs.append(("dieu 6", "18 000 000", "20 000 000", "nguoc chieu"))

    if exact_anchor_specs:
        existing_by_index = {
            int(item["_corpus_index"]): item
            for item in candidates
            if isinstance(item.get("_corpus_index"), int)
        }
        for index, record in enumerate(CORPUS_DATA):
            if record.get("type", "text") != "text":
                continue
            item = existing_by_index.get(index, dict(record))
            item["_corpus_index"] = index
            context_text = _context_for_candidate(item, max_chars=12000)
            folded_context = _normalize_search_text(context_text)
            folded_record = _normalize_search_text(_record_text(item))
            if not any(spec[1] in folded_record and spec[2] in folded_record for spec in exact_anchor_specs):
                continue
            if any(all(part in folded_context for part in spec) for spec in exact_anchor_specs):
                item["retrieval_score"] = 0.0
                item["bm25_score"] = 0.0
                item["anchor_score"] = 8.0
                if index not in existing_by_index:
                    candidates.append(item)
                    existing_by_index[index] = item
                if len([c for c in candidates if c.get("anchor_score") == 8.0]) >= 4:
                    break

    if not candidates:
        return []

    def rank_without_cross_encoder() -> None:
        identifiers = _query_identifiers(search_query)
        for item in candidates:
            vector_score = max(0.0, float(item.get("retrieval_score", 0.0)))
            lexical_score = float(item.get("bm25_score", 0.0))
            record_text = _record_text(item)
            scoring_text = record_text
            folded_query = _normalize_search_text(search_query)
            if any(
                term in folded_query
                for term in (
                    "muc phat",
                    "phat tien",
                    "phat bao nhieu",
                    "bao nhieu tien",
                    "o to",
                    "xe may",
                    "mo to",
                    "nguoc chieu",
                    "vuot den do",
                )
            ):
                scoring_text = _context_for_candidate(item, max_chars=12000)
            coverage_score = _lexical_coverage(search_query, record_text)
            intent_score = _intent_match_score(
                search_query,
                scoring_text,
                str(item.get("source", "")),
            )
            record_upper = record_text.upper()
            identifier_bonus = (
                0.9
                if identifiers
                and any(identifier in record_upper for identifier in identifiers)
                else 0.0
            )
            visual_bonus = (
                0.35 if prefer_visual and item.get("type") == "visual" else 0.0
            )
            item["combined_score"] = (
                (0.25 * vector_score)
                + (0.50 * lexical_score)
                + (0.25 * coverage_score)
                + intent_score
                + float(item.get("anchor_score", 0.0))
                + identifier_bonus
                + visual_bonus
            )
        candidates.sort(key=lambda item: item["combined_score"], reverse=True)

    active_reranker = _get_reranker()
    if active_reranker is None:
        rank_without_cross_encoder()
        return candidates[:5]

    pairs = [[search_query, _record_text(item)[:3500]] for item in candidates]
    try:
        scores = active_reranker.predict(pairs)
        for item, score in zip(candidates, scores):
            item["rerank_score"] = float(score)
            item["combined_score"] = float(score) + (
                0.35 if prefer_visual and item.get("type") == "visual" else 0.0
            )
        candidates.sort(key=lambda item: item["combined_score"], reverse=True)
    except Exception as exc:
        print(f">>> RERANKER GAP LOI, DUNG HYBRID SEARCH: {exc}")
        rank_without_cross_encoder()
    return candidates[:5]


def _context_for_candidate(
    candidate: dict[str, Any],
    max_chars: int = 10000,
) -> str:
    """Join adjacent chunks so clauses split at chunk boundaries stay together."""
    if candidate.get("type", "text") != "text":
        matching = [
            item
            for item in CORPUS_DATA
            if (
                item.get("type", "text") == "text"
                and item.get("source") == candidate.get("source")
                and item.get("pdf_page") == candidate.get("pdf_page")
                and item.get("spread_side") == candidate.get("spread_side")
            )
        ]
    else:
        chunk_index = candidate.get("chunk_index")
        matching = [
            item
            for item in CORPUS_DATA
            if (
                item.get("type", "text") == "text"
                and item.get("source") == candidate.get("source")
                and item.get("pdf_page") == candidate.get("pdf_page")
                and item.get("spread_side") == candidate.get("spread_side")
                and isinstance(item.get("chunk_index"), int)
                and isinstance(chunk_index, int)
                and abs(item["chunk_index"] - chunk_index) <= 3
            )
        ]

    if not matching:
        context = _record_text(candidate)[:max_chars]
    else:
        matching.sort(key=lambda item: int(item.get("chunk_index", 0)))
        parts: list[str] = []
        current_length = 0
        for item in matching:
            text = _record_text(item)
            if not text or text in parts:
                continue
            if parts and current_length + len(text) > max_chars:
                break
            parts.append(text)
            current_length += len(text)
        context = "\n\n".join(parts)[:max_chars]

    # A legal article often starts one or two PDF pages before the matching
    # clause. Recover its nearest heading so Gemini can cite Dieu/Khoan.
    corpus_index = candidate.get("_corpus_index")
    has_article_heading = bool(
        re.search(r"(?m)^\s*Điều\s+\d+[^\n]*", context)
    )
    if isinstance(corpus_index, int) and not has_article_heading:
        start = max(0, corpus_index - 24)
        for index in range(corpus_index, start - 1, -1):
            item = CORPUS_DATA[index]
            if item.get("source") != candidate.get("source"):
                continue
            headings = re.findall(
                r"(?m)^\s*(Điều\s+\d+[^\n]*)",
                _record_text(item),
            )
            if headings:
                context = f"[DIEU LIEN QUAN: {headings[-1].strip()}]\n{context}"
                break
    return context[:max_chars]


def _context_for_candidate(
    candidate: dict[str, Any],
    max_chars: int = 14000,
) -> str:
    """Join nearby chunks and recover the nearest legal article heading."""
    if candidate.get("type", "text") != "text":
        matching = [
            item
            for item in CORPUS_DATA
            if (
                item.get("type", "text") == "text"
                and item.get("source") == candidate.get("source")
                and item.get("pdf_page") == candidate.get("pdf_page")
                and item.get("spread_side") == candidate.get("spread_side")
            )
        ]
    else:
        chunk_index = candidate.get("chunk_index")
        pdf_page = candidate.get("pdf_page")
        matching = [
            item
            for item in CORPUS_DATA
            if (
                item.get("type", "text") == "text"
                and item.get("source") == candidate.get("source")
                and (
                    item.get("pdf_page") == candidate.get("pdf_page")
                    or (
                        isinstance(item.get("pdf_page"), int)
                        and isinstance(pdf_page, int)
                        and abs(item["pdf_page"] - pdf_page) <= 1
                    )
                )
                and item.get("spread_side") == candidate.get("spread_side")
                and isinstance(item.get("chunk_index"), int)
                and isinstance(chunk_index, int)
                and (
                    item.get("pdf_page") != candidate.get("pdf_page")
                    or abs(item["chunk_index"] - chunk_index) <= 3
                )
            )
        ]

    if not matching:
        context = _record_text(candidate)[:max_chars]
    else:
        matching.sort(
            key=lambda item: (
                int(item.get("pdf_page", 0) or 0),
                int(item.get("chunk_index", 0)),
            )
        )
        parts: list[str] = []
        current_length = 0
        for item in matching:
            text = _record_text(item)
            if not text or text in parts:
                continue
            if parts and current_length + len(text) > max_chars:
                break
            parts.append(text)
            current_length += len(text)
        context = "\n\n".join(parts)[:max_chars]

    article_pattern = r"(?m)^\s*((?:Điều|Dieu|Ðiều|Äiá»u)\s+\d+[^\n]*)"
    corpus_index = candidate.get("_corpus_index")
    has_article_heading = bool(re.search(article_pattern, context))
    if isinstance(corpus_index, int) and not has_article_heading:
        start = max(0, corpus_index - 40)
        for index in range(corpus_index, start - 1, -1):
            item = CORPUS_DATA[index]
            if item.get("source") != candidate.get("source"):
                continue
            headings = re.findall(article_pattern, _record_text(item))
            if headings:
                context = f"[DIEU LIEN QUAN: {headings[-1].strip()}]\n{context}"
                break
    if isinstance(corpus_index, int):
        article_start = None
        start = max(0, corpus_index - 60)
        for index in range(corpus_index, start - 1, -1):
            item = CORPUS_DATA[index]
            if item.get("source") != candidate.get("source"):
                continue
            folded_text = _normalize_search_text(_record_text(item))
            if re.search(r"\bdieu\s+\d+\b", folded_text):
                article_start = index
                break
        if article_start is not None:
            article_end = min(len(CORPUS_DATA), article_start + 60)
            for index in range(article_start + 1, article_end):
                item = CORPUS_DATA[index]
                if item.get("source") != candidate.get("source"):
                    break
                folded_text = _normalize_search_text(_record_text(item))
                if re.search(r"\bdieu\s+\d+\b", folded_text):
                    article_end = index
                    break
            article_parts: list[str] = []
            current_length = 0
            for item in CORPUS_DATA[article_start:article_end]:
                if item.get("source") != candidate.get("source"):
                    break
                text = _record_text(item)
                if not text:
                    continue
                if article_parts and current_length + len(text) > max_chars:
                    break
                article_parts.append(text)
                current_length += len(text)
            if article_parts:
                context = "\n\n".join(article_parts)
        local_start = max(0, corpus_index - 5)
        local_end = min(len(CORPUS_DATA), corpus_index + 6)
        local_parts: list[str] = []
        heading = ""
        for index in range(corpus_index, max(0, corpus_index - 80) - 1, -1):
            item = CORPUS_DATA[index]
            if item.get("source") != candidate.get("source"):
                continue
            text = _record_text(item)
            folded_text = _normalize_search_text(text)
            if re.search(r"\bdieu\s+\d+\b", folded_text):
                heading = text
                break
        if heading:
            local_parts.append(heading)
        for item in CORPUS_DATA[local_start:local_end]:
            if item.get("source") != candidate.get("source"):
                continue
            text = _record_text(item)
            if text and text not in local_parts:
                local_parts.append(text)
        if local_parts:
            context = "\n\n".join(local_parts)
    return context[:max_chars]


def _vision_search_text(vision: dict[str, Any]) -> str:
    parts = [
        str(vision.get("summary", "")),
        str(vision.get("page_summary", "")),
        str(vision.get("visual_summary", "")),
        str(vision.get("search_query", "")),
        str(vision.get("page_kind", "")),
        str(vision.get("image_kind", "")),
    ]
    for item in vision.get("objects", []):
        if not isinstance(item, dict):
            continue
        parts.extend(
            [
                str(item.get("candidate_code", "")),
                str(item.get("candidate_name", "")),
                str(item.get("shape", "")),
                " ".join(str(color) for color in item.get("colors", [])),
                str(item.get("symbols", "")),
                str(item.get("visible_text", "")),
            ]
        )
    search_text = " ".join(part.strip() for part in parts if part and part.strip())
    folded = __import__('unicodedata').normalize("NFD", search_text.casefold())
    folded = "".join(
        char for char in folded if __import__('unicodedata').category(char) != "Mn"
    ).replace("đ", "d")
    if (
        "p.102" not in folded
        and "tron" in folded
        and "do" in folded
        and (
            "vach trang" in folded
            or "vach ngang trang" in folded
            or "duong ke ngang trang" in folded
            or "duong ngang trang" in folded
            or "thanh ngang trang" in folded
            or "ngang trang" in folded
        )
    ):
        search_text = (
            "P.102 Cấm đi ngược chiều biển tròn nền đỏ có vạch trắng ngang "
            f"{search_text}"
        )
    return search_text


def _plain_text_answer(text: str) -> str:
    """Remove Markdown markers because the chat UI displays plain text."""
    text = text.replace("\r\n", "\n")
    text = __import__('re').sub(r"(?m)^\s*#{1,6}\s*", "", text)
    text = __import__('re').sub(r"(?m)^(\s*)[*+]\s+", r"\1- ", text)
    text = __import__('re').sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = __import__('re').sub(r"__(.*?)__", r"\1", text)
    text = __import__('re').sub(r"(?<!\*)\*([^\*\n]+)\*(?!\*)", r"\1", text)
    text = __import__('re').sub(r"(?<!_)_([^_\n]+)_(?!_)", r"\1", text)
    text = __import__('re').sub(r"`([^`\n]+)`", r"\1", text)
    text = __import__('re').sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _is_greeting(query: str) -> bool:
    q = query.lower()
    greetings = [
        "xin chào", "chào bạn", "hello", "hi chatbot", "hey chatbot", 
        "bạn là ai", "bạn tên gì", "cảm ơn", "thank you", 
        "tạm biệt", "bye", "bạn có thể giúp gì", "bạn làm được gì"
    ]
    # If the user query is very short (<50 chars) and contains any of the keywords
    if len(q) < 50 and any(g in q for g in greetings):
        return True
    return False

_GREETING_RESPONSE = (
    "Xin chào! Tôi là trợ lý AI SmartTraffic, chuyên hỗ trợ tra cứu luật "
    "giao thông đường bộ, ý nghĩa biển báo, quy định xử phạt và các vấn đề "
    "liên quan đến an toàn giao thông.\n\n"
    "Bạn có thể hỏi tôi bất cứ điều gì, ví dụ:\n"
    "- \"Biển P.102 có ý nghĩa gì?\"\n"
    "- \"Thời hạn giấy phép lái xe hạng B là bao lâu?\"\n"
    "- Gửi ảnh biển báo và hỏi \"Đây là biển gì?\"\n\n"
    "Tôi sẵn sàng giúp bạn!"
)


def _build_history_context(chat_history: list[dict] | None) -> str:
    """Build a short conversation context from recent chat history."""
    if not chat_history:
        return ""
    recent = chat_history[-6:]
    lines = []
    for msg in recent:
        role = msg.get("role", "")
        text = msg.get("text", "").strip()
        if not text:
            continue
        if role == "user":
            lines.append(f"Nguoi dung: {text[:300]}")
        elif role == "bot":
            lines.append(f"Tro ly: {text[:300]}")
    return "\n".join(lines)


def _resolve_reference(user_query: str, chat_history: list[dict] | None) -> str:
    """If the user query contains vague references like 'biển đó', 'cái đó',
    try to resolve them using recent chat history."""
    vague_patterns = __import__('re').compile(
        r"(bi[eể]n\s+[dđ][oó]|c[aá]i\s+[dđ][oó]|[dđ]i[eề]u\s+[dđ][oó]"
        r"|lu[aậ]t\s+[dđ][oó]|quy\s+[dđ][iị]nh\s+[dđ][oó]|n[oó]|v[eề]\s+n[oó]"
        r"|th[eê]m\s+v[eề]|chi\s+ti[eế]t\s+h[oơ]n|gi[aả]i\s+th[ií]ch\s+th[eê]m"
        r"|c[uụ]\s+th[eể]\s+h[oơ]n)",
        __import__('re').IGNORECASE,
    )
    if not vague_patterns.search(user_query):
        return user_query
    if not chat_history:
        return user_query

    # Find the last meaningful topic from conversation
    for msg in reversed(chat_history[-6:]):
        text = msg.get("text", "").strip()
        role = msg.get("role", "")
        if not text:
            continue
        # Look for sign codes like P.117, I.423, R.302, W.239
        sign_match = re.search(
            r"[PIRW]\.\d{3}[a-z]?"
            r"|bi[eể]n\s+s[oố]\s+[PIRW]\.\d{3}"
            r"|bi[eể]n\s+[\"\u201c]([^\"\u201d]+)[\"\u201d]",
            text, re.IGNORECASE,
        )
        if sign_match:
            topic = sign_match.group(0)
            resolved = f"{user_query} (Ngữ cảnh: đang nói về {topic})"
            print(f">>> RESOLVE REFERENCE: '{user_query}' -> '{resolved}'")
            return resolved
        # Look for any quoted sign name
        name_match = re.search(
            r"[\"\u201c]([^\"\u201d]{3,50})[\"\u201d]", text
        )
        if name_match and role in ("user", "bot"):
            topic = name_match.group(1)
            resolved = f"{user_query} (Ngữ cảnh: đang nói về \"{topic}\")"
            print(f">>> RESOLVE REFERENCE: '{user_query}' -> '{resolved}'")
            return resolved
    return user_query


def _history_topic_hint(chat_history: list[dict] | None) -> str:
    if not chat_history:
        return ""

    for msg in reversed(chat_history[-8:]):
        text = str(msg.get("text", "") or "").strip()
        if not text:
            continue
        folded = _normalize_search_text(text)
        topics: list[str] = []

        if any(term in folded for term in ("vuot den do", "den tin hieu", "den do", "khong chap hanh hieu lenh cua den")):
            topics.append(
                "hành vi vượt đèn đỏ / không chấp hành hiệu lệnh của đèn tín hiệu giao thông"
            )
        if any(term in folded for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu")):
            topics.append(
                "hành vi đi ngược chiều của đường một chiều hoặc đường có biển Cấm đi ngược chiều"
            )
        if any(term in folded for term in ("sai lan", "lan duong", "vach ke")):
            topics.append("hành vi đi sai làn hoặc không chấp hành vạch kẻ đường")
        if any(term in folded for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat")):
            topics.append("mức phạt tiền")
        if any(term in folded for term in ("bien bao", "bien p.", "p.102", "p.103", "p.117")):
            topics.append("ý nghĩa hoặc quy định liên quan đến biển báo giao thông")

        if topics:
            return "; ".join(dict.fromkeys(topics))
    return ""


def _query_mentions_motorbike_lane(text: str) -> bool:
    folded = _normalize_search_text(text)
    return any(
        phrase in folded
        for phrase in (
            "lan xe may",
            "lan danh cho xe may",
            "phan duong xe may",
            "phan duong danh cho xe may",
            "di nham vao lan xe may",
            "di vao lan xe may",
        )
    )


def _query_mentions_motorbike_vehicle(text: str) -> bool:
    folded = _normalize_search_text(text)
    if _query_mentions_motorbike_lane(text) and (
        _has_folded_phrase(text, "o to") or any(term in folded for term in ("xe hoi", "xe con", "oto"))
    ):
        return False
    return any(term in folded for term in ("xe may", "mo to", "moto", "gan may"))


def _resolve_reference(user_query: str, chat_history: list[dict] | None) -> str:
    folded = _normalize_search_text(user_query)
    followup_markers = (
        "thi sao",
        "the nao",
        "nhu the nao",
        "con",
        "con doi voi",
        "doi voi",
        "neu la",
        "truong hop",
        "vay",
        "vay con",
        "muc phat nay",
        "phat bao nhieu",
    )
    asks_vehicle_switch = any(
        term in folded
        for term in (
            "xe may",
            "mo to",
            "moto",
            "gan may",
            "o to",
            "xe hoi",
            "xe con",
            "oto",
            "xe dap",
            "xe may chuyen dung",
        )
    )
    is_short_followup = len(folded.split()) <= 10 and (
        any(marker in folded for marker in followup_markers) or asks_vehicle_switch
    )

    if is_short_followup:
        topic_hint = _history_topic_hint(chat_history)
        if topic_hint:
            resolved = (
                f"{user_query}. Ngữ cảnh câu hỏi trước: {topic_hint}. "
                "Hãy trả lời đúng theo loại phương tiện hoặc trường hợp người dùng vừa nêu."
            )
            print(f">>> RESOLVE FOLLOWUP: '{user_query}' -> '{resolved}'")
            return resolved

    return user_query


def _history_topic_hint(chat_history: list[dict] | None) -> str:
    if not chat_history:
        return ""

    for msg in reversed(chat_history[-10:]):
        text = str(msg.get("text", "") or "").strip()
        if not text:
            continue
        folded = _normalize_search_text(text)
        topics: list[str] = []

        asks_car = (
            _has_folded_phrase(text, "o to")
            or any(term in folded for term in ("xe hoi", "xe con", "oto"))
        )
        asks_motorbike = any(term in folded for term in ("xe may", "mo to", "moto", "gan may"))

        if any(term in folded for term in ("sai lan", "lan duong", "phan duong", "vach ke")):
            if asks_car or "dieu 6" in folded:
                topics.append(
                    "xe o to di khong dung phan duong hoac lan duong quy dinh; "
                    "hanh vi tai Dieu 6 khoan 5 diem b; "
                    "doi chieu tru diem tai Dieu 6 khoan 16 diem a; "
                    "tru 02 diem giay phep lai xe"
                )
            elif asks_motorbike or "dieu 7" in folded:
                topics.append(
                    "xe mo to xe gan may di sai lan hoac khong chap hanh vach ke duong; "
                    "can doi chieu muc phat va tru diem theo Dieu 7"
                )
            else:
                topics.append("hanh vi di sai lan, khong dung phan duong hoac lan duong quy dinh")

        if any(term in folded for term in ("vuot den do", "den tin hieu", "den do", "khong chap hanh hieu lenh cua den")):
            topics.append("hanh vi vuot den do / khong chap hanh hieu lenh cua den tin hieu giao thong")
        if any(term in folded for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu")):
            topics.append("hanh vi di nguoc chieu cua duong mot chieu hoac duong co bien Cam di nguoc chieu")
        if any(term in folded for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat")):
            topics.append("muc phat tien")
        if any(term in folded for term in ("tru diem", "02 diem", "2 diem", "giay phep lai xe")):
            topics.append("tru diem giay phep lai xe")
        if any(term in folded for term in ("bien bao", "bien p", "p 102", "p 103", "p 117")):
            topics.append("y nghia hoac quy dinh lien quan den bien bao giao thong")

        if topics:
            return "; ".join(dict.fromkeys(topics))
    return ""


def _resolve_reference(user_query: str, chat_history: list[dict] | None) -> str:
    folded = _normalize_search_text(user_query)
    followup_markers = (
        "thi sao",
        "the nao",
        "nhu the nao",
        "con",
        "con doi voi",
        "doi voi",
        "neu la",
        "truong hop",
        "vay",
        "vay con",
        "muc phat nay",
        "phat bao nhieu",
    )
    verification_markers = (
        "kiem tra",
        "kiem chung",
        "doi chieu",
        "co chinh xac",
        "chinh xac khong",
        "co dung",
        "dung khong",
        "dung la",
        "that khong",
    )
    asks_vehicle_switch = any(
        term in folded
        for term in (
            "xe may",
            "mo to",
            "moto",
            "gan may",
            "o to",
            "xe hoi",
            "xe con",
            "oto",
            "xe dap",
            "xe may chuyen dung",
        )
    )
    asks_point_check = any(term in folded for term in ("tru diem", "giay phep lai xe", "2 diem", "02 diem"))
    is_short_followup = len(folded.split()) <= 10 and (
        any(marker in folded for marker in followup_markers) or asks_vehicle_switch
    )
    is_verification_followup = (
        asks_point_check
        or any(marker in folded for marker in verification_markers)
    ) and chat_history

    if is_short_followup or is_verification_followup:
        topic_hint = _history_topic_hint(chat_history)
        if topic_hint:
            resolved = (
                f"{user_query}. Ngu canh cau hoi truoc: {topic_hint}. "
                "Hay tra loi bang cach doi chieu lai dung hanh vi, loai phuong tien, dieu, khoan, diem trong tai lieu."
            )
            print(f">>> RESOLVE FOLLOWUP: '{user_query}' -> '{resolved}'")
            return resolved

    return user_query


def _expand_query(query: str) -> str:
    folded = _normalize_search_text(query)
    additions: list[str] = []

    asks_red_light = any(term in folded for term in ("vuot den do", "den do", "den tin hieu giao thong"))
    asks_reverse = any(term in folded for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu"))
    asks_wrong_lane = any(term in folded for term in ("sai lan", "lan duong", "phan duong", "vach ke", "di nham", "nham vao lan")) or _query_mentions_motorbike_lane(query)
    asks_points = any(term in folded for term in ("tru diem", "giay phep lai xe", "02 diem", "2 diem"))
    asks_car = _has_folded_phrase(query, "o to") or any(term in folded for term in ("xe hoi", "xe con", "oto"))
    asks_motorbike = _query_mentions_motorbike_vehicle(query)
    asks_penalty = any(term in folded for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat", "phai chiu", "muc phai"))

    if asks_red_light:
        additions.extend([
            "khong chap hanh hieu lenh cua den tin hieu giao thong",
            "den tin hieu giao thong",
        ])
    if asks_reverse:
        additions.extend([
            "di nguoc chieu cua duong mot chieu",
            "di nguoc chieu tren duong co bien Cam di nguoc chieu",
            "P.102 Cam di nguoc chieu",
        ])
    if asks_wrong_lane:
        additions.extend([
            "di khong dung phan duong hoac lan duong quy dinh",
            "khong chap hanh hieu lenh chi dan cua bien bao hieu vach ke duong",
        ])
    if asks_car:
        additions.extend(["nguoi dieu khien xe o to", "xe o to", "Dieu 6"])
    if asks_motorbike:
        additions.extend(["nguoi dieu khien xe mo to", "xe gan may", "Dieu 7"])
    if asks_penalty:
        additions.extend([
            "phat tien tu",
            "Nghi dinh 168 xu phat vi pham hanh chinh",
            "nguoi dieu khien xe thuc hien hanh vi vi pham",
        ])
    if asks_points:
        additions.extend([
            "Ngoai viec bi ap dung hinh thuc xu phat nguoi dieu khien xe thuc hien hanh vi vi pham con bi tru diem giay phep lai xe",
            "khoan 16 tru diem giay phep lai xe",
            "02 diem giay phep lai xe",
        ])
    if asks_wrong_lane and asks_car:
        additions.extend([
            "Dieu 6 khoan 5 diem b di khong dung phan duong hoac lan duong quy dinh",
            "Dieu 6 khoan 16 diem a diem b khoan 5 bi tru diem giay phep lai xe 02 diem",
        ])
    if asks_red_light and asks_car:
        additions.extend([
            "Dieu 6 khoan 9 diem b",
            "nguoi dieu khien xe o to khong chap hanh hieu lenh cua den tin hieu giao thong",
        ])
    if asks_red_light and asks_motorbike:
        additions.extend([
            "Dieu 7 khoan 7 diem c",
            "nguoi dieu khien xe mo to xe gan may khong chap hanh hieu lenh cua den tin hieu giao thong",
            "phat tien tu 4.000.000 dong den 6.000.000 dong",
        ])
    if asks_reverse and asks_car:
        additions.extend([
            "Dieu 6 khoan 9 diem d",
            "nguoi dieu khien xe o to di nguoc chieu cua duong mot chieu",
        ])
    if asks_reverse and asks_motorbike:
        additions.extend([
            "Dieu 7 khoan 7 diem a",
            "nguoi dieu khien xe mo to xe gan may di nguoc chieu cua duong mot chieu",
        ])

    return f"{query} {' '.join(additions)}".strip()


def _intent_match_score(query: str, document: str, source: str = "") -> float:
    q = _normalize_search_text(query)
    body = _normalize_search_text(document)
    d = _normalize_search_text(f"{source} {document}")
    score = 0.0

    asks_penalty = any(
        term in q
        for term in ("muc phat", "phat tien", "phat bao nhieu", "bao nhieu tien", "xu phat")
    )
    asks_points = any(term in q for term in ("tru diem", "giay phep lai xe", "02 diem", "2 diem"))
    asks_wrong_lane = any(term in q for term in ("sai lan", "lan duong", "phan duong", "vach ke", "di nham", "nham vao lan")) or _query_mentions_motorbike_lane(query)
    asks_car = _has_folded_phrase(query, "o to") or any(term in q for term in ("xe hoi", "xe con", "oto"))
    asks_motorbike = _query_mentions_motorbike_vehicle(query)
    point_penalty_table = (
        "ngoai viec bi ap dung hinh thuc xu phat" in body
        and "bi tru diem giay phep lai xe nhu sau" in body
    )
    driver_point_table = (
        "nguoi dieu khien xe thuc hien hanh vi vi pham con bi tru diem giay phep lai xe nhu sau" in body
    )

    if asks_penalty and any(term in d for term in ("phat tien tu", "nghi dinh 168", "xu phat vi pham")):
        score += 0.55
    if asks_points:
        if "tru diem giay phep lai xe" in body:
            score += 1.35
        if driver_point_table:
            score += 3.0
        if driver_point_table and "ngoai viec bi ap dung hinh thuc xu phat" in body[:220]:
            score += 3.0
        if "khoan 16" in body and ("02 diem" in body or "2 diem" in body):
            score += 1.25
        if point_penalty_table and not driver_point_table:
            score -= 3.0
        if not driver_point_table and any(term in body for term in ("trinh tu thu tuc", "tham quyen tru diem", "tam giu", "du lieu ve diem tru")):
            score -= 4.0
        if "nghi dinh 168" not in d and "tru diem giay phep lai xe" not in body:
            score -= 2.0
    if asks_wrong_lane and asks_car:
        if "dieu 6" in body and "khoan 5" in body and "diem b" in body:
            score += 1.15
        if ("dieu 6" in body or "dieu nay" in body) and "khoan 16" in body and ("02 diem" in body or "2 diem" in body):
            score += 1.65
        if driver_point_table and "khoan 5" in body and "diem b" in body and ("02 diem" in body or "2 diem" in body):
            score += 2.5
        if "di khong dung phan duong" in d or "lan duong quy dinh" in d:
            score += 0.75
    if asks_car and any(term in d for term in ("xe o to", "nguoi dieu khien xe o to", "dieu 6")):
        score += 0.75
    if asks_motorbike and any(term in d for term in ("xe mo to", "xe gan may", "nguoi dieu khien xe mo to", "nguoi dieu khien xe mo")):
        score += 0.75
    if asks_motorbike and any(term in d for term in ("dieu 7", "xe tuong tu xe mo to")):
        score += 0.75
    is_target_car_point_context = (
        asks_points
        and asks_car
        and driver_point_table
        and ("02 diem" in body or "2 diem" in body)
        and "khoan 5" in body
        and "diem b" in body
    )
    if asks_car and not is_target_car_point_context and any(term in body for term in ("xe mo to", "xe gan may", "xe may chuyen dung", "nguoi dieu khien xe mo", "dieu 7")):
        score -= 2.8
    if asks_car and not is_target_car_point_context and "4 000 000" in body and "6 000 000" in body:
        score -= 2.0
    if asks_motorbike and any(
        term in d
        for term in (
            "xe o to",
            "nguoi dieu khien xe o to",
            "dieu 6",
            "xe may chuyen dung",
            "xe dap",
            "xe dap may",
            "nguoi di bo",
            "xe tho so",
            "dieu 8",
            "dieu 9",
            "dieu 10",
        )
    ):
        score -= 2.8
    if asks_motorbike and "18 000 000" in d and "20 000 000" in d:
        score -= 2.0

    if any(term in q for term in ("nguoc chieu", "duong mot chieu", "cam di nguoc chieu")):
        if "di nguoc chieu cua duong mot chieu" in d:
            score += 1.15
        if "di nguoc chieu tren duong co bien" in d or "cam di nguoc chieu" in d:
            score += 0.85

    if any(term in q for term in ("vuot den do", "den do", "tin hieu giao thong")):
        if "khong chap hanh hieu lenh cua den tin hieu giao thong" in d or ("khong chap hanh" in d and "den tin hieu" in d):
            score += 1.0
        if asks_motorbike and "khoan 7" in d and "diem c" in d:
            score += 0.75
        if asks_motorbike and "4 000 000" in d and "6 000 000" in d:
            score += 0.75
        if asks_car and "khoan 9" in d and "diem b" in d:
            score += 0.75
        if asks_car and "18 000 000" in d and "20 000 000" in d:
            score += 0.75

    if asks_wrong_lane:
        if "khong chap hanh hieu lenh chi dan" in d or "vach ke duong" in d:
            score += 0.8

    return score


def _answer_sync(
    user_query: str,
    image_bytes: bytes | None = None,
    image_filename: str = "",
    chat_history: list[dict] | None = None,
) -> dict[str, Any]:
    query = user_query.strip()

    # --- Greeting / social detection ---
    if not image_bytes and _is_greeting(query):
        return {
            "answer": _GREETING_RESPONSE,
            "vision_model": None,
            "image_filename": "",
            "sources": [],
        }

    vision_result: dict[str, Any] | None = None

    if image_bytes:
        _release_embedder()
        vision_result = vision_client.analyze_user_image(image_bytes, query)
        visual_query = _vision_search_text(vision_result)
        query = f"{query}\nMo ta anh de tra cuu: {visual_query}".strip()

    if not query:
        return {"answer": "Vui lòng nhập câu hỏi hoặc đính kèm một hình ảnh."}

    # --- Resolve vague references using chat history ---
    query = _resolve_reference(query, chat_history)

    if faiss_index is None or not CORPUS_DATA:
        return {
            "answer": (
                "Hệ thống chưa có dữ liệu tài liệu đã lập chỉ mục. "
                "Quản trị viên cần chạy chức năng học tài liệu."
            )
        }

    candidates = _retrieve(query, prefer_visual=bool(image_bytes))
    if not candidates:
        return {
            "answer": "Không tìm thấy thông tin đối chiếu trong các tài liệu đã cung cấp."
        }

    context_blocks = []
    sources = []
    seen_contexts: set[tuple[Any, ...]] = set()
    for item in candidates:
        context_key = (
            item.get("source"),
            item.get("pdf_page"),
            item.get("spread_side"),
        )
        if context_key in seen_contexts:
            continue
        seen_contexts.add(context_key)
        label = _source_label(item)
        sources.append(label)
        context_text = _context_for_candidate(item)
        index = len(context_blocks) + 1
        context_blocks.append(
            f"[NGUON {index}: {label}]\n{context_text}"
        )
        if len(context_blocks) >= 5:
            break
    evidence = "\n\n---\n\n".join(context_blocks)
    vision_observation = (
        json.dumps(vision_result, ensure_ascii=False, indent=2)
        if vision_result
        else "Khong co anh dinh kem."
    )

    history_context = _build_history_context(chat_history)
    history_section = ""
    if history_context:
        history_section = f"\nLICH SU HOI THOAI GAN DAY:\n{history_context}\n"

    prompt = f"""
Ban la tro ly tra cuu giao thong SmartTraffic.

QUY TAC BAT BUOC:
- Chi tra loi dua tren DU LIEU DOI CHIEU ben duoi. Neu du lieu co the hieu duoc ngam de giai dap, hay ap dung.
- Quan sat Gemini chi la goi y de tim kiem, khong phai can cu phap ly.
- Ma hieu, ten, y nghia va quy dinh phai dua vao du lieu doi chieu.
- Neu HOAN TOAN KHONG co thong tin nao lien quan, hoac thong tin khong the giai dap duoc yeu cau cua nguoi dung, noi ro "Không tìm thấy thông tin đối chiếu trong các tài liệu đã cung cấp."
- Khong dung kien thuc rieng cua model de bo sung thong tin ngoai le.
- Tra loi bang tieng Viet, ro rang, de hieu va day du theo tai lieu.
- Neu tai lieu co nhieu diem, khoan, dieu kien hoac ngoai le lien quan truc tiep den cau hoi, phai trinh bay DAY DU TAT CA cac y (a, b, c, d...); KHONG DUOC chi tom tat y dau tien hoac bo qua bat ky diem nao.
- Uu tien noi dung quy dinh chi tiet hon danh sach ten hoac muc luc.
- Neu du lieu the hien ro Dieu, Khoan hoac Diem thi phai ghi cac thong tin nay trong phan nguon.
- Cuoi cau tra loi phai co muc "Nguon" ghi ten tai lieu va trang.
- Chi xuat VAN BAN THUAN. Tuyet doi khong dung Markdown.
- Neu nguoi dung nhac den "bien do", "cai do", "no", "ve no", "chi tiet hon", "cu the hon", hay hieu la ho dang hoi tiep ve CHU DE TRONG LICH SU HOI THOAI GAN DAY ben duoi.

{history_section}
QUAN SAT ANH TU GEMINI:
{vision_observation}

DU LIEU DOI CHIEU:
{evidence}

CAU HOI:
{query or user_query or "Hay xac dinh doi tuong giao thong trong anh."}

TRA LOI:
"""
    response = gemini_client.models.generate_content(
        model=API.GEMINI_MODEL,
        contents=prompt,
    )
    answer = _plain_text_answer(getattr(response, "text", "") or "")
    return {
        "answer": answer,
        "vision_model": vision_result.get("vision_model") if vision_result else None,
        "image_filename": image_filename,
        "sources": list(dict.fromkeys(sources)),
    }


async def get_ai_response(
    user_query: str,
    image_bytes: bytes | None = None,
    image_filename: str = "",
    chat_history: list[dict] | None = None,
) -> dict[str, Any]:
    try:
        return await asyncio.to_thread(
            _answer_sync,
            user_query,
            image_bytes,
            image_filename,
            chat_history,
        )
    except VisionServiceError as exc:
        return {"answer": f"Không thể phân tích ảnh: {exc}"}
    except Exception as exc:
        print(f">>> LOI AI ENGINE: {exc}")
        return {"answer": f"Lỗi hệ thống tra cứu: {exc}"}


_load_existing_index()
if faiss_index is None:
    update_knowledge_base()
