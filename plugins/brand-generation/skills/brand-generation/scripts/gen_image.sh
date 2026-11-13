#!/usr/bin/env bash
# Generate one image with Codex or Grok from a prompt file.
# Usage: gen_image.sh <codex|grok> <branding-dir> <pN>
# Reads  <branding-dir>/prompts/brief.txt and <branding-dir>/prompts/<pN>.txt
# Writes <branding-dir>/images/<tool>-<pN>.png and a sidecar .json.
# Run Codex jobs ONE AT A TIME (parallel runs hit HTTP 429). Each run takes about 8 minutes.
set -euo pipefail
tool=$1; dir=$(cd "$2" && pwd); pid=$3
mkdir -p "$dir/images"
prompt="Read prompts/brief.txt and prompts/$pid.txt in this folder, follow them, and save the image(s) as images/$tool-$pid.png (and numbered variants if several)."
case $tool in
  codex) codex exec --skip-git-repo-check --ephemeral -s workspace-write -C "$dir" "$prompt" < /dev/null ;;
  grok)  grok --cwd "$dir" -p "$prompt" --output-format plain < /dev/null ;;
  *) echo "tool must be codex or grok" >&2; exit 2 ;;
esac
[ -f "$dir/images/$tool-$pid.png" ] || { echo "no image written for $tool $pid" >&2; exit 1; }
printf '{\n "tool": "%s",\n "prompt_id": "%s",\n "prompt_file": "prompts/%s.txt",\n "date": "%s"\n}\n' "$tool" "$pid" "$pid" "$(date +%F)" > "$dir/images/$tool-$pid.json"
echo "ok: $dir/images/$tool-$pid.png"
