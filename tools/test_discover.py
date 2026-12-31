"""Offline tests for discover.py: python3 tools/test_discover.py"""
import copy, json, unittest
from discover import Problem, changes, discover

CFG = {"owner": "o", "pages": "https://o.github.io/", "collections": [
    {"id": "aws", "short": "AWS", "title": "AWS", "repos": ["aws"], "defaults": {"vendor": "AWS", "topics": ["Cloud"]},
     "courses": {"aws/architect": {"title": "Architect", "level": "Beginner", "code": "SAA"}}}]}


def course(exam=True, **kw):
    c = {"title": "T", "description": "D", "storage_key": "k", "domains": {"d": {"name": "Dom", "weight": 1}},
         "exam": {"questions": 65, "minutes": 130} if exam else None, "questions": [1, 2, 3]}
    return json.dumps({**c, **kw})


LESSONS = json.dumps([{"id": "a", "title": "A", "minutes": 4, "domain": "d"}])


class Fake:
    def __init__(self, repos):
        self.repos = repos

    def tree(self, repo):
        if repo not in self.repos:
            raise Problem(repo + ": HTTP 404")
        return list(self.repos[repo])

    def file(self, repo, path):
        if path not in self.repos[repo]:
            raise Problem(path + ": HTTP 404")
        return self.repos[repo][path]


def files(folder="", **kw):
    p = folder + "/" if folder else ""
    return {p + "course.json": course(**kw), p + "lessons/index.json": LESSONS}


class Tests(unittest.TestCase):
    def setUp(self):
        self.cfg = copy.deepcopy(CFG)
        self.repos = {"aws": {"index.html": "", **files("architect")}}

    def run_it(self):
        cat, notes = discover(self.cfg, Fake(self.repos))
        return cat["collections"], " ".join(notes)

    def test_labels_defaults_and_counts(self):
        (c,), notes = self.run_it()
        k = c["courses"][0]
        self.assertEqual((k["id"], k["title"], k["vendor"], k["topics"], k["lessons"], k["questions"]), ("architect", "Architect", "AWS", ["Cloud"], 1, 3))
        self.assertEqual(k["url"], "https://o.github.io/aws/architect/")
        self.assertEqual(k["exams"][0]["name"], "SAA")
        self.assertEqual(c["hub"], "https://o.github.io/aws/")
        self.assertEqual(notes, "")

    def test_new_course_in_known_repo(self):
        self.repos["aws"].update(files("security"))
        (c,), notes = self.run_it()
        new = c["courses"][1]
        self.assertTrue(new["needs_labels"])
        self.assertEqual((new["title"], new["topics"]), ("T", ["Cloud"]))
        self.assertIn("aws/security", notes)

    def test_new_repo_needs_only_config(self):
        self.cfg["collections"].append({"id": "azure", "short": "Azure", "title": "Azure", "repos": ["azure"]})
        self.repos["azure"] = {**files("fundamentals"), **files("data/dp-700")}
        cols, _ = self.run_it()
        self.assertEqual([k["id"] for k in cols[1]["courses"]], ["dp-700", "fundamentals"])

    def test_empty_collection_hidden(self):
        self.cfg["collections"].append({"id": "gcp", "short": "GCP", "title": "GCP", "repos": ["gcp"]})
        self.repos["gcp"] = {"README.md": ""}
        cols, notes = self.run_it()
        self.assertEqual(len(cols), 1)
        self.assertIn("GCP", notes)

    def test_nested_trainer_hub_and_several_exams(self):
        ex = [{"name": n, "questions": 40, "minutes": 60} for n in ("X", "Y")]
        self.repos["aws"].update({"act/index.html": "", **files("act/trainer", exams=ex)})
        k = self.run_it()[0][0]["courses"][1]
        self.assertEqual((k["id"], k["hub"], [e["name"] for e in k["exams"]]), ("act", "https://o.github.io/aws/act/", ["X", "Y"]))

    def test_root_course_without_exam(self):
        self.repos["aws"] = files(exam=False)
        c = self.run_it()[0][0]
        self.assertEqual((c["courses"][0]["id"], c["courses"][0]["url"], c["courses"][0]["exams"]), ("aws", "https://o.github.io/aws/", []))
        self.assertNotIn("hub", c)

    def test_removed_course_reported(self):
        self.repos["aws"] = files("other")
        self.assertIn("**Gone:** `aws/architect`", self.run_it()[1])

    def test_unreadable_or_broken_stops(self):
        for repos in ({}, {"aws": {"a/course.json": course()}}, {"aws": {"a/course.json": "{", "a/lessons/index.json": LESSONS}},
                      {"aws": {"a/course.json": course(domains={}), "a/lessons/index.json": LESSONS}}, {"aws": {"a/course.json": "{}", "a/lessons/index.json": "[]"}}):
            self.repos = repos
            with self.assertRaises(Problem):
                self.run_it()

    def test_declared_from_question_files(self):
        self.cfg["collections"][0]["declared"] = [{"id": "q", "title": "Q", "repo": "aws", "url": "u", "question_files": "q/*.json", "question_order": ["b"]}]
        for n in "abc":
            self.repos["aws"][f"q/{n}.json"] = json.dumps({"name": n, "questions": [1, 2]})
        k = self.run_it()[0][0]["courses"][1]
        self.assertEqual((k["questions"], [l["title"] for l in k["syllabus"][0]["lessons"]]), (6, ["b", "a", "c"]))

    def test_changes(self):
        a, _ = discover(self.cfg, Fake(self.repos))
        self.repos["aws"].update(files("architect", questions=[1]))
        b, _ = discover(self.cfg, Fake(self.repos))
        self.assertIn("questions 3 → 1", changes(a, b)[0])
        self.assertTrue(changes({}, b)[0].startswith("Added"))
        self.assertTrue(changes(b, {})[0].startswith("Removed"))


if __name__ == "__main__":
    unittest.main()
