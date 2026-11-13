#!/usr/bin/env python3
"""Build branding/gallery-data.js for the rating gallery.

Usage:  python3 build_gallery.py <branding-dir>

Reads, inside <branding-dir>:
  project.json            {"project": "Name"}                       (required)
  directions.json         list of {id,name,blurb,keywords,palette}  (required; may be [])
  families.json           {"p1": {"family": "...", "title": "..."}}  (optional; labels per prompt id)
  prompts/brief.txt       the shared brand brief                    (optional)
  prompts/p<N>.txt        one file per prompt                       (optional)
  images/<tool>-p<N>[-x].png|jpg|webp   plus optional sidecar <same stem>.json
        sidecar fields: tool, prompt_id, title, family, note, date
Writes gallery-data.js next to index.html. Never overwrites images or prompts."""
import datetime, hashlib, json, re, sys
from pathlib import Path

B = Path(sys.argv[1] if len(sys.argv) > 1 else "branding").resolve()
EXT = {".png", ".jpg", ".jpeg", ".webp"}

def jload(p, default):
    return json.loads(p.read_text()) if p.exists() else default

proj = jload(B / "project.json", {}).get("project") or sys.exit("missing project.json with a project name")
fam = jload(B / "families.json", {})
prompts = {f.stem: f.read_text().strip() for f in sorted((B / "prompts").glob("p*.txt"))}
brief = (B / "prompts" / "brief.txt").read_text().strip() if (B / "prompts" / "brief.txt").exists() else ""

images = []
for f in sorted((B / "images").iterdir()):
    if f.suffix.lower() not in EXT:
        continue
    side = jload(f.with_suffix(".json"), {})
    m = re.match(r"(?P<tool>[a-z]+)-(?P<pid>p\d+)(?:-(?P<n>\w+))?$", f.stem)
    pid = side.get("prompt_id") or (m.group("pid") if m else "")
    images.append({
        "file": "images/" + f.name,
        "tool": side.get("tool") or (m.group("tool") if m else "unknown"),
        "prompt_id": pid,
        "title": side.get("title") or fam.get(pid, {}).get("title") or f.stem,
        "family": side.get("family") or fam.get(pid, {}).get("family") or "Other",
        "note": side.get("note", ""),
        "date": side.get("date") or datetime.date.fromtimestamp(f.stat().st_mtime).isoformat(),
        "sha256": hashlib.sha256(f.read_bytes()).hexdigest()[:16],
    })

data = {"project": proj, "generated": datetime.datetime.now().isoformat(timespec="minutes"), "brief": brief,
        "directions": jload(B / "directions.json", []),
        "prompts": [{"id": k, "title": fam.get(k, {}).get("title", k), "family": fam.get(k, {}).get("family", "Other"), "text": v}
                    for k, v in prompts.items()],
        "images": images}
(B / "gallery-data.js").write_text("window.GALLERY = " + json.dumps(data, indent=1) + ";\n")
print(f"{len(images)} images, {len(prompts)} prompts, {len(data['directions'])} directions -> {B/'gallery-data.js'}")
