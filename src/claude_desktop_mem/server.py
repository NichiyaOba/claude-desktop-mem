"""Claude Desktop MCP サーバー本体"""
import os
import json
import asyncio
from typing import Optional
import mcp.server.stdio
import mcp.types as types
from mcp.server import Server

from .github_client import GitHubClient
from .vector_store import (
    get_chroma_client, get_collection,
    semantic_search, load_meta,
)
from .indexer import index_repository, get_index_status

app = Server("claude-desktop-mem")

# GitHub クライアントの遅延初期化
_github_client: Optional[GitHubClient] = None


def get_github_client() -> GitHubClient:
    global _github_client
    if _github_client is None:
        _github_client = GitHubClient()
    return _github_client


# ---- ツール定義 ----

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="search_code",
            description=(
                "GitHubリポジトリのコードをセマンティック検索します。"
                "質問内容に関連するコードスニペットやファイルを見つけます。"
                "リポジトリ名を省略すると、インデックス済みの全リポジトリを横断検索します。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "検索クエリ（日本語・英語どちらでも可）",
                    },
                    "repo": {
                        "type": "string",
                        "description": "対象リポジトリ（例: owner/repo）。省略時は全リポジトリ横断検索。",
                    },
                    "n_results": {
                        "type": "integer",
                        "description": "返す結果数（デフォルト: 8）",
                        "default": 8,
                    },
                },
                "required": ["query"],
            },
        ),
        types.Tool(
            name="index_repo",
            description=(
                "GitHubリポジトリをインデックス化します。"
                "初回または更新時に実行してください。"
                "変更されたファイルのみ差分更新するため、2回目以降は高速です。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "インデックスするリポジトリ名（例: owner/repo）",
                    },
                    "force": {
                        "type": "boolean",
                        "description": "強制的に全ファイルを再インデックス（デフォルト: false）",
                        "default": False,
                    },
                },
                "required": ["repo"],
            },
        ),
        types.Tool(
            name="get_file",
            description=(
                "GitHubリポジトリの特定ファイルの内容を取得します。"
                "search_code で見つけたファイルの詳細を確認する際に使います。"
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "リポジトリ名（例: owner/repo）",
                    },
                    "path": {
                        "type": "string",
                        "description": "ファイルパス（例: src/main.py）",
                    },
                },
                "required": ["repo", "path"],
            },
        ),
        types.Tool(
            name="list_indexed_repos",
            description="インデックス済みのリポジトリ一覧と最終インデックス日時を表示します。",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        types.Tool(
            name="list_my_repos",
            description="GitHubアカウントでアクセス可能なリポジトリ一覧を取得します。インデックス対象を選ぶ際に使います。",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
    ]


# ---- ツール実行 ----

@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    if name == "search_code":
        return await _search_code(arguments)
    elif name == "index_repo":
        return await _index_repo(arguments)
    elif name == "get_file":
        return await _get_file(arguments)
    elif name == "list_indexed_repos":
        return await _list_indexed_repos()
    elif name == "list_my_repos":
        return await _list_my_repos()
    else:
        return [types.TextContent(type="text", text=f"不明なツール: {name}")]


async def _search_code(args: dict) -> list[types.TextContent]:
    query = args["query"]
    repo = args.get("repo")
    n_results = args.get("n_results", 8)

    try:
        client = get_chroma_client()
        collection = get_collection(client)
        results = semantic_search(collection, query, n_results=n_results, repo_filter=repo)
    except Exception as e:
        return [types.TextContent(type="text", text=f"検索エラー: {e}")]

    if not results:
        msg = "該当する結果が見つかりませんでした。"
        if not load_meta()["repos"]:
            msg += "\n\nヒント: まず `index_repo` ツールでリポジトリをインデックスしてください。"
        return [types.TextContent(type="text", text=msg)]

    # 重複パスをまとめる
    seen_paths: dict[str, list] = {}
    for r in results:
        key = f"{r['repo']}::{r['path']}"
        seen_paths.setdefault(key, []).append(r)

    lines = [f"## 検索結果: `{query}`\n"]
    for key, chunks in seen_paths.items():
        repo_name, path = key.split("::", 1)
        score = chunks[0]["score"]
        score_str = f"{score:.2f}" if score is not None else "N/A"
        lines.append(f"### `{repo_name}` / `{path}` (スコア: {score_str})")
        for chunk in chunks:
            lines.append(f"```\n{chunk['content'][:600]}\n```")
        lines.append("")

    return [types.TextContent(type="text", text="\n".join(lines))]


async def _index_repo(args: dict) -> list[types.TextContent]:
    repo = args["repo"]
    force = args.get("force", False)

    try:
        gh = get_github_client()
    except ValueError as e:
        return [types.TextContent(type="text", text=str(e))]

    # 同期処理を非同期で実行
    loop = asyncio.get_event_loop()
    progress_msgs = []

    def on_progress(current, total, path, status):
        if current % 20 == 0 or current == total:
            progress_msgs.append(f"  [{current}/{total}] {path} ({status})")

    result = await loop.run_in_executor(
        None,
        lambda: index_repository(repo, gh, force=force, progress_callback=on_progress),
    )

    if not result["success"]:
        return [types.TextContent(type="text", text=f"インデックス失敗: {result['error']}")]

    summary = (
        f"## インデックス完了: `{repo}`\n\n"
        f"- 総ファイル数: {result['total_files']}\n"
        f"- 新規/更新: {result['indexed']}\n"
        f"- スキップ（変更なし）: {result['skipped']}\n"
        f"- エラー: {result['errors']}\n"
    )
    if progress_msgs:
        summary += "\n### 進捗ログ（一部）\n" + "\n".join(progress_msgs[-5:])

    return [types.TextContent(type="text", text=summary)]


async def _get_file(args: dict) -> list[types.TextContent]:
    repo = args["repo"]
    path = args["path"]

    try:
        gh = get_github_client()
        loop = asyncio.get_event_loop()
        content = await loop.run_in_executor(
            None, lambda: gh.get_file_content(repo, path)
        )
    except Exception as e:
        return [types.TextContent(type="text", text=f"取得エラー: {e}")]

    if content is None:
        return [types.TextContent(type="text", text=f"ファイルが見つかりません: {repo}/{path}")]

    return [types.TextContent(
        type="text",
        text=f"## `{repo}` / `{path}`\n\n```\n{content}\n```"
    )]


async def _list_indexed_repos() -> list[types.TextContent]:
    status = get_index_status()
    if not status:
        return [types.TextContent(
            type="text",
            text="インデックス済みリポジトリはありません。\n`index_repo` ツールで登録してください。"
        )]

    lines = ["## インデックス済みリポジトリ\n"]
    for s in status:
        lines.append(f"- **{s['repo']}** — {s['total_files']}ファイル, 最終更新: {s['last_indexed']}")

    return [types.TextContent(type="text", text="\n".join(lines))]


async def _list_my_repos() -> list[types.TextContent]:
    try:
        gh = get_github_client()
        loop = asyncio.get_event_loop()
        repos = await loop.run_in_executor(None, gh.list_repos)
    except Exception as e:
        return [types.TextContent(type="text", text=f"取得エラー: {e}")]

    lines = ["## アクセス可能なリポジトリ\n"]
    for r in repos[:50]:  # 最大50件
        lines.append(f"- `{r}`")
    if len(repos) > 50:
        lines.append(f"\n... 他{len(repos) - 50}件")

    return [types.TextContent(type="text", text="\n".join(lines))]


def main():
    import asyncio
    asyncio.run(mcp.server.stdio.run(app))


if __name__ == "__main__":
    main()
