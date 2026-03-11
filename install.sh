#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="$HOME/Library/Application Support/Claude/claude_desktop_config.json"

echo "=== claude-desktop-mem インストーラー ==="
echo ""

# GitHub Token 入力
if [ -z "$GITHUB_TOKEN" ]; then
    echo "GitHub Personal Access Token を入力してください"
    echo "（権限: repo または read:user, read:org）"
    read -rsp "Token: " GITHUB_TOKEN
    echo ""
fi

# Python環境確認
if ! command -v python3 &> /dev/null; then
    echo "エラー: python3 が見つかりません"
    exit 1
fi

# pipx or pip でインストール
if command -v pipx &> /dev/null; then
    echo "pipx でインストール中..."
    pipx install "$SCRIPT_DIR" --force
    PYTHON_BIN="$(pipx environment --value PIPX_BIN_DIR)/claude-desktop-mem"
else
    echo "pip でインストール中..."
    pip3 install -e "$SCRIPT_DIR"
    PYTHON_BIN="$(python3 -m site --user-base)/bin/claude-desktop-mem"
fi

# claude_desktop_config.json 更新
mkdir -p "$(dirname "$CONFIG_FILE")"

if [ -f "$CONFIG_FILE" ]; then
    # 既存設定を読み込み
    EXISTING=$(cat "$CONFIG_FILE")
else
    EXISTING='{"mcpServers": {}}'
fi

# jq が使えるか確認
if command -v jq &> /dev/null; then
    NEW_CONFIG=$(echo "$EXISTING" | jq \
        --arg token "$GITHUB_TOKEN" \
        --arg bin "$PYTHON_BIN" \
        '.mcpServers["claude-desktop-mem"] = {
            "command": $bin,
            "env": {"GITHUB_TOKEN": $token}
        }')
    echo "$NEW_CONFIG" > "$CONFIG_FILE"
else
    # jq なしの場合は手順を表示
    echo ""
    echo "=== 手動設定が必要です ==="
    echo "以下を $CONFIG_FILE の mcpServers に追加してください:"
    echo ""
    cat << EOF
{
  "mcpServers": {
    "claude-desktop-mem": {
      "command": "$PYTHON_BIN",
      "env": {
        "GITHUB_TOKEN": "$GITHUB_TOKEN"
      }
    }
  }
}
EOF
fi

echo ""
echo "インストール完了！"
echo "Claude Desktop を再起動してください。"
