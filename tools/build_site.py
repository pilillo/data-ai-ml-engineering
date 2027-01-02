#!/usr/bin/env python3
"""Validate catalog.json against sources.json and write the pages. Works offline.

    python3 tools/build_site.py

Writes index.html, collections/<collection>/ and courses/<collection>/<course>/.
Those files are generated: change sources.json, the templates or this script instead.
"""
import json, re, sys
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
E = lambda s: escape(str(s), quote=True)


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def validate(cfg, cat):
    errors, refs, ids = [], {}, set()
    for c in cat["collections"]:
        if c["id"] in ids or not re.fullmatch(r"[a-z0-9._-]+", c["id"]) or c["id"].startswith("."):
            errors.append(f"collection id '{c['id']}' is repeated or not a safe folder name")
        ids.add(c["id"])
        for k in c["courses"]:
            ref = f"{c['id']}/{k['id']}"
            if ref in refs:
                errors.append(f"two courses are called {ref}: give one an 'id' in sources.json")
            if not re.fullmatch(r"[A-Za-z0-9._-]+", k["id"]) or k["id"].startswith("."):
                errors.append(f"{ref}: id is not a safe folder name")
            refs[ref] = k
            for field, known in (("topics", cfg["topics"]), ("roles", cfg["roles"])):
                errors += [f"{ref}: unknown {field[:-1]} '{v}'" for v in k.get(field, []) if v not in known]
            for field, known in (("level", cfg["levels"]), ("type", cfg["types"])):
                if k.get(field) and k[field] not in known:
                    errors.append(f"{ref}: unknown {field} '{k[field]}'")
            urls = [k["url"], k["source"], k.get("hub", "https://")]
            errors += [f"{ref}: '{u}' is not an https address" for u in urls if not u.startswith("https://")]
    for c in cfg["collections"]:
        for r in c.get("also", []):
            if r not in refs or r.startswith(c["id"] + "/"):
                errors.append(f"collection {c['id']}: 'also' needs a course from another collection, not '{r}'")
    for p in cfg["paths"]:
        errors += [f"path {p['role']}: there is no course '{s}'" for s in p["steps"] if s not in refs]
    return errors


def listed(cfg, cat, c):
    """(home collection, course) pairs shown in a collection: its own, then those under 'also' in sources.json."""
    by_ref = {f"{h['id']}/{k['id']}": (h, k) for h in cat["collections"] for k in h["courses"]}
    also = next((x.get("also", []) for x in cfg["collections"] if x["id"] == c["id"]), [])
    return [(c, k) for k in c["courses"]] + [by_ref[r] for r in also]


def vendor(k):
    return "Several certifiers" if k.get("vendor") == "Multiple" else k.get("vendor", "")


def action(k):
    return "Open" if k.get("type") == "Hands-on" else "Start"


def numbers(k):
    if k.get("facts"):
        return k["facts"]
    parts = [plural(k["lessons"], "lesson") if k["lessons"] else "", plural(k["questions"], "question") if k["questions"] else "",
             plural(len(k["exams"]), "mock exam") if len(k["exams"]) > 1 else ""]
    return " · ".join(p for p in parts if p)


def card(c, k, root):
    ref = f"{c['id']}/{k['id']}"
    kind = " · ".join(x for x in (vendor(k), k.get("type")) if x) or c["short"]
    return (f'<article class="card" data-ref="{E(ref)}"><p class="from"><span>{E(kind)}</span><span>{E(k.get("code", ""))}</span></p>'
            f'<h3><a href="{root}courses/{E(ref)}/">{E(k["title"])}</a></h3><p class="sum">{E(k["summary"])}</p>'
            f'<p class="nums">{E(numbers(k))}</p><div class="row"><a class="btn" href="{E(k["url"])}" aria-label="{action(k)} {E(k["title"])}">{action(k)}</a>'
            f'<span class="tag">{E(k.get("level", ""))}</span></div></article>')


def section(title, body, ident="", aside=""):
    return f'<section{f" id={ident}" if ident else ""}><div class="head"><h2>{E(title)}</h2>{aside}</div>{body}</section>'


def meter(k, extra=""):
    return (f'<div{extra} data-key="{E(k["storage_key"])}" data-total="{k["questions"]}" hidden>'
            '<div class="meter" role="img"><div></div></div><span class="tag pct"></span></div>')


def home(cfg, cat):
    pairs = [(c, k) for c in cat["collections"] for k in c["courses"]]
    by_ref = {f"{c['id']}/{k['id']}": (c, k) for c, k in pairs}
    vendors = list(dict.fromkeys(k["vendor"] for _, k in pairs if k.get("vendor")))
    filters = [("topic", "Topic", cfg["topics"]), ("role", "Role", cfg["roles"]), ("level", "Level", cfg["levels"]),
               ("type", "Type", cfg["types"]), ("vendor", "Vendor", vendors)]
    selects = "".join(f'<select name="{n}" aria-label="{label}"><option value="">{label}: all</option>'
                      + "".join(f"<option>{E(v)}</option>" for v in values) + "</select>" for n, label, values in filters)

    going = "".join(
        f'<div data-key="{E(k["storage_key"])}" data-total="{k["questions"]}" hidden><div class="row"><h3><a href="courses/{E(r)}/">{E(k["title"])}</a></h3>'
        f'<span class="tag pct"></span></div><div class="meter" role="img"><div></div></div><div><a class="btn" href="{E(k["url"])}">Continue</a></div></div>'
        for r, (c, k) in by_ref.items() if k.get("storage_key") and k["questions"])

    shelves = ""
    topics = [(t, [p for p in pairs if t in p[1].get("topics", [])]) for t in cfg["topics"]]
    other = [p for p in pairs if not p[1].get("topics")]
    for t, ps in topics + [("More courses", other)]:
        if ps:
            more = f'<a href="?{E(urlencode({"topic": t}))}">See all {len(ps)}</a>' if t in cfg["topics"] else ""
            shelves += section(t, f'<div class="shelf">{"".join(card(c, k, "") for c, k in ps)}</div>', aside=more)

    collections = '<ul class="cols">' + "".join(
        f'<li><a href="collections/{E(c["id"])}/"><b>{E(c["short"])}</b><span class="d mute">{E(", ".join(k["title"] for _, k in listed(cfg, cat, c)))}</span>'
        f'<span>{plural(len(listed(cfg, cat, c)), "course")}</span></a></li>' for c in cat["collections"]) + "</ul>"
    paths = '<div style="border-top:1.5px solid var(--ink)">' + "".join(
        f'<div class="path"><h3>{E(p["role"])}</h3><ol>'
        + "".join(f'<li>{i}. <a href="courses/{E(s)}/">{E(by_ref[s][1]["title"])}</a></li>' for i, s in enumerate(p["steps"], 1))
        + "</ol></div>" for p in cfg["paths"]) + "</div>"
    skill = cfg["skill_repo"]
    about = ('<div class="about"><div><h3>How the courses are made</h3><p>Claude wrote most of the lessons, questions and code. pilillo chose the subjects and guided the work. '
             'Many facts are checked against public sources, but mistakes are still possible.</p><p>The material is free and provided as is, without any guarantee. '
             'Use it at your own risk, and check the official documentation and exam guides.</p></div>'
             '<div><h3>How to study</h3><p>Read a short lesson, then answer a 10-question sprint. Questions you miss come back later. Take the mock exam when your topics look solid.</p>'
             '<p>Your progress stays in your own browser. This site has no accounts and no tracking of its own.</p></div>'
             f'<div><h3>Build your own course</h3><p>The courses were built with the <a href="https://github.com/{E(skill)}">sprint-trainer</a> skill for Claude Code. It works for any exam or subject.</p>'
             f'<pre>/plugin marketplace add {E(skill)}\n/plugin install sprint-trainer@{E(cfg["owner"])}</pre></div></div>')

    index = [{"ref": r, "topic": k.get("topics", []), "role": k.get("roles", []), "level": [k.get("level", "")], "type": [k.get("type", "")], "vendor": [k.get("vendor", "")],
              "text": " ".join([k["title"], k["summary"], k.get("code", ""), k.get("vendor", ""), c["title"], *k.get("topics", []), *[f"{e['name']} {e['full']}" for e in k["exams"]]]),
              "items": [x for s in k["syllabus"] for x in (s["name"], *[l["title"] for l in s["lessons"]])]} for r, (c, k) in by_ref.items()]

    return ('<h1>Learn data, ML and AI engineering in short sprints</h1><p class="lead">Free courses with short lessons, 10-question quizzes and mock exams, plus hands-on projects.</p>'
            f'<form class="find" role="search"><input type="search" name="q" aria-label="Search courses, exams or lessons" placeholder="Search courses, exams or lessons">{selects}</form>'
            '<div id="results" hidden><section><div class="head"><h2 role="status"></h2><a href="./">Clear search and filters</a></div><p class="mute none" hidden>Try a shorter word, or remove a filter.</p><div class="grid"></div></section></div>'
            '<div id="browse">'
            f'<section id="continue" hidden><div class="head"><h2>Continue learning</h2><span class="tag">Saved only in your browser</span></div><div class="cont">{going}</div></section>'
            + shelves + section("Collections", collections, "collections") + section("Learning paths", paths, "paths") + section("About", about, "about")
            + '</div><script type="application/json" id="search-index">' + json.dumps(index, ensure_ascii=False).replace("<", "\\u003c") + "</script>")


def collection(c, shown):
    lessons, questions = sum(k["lessons"] for _, k in shown), sum(k["questions"] for _, k in shown)
    totals = " · ".join(x for x in (plural(len(shown), "course"), lessons and plural(lessons, "lesson"), questions and plural(questions, "question")) if x)
    links = [f'<a href="{E(r)}">{E(r.rsplit("/", 1)[1])} on GitHub</a>' for r in c["repos"]]
    if c.get("hub"):
        links.append(f'<a href="{E(c["hub"])}">Collection site</a>')
    return (f'<nav class="crumb" aria-label="Breadcrumb"><a href="../../">Home</a> › {E(c["short"])}</nav><h1>{E(c["title"])}</h1><p class="lead">{E(totals)}</p>'
            f'<p>{" · ".join(links)}</p><section style="margin-top:28px"><div class="grid">{"".join(card(h, k, "../../") for h, k in shown)}</div></section>')


def course(c, k):
    exams = ""
    if k["exams"]:
        rows = "".join(f'<tr><td><b>{E(e["name"])}</b>' + (f'<br><span class="mute">{E(e["full"])}</span>' if e["full"] else "")
                       + f'</td><td>{e["questions"]}</td><td>{e["minutes"]} min</td></tr>' for e in k["exams"])
        hub = f'<a href="{E(k["hub"])}">Compare the certifications</a>' if k.get("hub") and len(k["exams"]) > 1 else ""
        exams = section("Mock exams" if len(k["exams"]) > 1 else "Mock exam",
                        f"<table><thead><tr><th>Exam</th><th>Questions</th><th>Time</th></tr></thead><tbody>{rows}</tbody></table>", aside=hub)

    syllabus = ""
    for i, s in enumerate(k["syllabus"]):
        items = "".join(f'<li><a href="{E(k["url"])}#learn-{E(l["id"])}">{E(l["title"])}</a><span class="mute" style="white-space:nowrap;flex:none">{l["minutes"]} min</span></li>'
                        if l.get("id") else f'<li>{E(l["title"])}</li>' for l in s["lessons"])
        note = f'{s["weight"]}% of the exam' if s.get("weight") and k.get("type") == "Certification" and len(k["exams"]) == 1 else plural(len(s["lessons"]), "lesson") if k["lessons"] else ""
        syllabus += f'<details{" open" if not i else ""}><summary>{E(s["name"])}<span>{E(note)}</span></summary><ul>{items}</ul></details>'

    facts = [("Exam code", E(k.get("code", ""))), ("Type", E(k.get("type", ""))), ("Level", E(k.get("level", ""))), ("Lessons", k["lessons"] or ""),
             ("Questions", k["questions"] or ""), ("Topics", "<br>".join(f'<a href="../../../?{E(urlencode({"topic": t}))}">{E(t)}</a>' for t in k.get("topics", [])))]
    label = "Open project" if action(k) == "Open" else "Start course"
    bar = meter(k, " data-progress") if k.get("storage_key") and k["questions"] else ""
    ref = f'<nav class="crumb" aria-label="Breadcrumb"><a href="../../../">Home</a> › <a href="../../../collections/{E(c["id"])}/">{E(c["short"])}</a> › {E(k["title"])}</nav>'
    return (ref + f'<div class="course"><div class="t"><h1>{E(k["title"])}</h1><p class="lead">{E(k["summary"])}</p></div><div class="b">{exams}'
            + (section("Syllabus" if k["lessons"] else "What's inside", syllabus) if syllabus else "")
            + f'</div><aside class="side" aria-label="Course details">{bar}<a class="btn" href="{E(k["url"])}">{label}</a><dl>'
            + "".join(f"<dt>{n}</dt><dd>{v}</dd>" for n, v in facts if v)
            + f'</dl><a href="{E(k["source"])}">Source on GitHub</a><a href="https://github.com/{E(c["owner"])}/{E(k["repo"])}/issues">Report a mistake</a></aside></div>')


def render(cfg, cat):
    """Return {path: html} for the whole site."""
    page = Template((ROOT / "tools/templates/page.html").read_text("utf-8"))

    def make(path, title, description, body):
        root = "../" * path.count("/")
        return page.substitute(title=E(title), description=E(description), canonical=E(cfg["site"] + path[:-len("index.html")]),
                               root=root, home=root or "./", issues=E(cfg["repo"] + "/issues"), body=body)

    name = "Data, ML and AI engineering courses"
    out = {"index.html": make("index.html", name, "Free courses in data, machine learning and AI engineering: certification trainers with short lessons, quizzes and mock exams, and hands-on projects.", home(cfg, cat))}
    for c in cat["collections"]:
        path = f"collections/{c['id']}/index.html"
        shown = listed(cfg, cat, c)
        out[path] = make(path, f"{c['title']} · {name}", f"{c['title']}: {', '.join(k['title'] for _, k in shown)}.", collection(c, shown))
        for k in c["courses"]:
            path = f"courses/{c['id']}/{k['id']}/index.html"
            out[path] = make(path, f"{k['title']} · {name}", k["summary"], course({**c, "owner": cfg["owner"]}, k))
    return out


def write(out, root):
    # Remove pages of courses that no longer exist. Only generated index.html files are touched.
    for folder in ("collections", "courses"):
        for p in (root / folder).rglob("index.html"):
            if p.relative_to(root).as_posix() not in out:
                p.unlink()
        for d in sorted((root / folder).rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()
    for path, html in out.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(html, "utf-8")


def main():
    cfg = json.loads((ROOT / "sources.json").read_text("utf-8"))
    cat = json.loads((ROOT / "catalog.json").read_text("utf-8"))
    errors = validate(cfg, cat)
    if errors:
        sys.exit("\n".join(errors))
    out = render(cfg, cat)
    write(out, ROOT)
    print(f"Wrote {len(out)} pages")


if __name__ == "__main__":
    main()
