"""リポジトリインデックス処理"""
from typing import Optional
from .github_client import GitHubClient
from .vector_store import (
    get_chroma_client, get_collection,
    upsert_file, delete_repo_files,
    load_meta, save_meta,
)
import datetime


def index_repository(
    repo_full_name: str,
    github_client: GitHubClient,
    force: bool = False,
    progress_callback=None,
) -> dict:
    """
    リポジトリをインデックス化。
    force=False の場合、SHA変更があったファイルのみ更新。
    """
    client = get_chroma_client()
    collection = get_collection(client)
    meta = load_meta()

    repo_meta = meta["repos"].get(repo_full_name, {})
    indexed_shas = repo_meta.get("file_shas", {})

    # リポジトリのファイル一覧取得
    try:
        files = github_client.walk_repo(repo_full_name)
    except Exception as e:
        return {"success": False, "error": str(e)}

    total = len(files)
    indexed = 0
    skipped = 0
    errors = 0

    for i, file_info in enumerate(files):
        path = file_info["path"]
        sha = file_info["sha"]

        # SHA変更なし && force=False → スキップ
        if not force and indexed_shas.get(path) == sha:
            skipped += 1
            if progress_callback:
                progress_callback(i + 1, total, path, "skip")
            continue

        # ファイル内容取得
        content = github_client.get_file_content(repo_full_name, path)
        if content is None:
            errors += 1
            continue

        try:
            upsert_file(collection, repo_full_name, path, content, sha)
            indexed_shas[path] = sha
            indexed += 1
        except Exception as e:
            errors += 1

        if progress_callback:
            progress_callback(i + 1, total, path, "indexed")

    # メタ情報更新
    meta["repos"][repo_full_name] = {
        "file_shas": indexed_shas,
        "total_files": total,
        "last_indexed": datetime.datetime.now().isoformat(),
    }
    save_meta(meta)

    return {
        "success": True,
        "repo": repo_full_name,
        "total_files": total,
        "indexed": indexed,
        "skipped": skipped,
        "errors": errors,
    }


def get_index_status() -> list[dict]:
    """インデックス済みリポジトリの一覧と状態を返す"""
    meta = load_meta()
    result = []
    for repo_name, info in meta["repos"].items():
        result.append({
            "repo": repo_name,
            "total_files": info.get("total_files", 0),
            "last_indexed": info.get("last_indexed", "不明"),
        })
    return result
