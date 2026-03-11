"""ChromaDB を使ったベクトルストア"""
import os
import hashlib
import json
from pathlib import Path
from typing import Optional
import chromadb
from chromadb.utils import embedding_functions


# データ保存先
DATA_DIR = Path.home() / ".claude-desktop-mem"
CHROMA_DIR = DATA_DIR / "chroma"
META_FILE = DATA_DIR / "meta.json"

EMBEDDING_MODEL = "all-MiniLM-L6-v2"
COLLECTION_NAME = "repo_files"
CHUNK_SIZE = 800   # トークン節約のため適度なチャンクサイズ
CHUNK_OVERLAP = 100


def _ensure_dirs():
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)


def get_chroma_client() -> chromadb.PersistentClient:
    _ensure_dirs()
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def get_collection(client: chromadb.PersistentClient):
    """コレクションを取得（なければ作成）"""
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name=EMBEDDING_MODEL
    )
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """テキストをチャンク分割"""
    lines = text.splitlines(keepends=True)
    chunks = []
    current = []
    current_len = 0

    for line in lines:
        line_len = len(line)
        if current_len + line_len > chunk_size and current:
            chunks.append("".join(current))
            # オーバーラップ処理
            overlap_text = "".join(current)[-overlap:]
            current = [overlap_text]
            current_len = len(overlap_text)
        current.append(line)
        current_len += line_len

    if current:
        chunks.append("".join(current))

    return chunks or [text]


def file_content_hash(content: str) -> str:
    return hashlib.md5(content.encode()).hexdigest()


def upsert_file(
    collection,
    repo_full_name: str,
    file_path: str,
    content: str,
    sha: str,
):
    """ファイルをチャンク分割してベクトルDBにupsert"""
    chunks = chunk_text(content)

    ids = []
    documents = []
    metadatas = []

    for i, chunk in enumerate(chunks):
        doc_id = f"{repo_full_name}::{file_path}::chunk{i}"
        ids.append(doc_id)
        documents.append(chunk)
        metadatas.append({
            "repo": repo_full_name,
            "path": file_path,
            "chunk_index": i,
            "total_chunks": len(chunks),
            "sha": sha,
        })

    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)


def delete_repo_files(collection, repo_full_name: str):
    """リポジトリの全ファイルをDBから削除"""
    results = collection.get(where={"repo": repo_full_name})
    if results["ids"]:
        collection.delete(ids=results["ids"])


def semantic_search(
    collection,
    query: str,
    n_results: int = 10,
    repo_filter: Optional[str] = None,
) -> list[dict]:
    """セマンティック検索"""
    where = {"repo": repo_filter} if repo_filter else None
    results = collection.query(
        query_texts=[query],
        n_results=n_results,
        where=where,
    )

    output = []
    if results["documents"]:
        for i, doc in enumerate(results["documents"][0]):
            meta = results["metadatas"][0][i]
            distance = results["distances"][0][i] if results.get("distances") else None
            output.append({
                "repo": meta["repo"],
                "path": meta["path"],
                "chunk_index": meta["chunk_index"],
                "content": doc,
                "score": 1 - distance if distance is not None else None,
            })
    return output


def load_meta() -> dict:
    """インデックスメタ情報をロード"""
    if META_FILE.exists():
        with open(META_FILE) as f:
            return json.load(f)
    return {"repos": {}}


def save_meta(meta: dict):
    """インデックスメタ情報を保存"""
    _ensure_dirs()
    with open(META_FILE, "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
