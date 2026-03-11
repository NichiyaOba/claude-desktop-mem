"""GitHub API クライアント"""
import os
from typing import Optional
from github import Github, Repository, ContentFile
import httpx


class GitHubClient:
    def __init__(self, token: Optional[str] = None):
        self.token = token or os.environ.get("GITHUB_TOKEN")
        if not self.token:
            raise ValueError(
                "GITHUB_TOKEN が未設定です。"
                "環境変数 GITHUB_TOKEN にPersonal Access Tokenを設定してください。"
            )
        self._client = Github(self.token)

    def get_repo(self, repo_full_name: str) -> Repository.Repository:
        """リポジトリオブジェクトを取得"""
        return self._client.get_repo(repo_full_name)

    def list_repos(self) -> list[str]:
        """アクセス可能なリポジトリ一覧（自分のリポジトリ）"""
        user = self._client.get_user()
        repos = []
        for repo in user.get_repos():
            repos.append(repo.full_name)
        return repos

    def get_file_content(self, repo_full_name: str, path: str, ref: str = "HEAD") -> Optional[str]:
        """ファイル内容を取得"""
        try:
            repo = self.get_repo(repo_full_name)
            content_file = repo.get_contents(path, ref=ref)
            if isinstance(content_file, list):
                return None  # ディレクトリは対象外
            return content_file.decoded_content.decode("utf-8", errors="replace")
        except Exception:
            return None

    def walk_repo(self, repo_full_name: str, ref: str = "HEAD") -> list[dict]:
        """リポジトリ内の全ファイルを再帰的に取得（テキストファイルのみ）"""
        repo = self.get_repo(repo_full_name)
        # Git treeで全ファイルを一括取得（効率的）
        tree = repo.get_git_tree(ref, recursive=True)
        files = []
        for item in tree.tree:
            if item.type != "blob":
                continue
            if not self._is_text_file(item.path):
                continue
            if item.size and item.size > 500_000:  # 500KB超は除外
                continue
            files.append({
                "path": item.path,
                "sha": item.sha,
                "size": item.size,
            })
        return files

    def _is_text_file(self, path: str) -> bool:
        """テキストファイルかどうか判定"""
        TEXT_EXTENSIONS = {
            ".py", ".js", ".ts", ".tsx", ".jsx", ".rb", ".go", ".rs",
            ".java", ".kt", ".swift", ".c", ".cpp", ".h", ".hpp",
            ".cs", ".php", ".scala", ".r", ".m", ".sh", ".bash", ".zsh",
            ".md", ".txt", ".rst", ".yaml", ".yml", ".json", ".toml",
            ".ini", ".cfg", ".conf", ".xml", ".html", ".css", ".scss",
            ".sql", ".graphql", ".proto", ".tf", ".hcl", ".vue", ".svelte",
            ".erb", ".haml", ".slim", ".jinja", ".j2",
            "Makefile", "Dockerfile", ".env.example", ".gitignore",
        }
        import os.path
        _, ext = os.path.splitext(path)
        if ext.lower() in TEXT_EXTENSIONS:
            return True
        # 拡張子なしの場合はファイル名で判定
        basename = os.path.basename(path)
        return basename in {"Makefile", "Dockerfile", "Gemfile", "Rakefile", "Procfile"}
