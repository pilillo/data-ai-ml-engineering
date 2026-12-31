#!/usr/bin/env python3
"""Look inside the course repos listed in sources.json and write catalog.json.

    python3 tools/discover.py                  update catalog.json
    python3 tools/discover.py --report r.md    also write what changed or needs attention

Every course.json in a listed repo is a course. sources.json adds the labels the course repos
don't have (topics, level...), and declares courses that have no course.json.
Uses GITHUB_TOKEN if set. If anything can't be read, it stops and leaves catalog.json alone.
"""
import argparse, fnmatch, json, os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ("title", "summary", "code", "type", "level", "vendor", "topics", "roles")


class Problem(Exception):
    pass


class GitHub:
    """Reads public repos, always at one commit per repo."""

    def __init__(self, owner):
        self.owner, self.sha = owner, {}

    def _get(self, url, api=False):
        headers = {"User-Agent": "course-catalogue"}
        token = os.environ.get("GITHUB_TOKEN")
        if api and token:
            headers["Authorization"] = "Bearer " + token
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as r:
                    return r.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                if e.code < 500 or attempt == 2:
                    raise Problem(f"{url}: HTTP {e.code}")
            except OSError as e:
                if attempt == 2:
                    raise Problem(f"{url}: {e}")
            time.sleep(1 + attempt)

    def tree(self, repo):
        api = f"https://api.github.com/repos/{self.owner}/{repo}/"
        self.sha[repo] = json.loads(self._get(api + "commits/HEAD", api=True))["sha"]
        t = json.loads(self._get(api + f"git/trees/{self.sha[repo]}?recursive=1", api=True))
        if t.get("truncated"):
            raise Problem(f"{repo}: the file list is too long for one request")
        return [f["path"] for f in t["tree"] if f["type"] == "blob"]

    def file(self, repo, path):
        return self._get(f"https://raw.githubusercontent.com/{self.owner}/{repo}/{self.sha[repo]}/{path}")


def parse(gh, repo, path):
    try:
        return json.loads(gh.file(repo, path))
    except ValueError as e:
        raise Problem(f"{repo}/{path}: not valid JSON ({e})")


def course_id(repo, folder):
    parts = [p for p in folder.split("/") if p and p != "trainer"]
    return parts[-1] if parts else repo


def syllabus(domains, lessons, where):
    out = [{"name": d["name"], "weight": d.get("weight"),
            "lessons": [{"id": l["id"], "title": l["title"], "minutes": l["minutes"]} for l in lessons if l["domain"] == k]}
           for k, d in domains.items()]
    if sum(len(s["lessons"]) for s in out) != len(lessons):
        raise Problem(f"{where}: some lessons are in a domain that isn't listed")
    return [s for s in out if s["lessons"]]


def read_course(gh, cfg, repo, folder, files, labels, defaults):
    prefix = folder + "/" if folder else ""
    where = (repo + "/" + folder).rstrip("/")
    c = parse(gh, repo, prefix + "course.json")
    lessons = parse(gh, repo, prefix + "lessons/index.json")
    try:
        k = {"id": labels.get("id") or course_id(repo, folder), "title": c["title"], "summary": c["description"]}
        k.update({f: v for f, v in {**defaults, **labels}.items() if f in LABELS})
        exams = c.get("exams") or ([dict(c["exam"], name=k.get("code") or ("Mock exam" if k.get("type") == "Certification" else "Mixed exam"))] if c.get("exam") else [])
        k["exams"] = [{"name": e["name"], "full": e.get("full", ""), "questions": e["questions"], "minutes": e["minutes"]} for e in exams]
        k.update(url=labels.get("url") or f"{cfg['pages']}{where}/",
                 source=f"https://github.com/{cfg['owner']}/{repo}" + (f"/tree/HEAD/{folder}" if folder else ""),
                 repo=repo, storage_key=c["storage_key"], lessons=len(lessons), questions=len(c["questions"]),
                 syllabus=syllabus(c["domains"], lessons, where))
    except (KeyError, TypeError, AttributeError) as e:
        raise Problem(f"{where}: unexpected course format ({type(e).__name__}: {e})")
    parent = folder.rpartition("/")[0]
    if parent and parent + "/index.html" in files:
        k["hub"] = f"{cfg['pages']}{repo}/{parent}/"
    if not labels:
        k["needs_labels"] = True
    return k


def read_declared(gh, cfg, d, files, defaults):
    repo = d["repo"]
    k = {f: v for f, v in {**defaults, **d}.items() if f in LABELS}
    k.update(id=d["id"], url=d["url"], repo=repo, lessons=0, questions=d.get("questions", 0),
             source=f"https://github.com/{cfg['owner']}/{repo}" + (f"/tree/HEAD/{d['path']}" if d.get("path") else ""),
             exams=[dict(e, full=e.get("full", "")) for e in d.get("exams", [])], syllabus=[])
    for f in ("facts", "storage_key"):
        if f in d:
            k[f] = d[f]
    if "lessons_index" in d:
        lessons = parse(gh, repo, d["lessons_index"])
        k["lessons"], k["syllabus"] = len(lessons), syllabus(d["domains"], lessons, repo)
    elif "question_files" in d:
        paths = {Path(p).stem: p for p in files if fnmatch.fnmatch(p, d["question_files"])}
        if not paths:
            raise Problem(f"{repo}: nothing matches {d['question_files']}")
        order = d.get("question_order", [])
        parts = [parse(gh, repo, paths[n]) for n in [n for n in order if n in paths] + sorted(set(paths) - set(order))]
        k["questions"] = sum(len(p["questions"]) for p in parts)
        k["syllabus"] = [{"name": "Practice topics", "weight": None, "lessons": [{"title": p["name"]} for p in parts]}]
    elif "contents" in d:
        k["syllabus"] = [{"name": d["contents"]["name"], "weight": None, "lessons": [{"title": t} for t in d["contents"]["items"]]}]
    return k


def discover(cfg, gh):
    """Return (catalog, notes)."""
    notes = []
    repos = [r for c in cfg["collections"] for r in c["repos"]]
    with ThreadPoolExecutor(8) as pool:
        trees = dict(zip(repos, pool.map(gh.tree, repos)))
        jobs = []
        for c in cfg["collections"]:
            labels, defaults, found = c.get("courses", {}), c.get("defaults", {}), {}
            for repo in c["repos"]:
                for p in trees[repo]:
                    if p == "course.json" or p.endswith("/course.json"):
                        folder = p.rpartition("/")[0]
                        found[(repo + "/" + folder).rstrip("/")] = (repo, folder)
            for key in labels:
                if key not in found:
                    notes.append(f"**Gone:** `{key}` has labels in sources.json, but there is no course there any more.")
            order = [k for k in labels if k in found] + sorted(k for k in found if k not in labels)
            futures = []
            for key in order:
                repo, folder = found[key]
                if key not in labels:
                    notes.append(f"**New, needs labels:** `{key}` in collection {c['short']}. Add it under `courses` in sources.json.")
                futures.append(pool.submit(read_course, gh, cfg, repo, folder, trees[repo], labels.get(key, {}), defaults))
            futures += [pool.submit(read_declared, gh, cfg, d, trees[d["repo"]], defaults) for d in c.get("declared", [])]
            jobs.append((c, found, futures))
        collections = []
        for c, found, futures in jobs:
            courses = [f.result() for f in futures]
            if not courses:
                notes.append(f"**Empty:** collection {c['short']} has no courses yet, so it isn't shown.")
                continue
            col = {"id": c["id"], "short": c["short"], "title": c["title"],
                   "repos": [f"https://github.com/{cfg['owner']}/{r}" for r in c["repos"]], "courses": courses}
            r = c["repos"][0]
            if "index.html" in trees[r] and r not in found and found:
                col["hub"] = f"{cfg['pages']}{r}/"
            collections.append(col)
    return {"collections": collections}, notes


def changes(old, new):
    def flat(cat):
        return {c["id"] + "/" + k["id"]: k for c in cat.get("collections", []) for k in c["courses"]}
    a, b = flat(old), flat(new)
    out = [f"Added: {b[r]['title']} (`{r}`)" for r in b if r not in a]
    out += [f"Removed: {a[r]['title']} (`{r}`)" for r in a if r not in b]
    for r in b:
        if r in a and a[r] != b[r]:
            nums = [f"{f} {a[r].get(f)} → {b[r].get(f)}" for f in ("lessons", "questions") if a[r].get(f) != b[r].get(f)]
            out.append(f"Changed: {b[r]['title']} (`{r}`)" + (": " + ", ".join(nums) if nums else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", help="write a Markdown report to this file")
    args = ap.parse_args()
    cfg = json.loads((ROOT / "sources.json").read_text("utf-8"))
    try:
        catalog, notes = discover(cfg, GitHub(cfg["owner"]))
    except Problem as e:
        sys.exit(f"Stopped, catalog.json not changed: {e}")
    path = ROOT / "catalog.json"
    diff = changes(json.loads(path.read_text("utf-8")) if path.exists() else {}, catalog)
    path.write_text(json.dumps(catalog, indent=1, ensure_ascii=False) + "\n", "utf-8")
    lines = notes + diff
    print(f"{sum(len(c['courses']) for c in catalog['collections'])} courses in {len(catalog['collections'])} collections")
    print("\n".join(lines) or "No changes")
    if args.report:
        Path(args.report).write_text("\n".join("- " + l for l in lines or ["No changes"]) + "\n", "utf-8")


if __name__ == "__main__":
    main()
