# Data, ML and AI engineering courses

A catalogue of free courses on data engineering, machine learning and AI engineering: certification trainers with short lessons, quiz sprints and mock exams, plus hands-on projects. Browse by topic, role, level or vendor, search down to single lessons, and pick up where you left off.

**Site:** https://pilillo.github.io/data-ai-ml-engineering/

Each course lives in its own repository. This one only finds them and lists them. The courses were built with [sprint-trainer](https://github.com/pilillo/sprint-trainer), a Claude Code skill.

## How it is organised

```
Collection (a repository)    AWS certifications
  Course (one trainer)         Solutions Architect
    Exam (one or more)           SAA-C03
      Domain > Lessons             Secure architectures > ...
```

Topics, roles and levels are labels on top, so a course can appear under several topics.

| File | What it is |
|---|---|
| `sources.json` | Written by hand: the repositories, labels and learning paths |
| `catalog.json` | Generated: every collection, course, exam and lesson |
| `tools/discover.py` | Looks inside the repositories and writes `catalog.json` |
| `tools/build_site.py` | Writes the pages from `catalog.json` |
| `index.html`, `collections/`, `courses/` | Generated pages: don't edit them |
| `assets/`, `tools/templates/` | Style, script and page shell |

## Update

```bash
python3 tools/discover.py     # read the course repositories
python3 tools/build_site.py   # rebuild the pages
python3 -m http.server        # open http://localhost:8000
```

A weekly GitHub Action does the first two and opens a pull request if something changed.

### A new course in a listed repository

Nothing to add: any folder with a `course.json` is found, and appears in that repository's collection. Discovery reports it as "needs labels". Add its short title, level, topics and roles under `courses` in `sources.json`.

### A new repository (for example Azure or GCP)

Add a collection to `sources.json`:

```json
{
  "id": "azure",
  "short": "Azure",
  "title": "Azure certifications",
  "repos": ["azure-cert"],
  "defaults": {"vendor": "Azure", "type": "Certification", "topics": ["Cloud"]}
}
```

The repository must be public, belong to the same account and be published with GitHub Pages.

### A course in a second collection

Every course has one home collection, the one of its repository. To show it in another one too, add its reference there: `"also": ["llm/agentic-red-teaming"]`. It keeps a single page.

A course without a `course.json` is listed by hand under `declared`: see the Kafka and agents entries.

## Test

```bash
python3 tools/test_discover.py
npm install --prefix /tmp/t jsdom
NODE_PATH=/tmp/t/node_modules node tools/test_site.js
python3 tools/check_links.py
```

## Good to know

The courses were made mainly with AI (Claude), under human guidance. They are free and provided as is, without any guarantee. See [NOTICE.md](NOTICE.md) and [LICENSE](LICENSE).
