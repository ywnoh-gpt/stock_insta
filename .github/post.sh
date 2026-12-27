#!/usr/bin/env bash
# 한 종류를 만들고, 커밋하고, 게시한다: post.sh macro|evening|morning
set -euo pipefail
kind=$1
out=$(mktemp)
env -u ZERNIO_API_KEY GITHUB_OUTPUT="$out" python -m stockinsta prepare "$kind"
grep -qx 'skip=false' "$out" || exit 0
date=$(sed -n 's/^date=//p' "$out")

push() {
  git add data
  git diff --cached --quiet || git commit -qm "$1"
  git pull -q --rebase && git push -q
}
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
push "$date $kind"
if [ -z "${ZERNIO_API_KEY:-}" ]; then
  echo "::error::ZERNIO_API_KEY가 없어 이미지만 만들고 게시하지 못했습니다"
  exit 1
fi
env -u ANTHROPIC_API_KEY python -m stockinsta publish "$kind" "$date" --sha "$(git rev-parse HEAD)"
push "$date $kind 게시 기록"
