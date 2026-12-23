from datetime import timedelta

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .importer import COMMON_TOPICS
from .models import Question, Topic, TopicProgress
from .reader import paginate
from .templatetags.markup import markdown


class TrackerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.other = User.objects.create_user("bob", password="s3cure-pass-123")
        self.topic = Topic.objects.create(name="Arrays")
        self.foreign = Topic.objects.create(name="Graphs")

    def test_pages_require_login(self):
        for name in ["topics", "questions"]:
            response = self.client.get(reverse(name))
            self.assertRedirects(response, f"{reverse('login')}?next={reverse(name)}")

    def test_signup_logs_in(self):
        response = self.client.post(reverse("signup"), {
            "username": "carol",
            "password1": "s3cure-pass-123",
            "password2": "s3cure-pass-123",
        })
        self.assertRedirects(response, reverse("topics"))

    def make_staff(self):
        self.user.is_staff = True
        self.user.save()

    def test_add_topic_and_reject_duplicate(self):
        self.make_staff()
        self.client.force_login(self.user)
        self.client.post(reverse("topics"), {"name": "Trees"})
        response = self.client.post(reverse("topics"), {"name": "trees"})
        self.assertContains(response, "This topic already exists.")
        self.assertEqual(Topic.objects.filter(name__iexact="trees").count(), 1)

    def test_toggle(self):
        self.client.force_login(self.user)
        url = reverse("toggle_topic", args=[self.topic.pk])
        response = self.client.post(url, {"value": "true"}, headers={"x-requested-with": "fetch"})
        self.assertEqual(response.json(), {"value": True, "revision_date": ""})
        self.assertIsNotNone(self.topic.progress_for(self.user).completed_at)
        # Ticking a shared topic is private to the person who ticked it.
        self.assertFalse(self.topic.progress_for(self.other).done)
        self.client.post(url, {"value": "false"})
        self.assertFalse(self.topic.progress_for(self.user).done)
        self.assertIsNone(self.topic.progress_for(self.user).completed_at)

    def test_cannot_touch_other_users_items(self):
        theirs = Question.objects.create(user=self.other, title="Theirs")
        self.client.force_login(self.user)
        for name in ["toggle_question", "delete_question", "edit_question"]:
            response = self.client.post(reverse(name, args=[theirs.pk]), {"value": "true"})
            self.assertEqual(response.status_code, 404)

    def test_normal_users_can_read_but_not_change_topics(self):
        self.client.force_login(self.user)
        page = self.client.get(reverse("topics"))
        self.assertContains(page, "Arrays")
        self.assertNotContains(page, "Add topic")
        self.assertNotContains(page, reverse("delete_topic", args=[self.topic.pk]))
        detail = reverse("topic_detail", args=[self.topic.pk])
        self.assertNotContains(self.client.get(detail), "Save material")
        for url, data in [
            (reverse("topics"), {"name": "Mine"}),
            (detail, {"description": "changed"}),
            (reverse("edit_topic", args=[self.topic.pk]), {"name": "Mine"}),
            (reverse("delete_topic", args=[self.topic.pk]), {}),
            (reverse("import"), {"action": "topics"}),
        ]:
            self.assertEqual(self.client.post(url, data).status_code, 403, url)
        self.topic.refresh_from_db()
        self.assertEqual((self.topic.name, self.topic.description), ("Arrays", ""))
        self.assertEqual(Topic.objects.count(), 2)

    def test_normal_users_can_add_questions_to_topics(self):
        self.client.force_login(self.user)
        self.client.post(reverse("questions"), {
            "title": "Mine", "topics": [self.topic.pk], "difficulty": "easy",
        })
        self.assertEqual(Question.objects.get().user, self.user)
        # Others see the topic, but not this question.
        self.client.force_login(self.other)
        page = self.client.get(reverse("topic_detail", args=[self.topic.pk]))
        self.assertNotContains(page, "Mine")
        self.assertEqual(page.context["progress"]["total"], 0)

    def test_edit(self):
        self.make_staff()
        self.client.force_login(self.user)
        url = reverse("edit_topic", args=[self.topic.pk])
        self.assertContains(self.client.get(url), "Arrays")
        # Changing only the capitalisation is not a duplicate of itself.
        self.assertRedirects(
            self.client.post(url, {"name": "ARRAYS"}), reverse("topic_detail", args=[self.topic.pk])
        )
        Topic.objects.create(name="Trees")
        self.assertContains(self.client.post(url, {"name": "trees"}), "This topic already exists.")
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.name, "ARRAYS")

        question = Question.objects.create(user=self.user, title="Two Sum")
        self.client.post(reverse("edit_question", args=[question.pk]), {
            "title": "3Sum", "topics": [self.topic.pk], "difficulty": "medium",
        })
        question.refresh_from_db()
        self.assertEqual((question.title, list(question.topics.all())), ("3Sum", [self.topic]))

    def test_add_and_filter_questions(self):
        self.client.force_login(self.user)
        self.client.post(reverse("questions"), {
            "title": "Two Sum", "topics": [self.topic.pk], "difficulty": "easy",
        })
        response = self.client.get(reverse("questions"), {"topic": self.topic.pk})
        self.assertContains(response, "Two Sum")


class ApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        other = User.objects.create_user("bob", password="s3cure-pass-123")
        self.foreign = Topic.objects.create(name="Graphs")

    def test_requires_login(self):
        self.assertEqual(self.client.get("/api/topics/").status_code, 403)
        for name in ["schema", "docs"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_docs_load(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("docs")), "swagger-ui")
        self.assertContains(self.client.get(reverse("schema")), "/api/topics/")

    def test_crud_and_completion(self):
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        response = self.client.post("/api/topics/", {"name": "Trees"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.post("/api/topics/", {"name": "trees"}).status_code, 400)
        url = f"/api/topics/{response.json()['id']}/"
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_normal_user_reads_topics_and_tracks_progress(self):
        self.client.force_login(self.user)
        url = f"/api/topics/{self.foreign.pk}/"
        self.assertEqual(self.client.get("/api/topics/").json()[0]["name"], "Graphs")
        self.assertEqual(self.client.post("/api/topics/", {"name": "x"}).status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        patch = self.client.patch(url, {"name": "x"}, content_type="application/json")
        self.assertEqual(patch.status_code, 403)
        patch = lambda data: self.client.patch(
            url + "progress/", data, content_type="application/json"
        ).json()
        self.assertIsNotNone(patch({"done": True})["completed_at"])
        self.assertTrue(self.client.get(url).json()["my_progress"]["done"])
        self.assertIsNone(patch({"done": False})["completed_at"])
        self.assertEqual(self.client.post(url + "reviewed/").status_code, 400)
        patch({"needs_revision": True})
        self.assertEqual(self.client.post(url + "reviewed/").json()["review_count"], 1)

    def test_questions_are_private(self):
        Question.objects.create(user=User.objects.get(username="bob"), title="Theirs")
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/api/questions/").json(), [])

class StudyFeatureTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)
        self.arrays = Topic.objects.create(name="Arrays")
        self.hashing = Topic.objects.create(name="Hashing")

    def add(self, **data):
        response = self.client.post(reverse("questions"), {"difficulty": "easy", **data})
        self.assertEqual(response.status_code, 302)
        return Question.objects.get(title=data["title"])

    def titles(self, **params):
        response = self.client.get(reverse("questions"), params)
        return sorted(q.title for q in response.context["questions"])

    def test_material_and_answer(self):
        url = reverse("topic_detail", args=[self.arrays.pk])
        self.client.post(url, {"description": "Use <two> pointers"})
        self.assertContains(self.client.get(url), "Use &lt;two&gt; pointers")
        question = self.add(title="Two Sum")
        url = reverse("question_detail", args=[question.pk])
        self.client.post(url, {"answer": "Store complements in a dict."})
        self.assertContains(self.client.get(url), "Store complements in a dict.")

    def test_topics_tags_search_and_filters(self):
        two_sum = self.add(
            title="Two Sum", topics=[self.arrays.pk, self.hashing.pk],
            tags="Blind75, lookup, blind75", important="on",
        )
        self.add(title="Trap Water", topics=[self.arrays.pk], difficulty="hard", tags="lookup")
        self.assertEqual([t.name for t in two_sum.tags.all()], ["blind75", "lookup"])
        self.assertEqual(self.titles(topic=self.hashing.pk), ["Two Sum"])
        self.assertEqual(self.titles(topic=self.arrays.pk, difficulty="hard"), ["Trap Water"])
        # A search matching several tags must not list a question twice.
        self.assertEqual(self.titles(q="l"), ["Trap Water", "Two Sum"])
        self.assertEqual(self.titles(tag="blind75", important="1"), ["Two Sum"])
        self.assertEqual(self.titles(status="solved"), [])
        two_sum.set_done(True)
        self.assertEqual(self.titles(status="solved"), ["Two Sum"])

    def test_revision(self):
        today = timezone.localdate()
        question = self.add(title="Due", revision_date=today.isoformat())
        self.add(title="Later", revision_date=(today + timedelta(days=7)).isoformat())
        self.assertTrue(question.needs_revision)
        self.assertEqual(self.titles(status="due"), ["Due"])
        self.assertEqual(self.titles(status="revision"), ["Due", "Later"])
        self.client.post(
            reverse("toggle_question", args=[question.pk]),
            {"field": "needs_revision", "value": "false"},
        )
        question.refresh_from_db()
        self.assertFalse(question.needs_revision)
        self.assertIsNone(question.revision_date)

    def test_only_listed_fields_can_be_toggled(self):
        question = self.add(title="Safe")
        url = reverse("toggle_question", args=[question.pk])
        self.assertEqual(self.client.post(url, {"field": "user", "value": "true"}).status_code, 400)

    def test_every_page_renders(self):
        question = self.add(title="Two Sum", topics=[self.arrays.pk], revision_date="2020-01-01")
        for url in [
            reverse("topics"), reverse("questions"), reverse("progress"),
            reverse("topic_detail", args=[self.arrays.pk]),
            reverse("question_detail", args=[question.pk]),
            reverse("edit_topic", args=[self.arrays.pk]),
            reverse("edit_question", args=[question.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_api_tags_topics_and_revision(self):
        response = self.client.post("/api/questions/", {
            "title": "Two Sum", "topics": [self.arrays.pk, self.hashing.pk],
            "tags": ["Blind75"], "revision_date": "2020-01-01", "answer": "dict",
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["tags"], ["blind75"])
        self.assertTrue(response.json()["needs_revision"])
        found = self.client.get("/api/questions/", {"status": "due", "q": "dict"}).json()
        self.assertEqual(len(found), 1)
        url = f"/api/questions/{found[0]['id']}/"
        patched = self.client.patch(url, {"needs_revision": False}, content_type="application/json")
        self.assertIsNone(patched.json()["revision_date"])
        self.assertEqual(patched.json()["tags"], ["blind75"])

    def test_cannot_see_other_users_questions(self):
        other = User.objects.create_user("bob", password="s3cure-pass-123")
        question = Question.objects.create(user=other, title="Secret")
        url = reverse("question_detail", args=[question.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.titles(), [])

    def test_topic_marks_and_revision(self):
        url = reverse("toggle_topic", args=[self.arrays.pk])
        for field in ["important", "needs_revision"]:
            self.client.post(url, {"field": field, "value": "true"})
        mine = self.arrays.progress_for(self.user)
        self.assertTrue(mine.important and mine.needs_revision)
        shown = self.client.get(reverse("topics"), {"show": "important"}).context["topics"]
        self.assertEqual(list(shown), [self.arrays])
        self.client.post(
            reverse("topic_revision", args=[self.hashing.pk]), {"revision_date": "2020-01-01"}
        )
        due = self.client.get(reverse("progress")).context["due"]
        self.assertEqual([str(item) for item in due], ["Hashing"])

    def test_progress_week_and_message(self):
        url = reverse("progress")
        self.assertContains(self.client.get(url), "A fresh start")
        self.add(title="Two Sum").set_done(True)
        self.add(title="3Sum")
        context = self.client.get(url).context
        self.assertEqual(context["week_total"], 1)
        self.assertEqual(context["week"][-1]["count"], 1)
        self.assertIn("halfway", context["message"])


class RevisionLoopTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.client.force_login(self.user)
        self.question = Question.objects.create(user=self.user, title="Two Sum")

    def days_ahead(self):
        self.question.refresh_from_db()
        return (self.question.revision_date - timezone.localdate()).days

    def make_due(self):
        Question.objects.filter(pk=self.question.pk).update(revision_date=timezone.localdate())

    def test_gaps_grow_and_unmarking_resets(self):
        self.question.set_flag("needs_revision", True)
        self.assertEqual(self.days_ahead(), 1)
        url = reverse("reviewed_question", args=[self.question.pk])
        for expected in [3, 7, 21, 21]:
            self.make_due()
            self.assertContains(self.client.get(reverse("today")), "Two Sum")
            self.client.post(url)
            self.assertEqual(self.days_ahead(), expected)
        self.question.set_flag("needs_revision", False)
        self.question.refresh_from_db()
        self.assertEqual((self.question.revision_date, self.question.review_count), (None, 0))
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_api_reviewed(self):
        url = f"/api/questions/{self.question.pk}/reviewed/"
        self.assertEqual(self.client.post(url).status_code, 400)
        self.question.set_flag("needs_revision", True)
        self.assertEqual(self.client.post(url).json()["review_count"], 1)

    def test_cannot_review_other_users_marks(self):
        other = User.objects.create_user("bob", password="s3cure-pass-123")
        topic = Topic.objects.create(name="Graphs")
        TopicProgress.objects.create(user=other, topic=topic, needs_revision=True)
        response = self.client.post(reverse("reviewed_topic", args=[topic.pk]))
        self.assertEqual(response.status_code, 404)


class MarkdownTests(SimpleTestCase):
    def test_code_is_highlighted(self):
        html = markdown("```python\ndef f():\n    pass\n```")
        self.assertIn('class="highlight"', html)
        self.assertIn('<span class="k">def</span>', html)

    def test_unsafe_input_is_neutralised(self):
        html = markdown("<script>alert(1)</script>\n\n[x](javascript:alert(1))\n\n```<img>\n<b>\n```")
        for bad in ["<script", "<img", "<b>", 'href="javascript']:
            self.assertNotIn(bad, html)


class ImportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.user.is_staff = True
        self.user.save()
        self.client.force_login(self.user)

    def test_normal_user_import_cannot_create_topics(self):
        self.user.is_staff = False
        self.user.save()
        Topic.objects.create(name="Arrays")
        result = self.upload("title,topics\nOk,arrays\nNo,Brand New\n")
        self.assertIn("Added 1 question, skipped 0 already there.", result)
        self.assertIn("no topic called", result[1])
        self.assertEqual(Topic.objects.count(), 1)

    def upload(self, text):
        file = SimpleUploadedFile("q.csv", text.encode("utf-8-sig"), content_type="text/csv")
        response = self.client.post(reverse("import"), {"action": "csv", "file": file}, follow=True)
        return [str(m) for m in response.context["messages"]]

    def test_common_topics_skip_existing(self):
        Topic.objects.create(name="arrays")
        for _ in range(2):
            self.client.post(reverse("import"), {"action": "topics"})
        self.assertEqual(Topic.objects.count(), len(COMMON_TOPICS))

    def test_csv(self):
        text = (
            "Title,Difficulty,Topics,Tags\n"
            "Two Sum,Easy,Arrays;Hashing,Blind75\n"
            "two sum,easy,,\n"
            "Broken,impossible,Nowhere,\n"
        )
        result = self.upload(text)
        self.assertIn("Added 1 question, skipped 1 already there.", result)
        self.assertTrue(result[1].startswith("Row 4:"))
        question = Question.objects.get()
        self.assertEqual(sorted(t.name for t in question.topics.all()), ["Arrays", "Hashing"])
        self.assertEqual([t.name for t in question.tags.all()], ["blind75"])
        self.assertFalse(Topic.objects.filter(name="Nowhere").exists())

    def test_bad_file(self):
        self.assertIn("title", self.upload("name\nx\n")[0])
        self.assertFalse(Question.objects.exists())


class ReaderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.client.force_login(self.user)

    def test_headings_and_rules_start_pages(self):
        pages = paginate("# One\ntext\n\n## Two\nmore\n\n---\n\nlast <b>")
        self.assertEqual([p["title"] for p in pages], ["One", "Two", ""])
        self.assertIn("&lt;b&gt;", pages[2]["html"])

    def test_long_text_is_split_but_code_is_not(self):
        pages = paginate("A sentence here. " * 500)
        self.assertGreater(len(pages), 3)
        self.assertEqual(sum(p["html"].count("A sentence here.") for p in pages), 500)
        self.assertEqual(len(paginate("```python\n" + "x = 1\n" * 1000 + "```")), 1)
        self.assertEqual(paginate(""), [])

    def test_reading_position_is_remembered(self):
        topic = Topic.objects.create(name="Arrays", description="# A\none\n\n# B\ntwo")
        url = reverse("topic_detail", args=[topic.pk])
        self.assertContains(self.client.get(url), "Page 1 of 2")
        self.assertContains(self.client.get(url, {"page": 2}), "Page 2 of 2")
        self.assertContains(self.client.get(url), "Page 2 of 2")
        self.assertContains(self.client.get(url, {"page": 99}), "Page 2 of 2")
