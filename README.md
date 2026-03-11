# claude-desktop-mem

Claude Desktop 用 MCP サーバー。GitHubリポジトリをセマンティック検索で横断検索し、質問に関連するコードを自動で見つけます。

## 機能

- **セマンティック検索**: ベクトル埋め込みで意味的に類似したコードを検索（Token節約）
- **差分インデックス**: SHA比較により変更ファイルのみ更新
- **横断検索**: 複数リポジトリを一括検索
- **ローカル動作**: ChromaDB + sentence-transformers でオフライン動作

## インストール

### 1. GitHub Personal Access Token を作成

GitHub Settings → Developer Settings → Personal Access Tokens → Fine-grained tokens

権限: `Contents: Read-only`, `Metadata: Read-only`

### 2. インストールスクリプト実行

```bash
git clone git@github.com:NichiyaOba/claude-desktop-mem.git
cd claude-desktop-mem
chmod +x install.sh
./install.sh
```

### 3. Claude Desktop を再起動

## 使い方

Claude Desktop で以下のように話しかけるだけです:

```
「認証周りのコードを探して」
「エラーハンドリングはどこで処理してる？」
「DBマイグレーションの仕組みを教えて」
```

初回は `index_repo` ツールでリポジトリを登録してください:

```
owner/repo-name をインデックスして
```

## データ保存先

- `~/.claude-desktop-mem/chroma/` — ベクトルDB
- `~/.claude-desktop-mem/meta.json` — インデックスメタ情報

## ツール一覧

| ツール | 説明 |
|--------|------|
| `search_code` | セマンティックコード検索 |
| `index_repo` | リポジトリをインデックス化 |
| `get_file` | 特定ファイルの内容取得 |
| `list_indexed_repos` | インデックス済みリポジトリ一覧 |
| `list_my_repos` | GitHubのリポジトリ一覧 |

## 設定例

`~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "claude-desktop-mem": {
      "command": "/Users/yourname/.local/bin/claude-desktop-mem",
      "env": {
        "GITHUB_TOKEN": "ghp_xxxx"
      }
    }
  }
}
```
