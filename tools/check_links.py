#!/usr/bin/env python3
"""Check that every course, repo and lesson address in catalog.json works (needs the network)."""
import json, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def status(url):
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "course-catalogue"}), timeout=25) as r:
                return r.status, r.read()
        except Exception as e:
            error = str(e)
    return error, b""


def main():
    cfg = json.loads((ROOT / "sources.json").read_text("utf-8"))
    cat = json.loads((ROOT / "catalog.json").read_text("utf-8"))
    urls, lessons = {f"https://github.com/{cfg['skill_repo']}"} if "--skill" in sys.argv else set(), {}
    for c in cat["collections"]:
        urls.update(c["repos"] + ([c["hub"]] if c.get("hub") else []))
        for k in c["courses"]:
            urls.update([k["url"], k["source"]] + ([k["hub"]] if k.get("hub") else []))
            # Lesson links open inside the trainer, which loads the lesson list from here.
            if any(l.get("id") for s in k["syllabus"] for l in s["lessons"]):
                lessons[k["url"] + "lessons/index.json"] = {l["id"] for s in k["syllabus"] for l in s["lessons"]}
    with ThreadPoolExecutor(8) as pool:
        results = dict(zip([*urls, *lessons], pool.map(status, [*urls, *lessons])))
    bad = [f"{results[u][0]} {u}" for u in results if results[u][0] != 200]
    for u, ids in lessons.items():
        if results[u][0] == 200:
            missing = ids - {l["id"] for l in json.loads(results[u][1])}
            if missing:
                bad.append(f"lessons not published yet at {u}: {', '.join(sorted(missing))}")
    print("\n".join(bad) or f"ok: {len(results)} addresses")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
