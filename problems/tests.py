from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Question, Topic


class TrackerTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.other = User.objects.create_user("bob", password="s3cure-pass-123")
        self.topic = Topic.objects.create(user=self.user, name="Arrays")
        self.foreign = Topic.objects.create(user=self.other, name="Graphs")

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

    def test_add_topic_and_reject_duplicate(self):
        self.client.force_login(self.user)
        self.client.post(reverse("topics"), {"name": "Trees"})
        response = self.client.post(reverse("topics"), {"name": "trees"})
        self.assertContains(response, "You already have this topic.")
        self.assertEqual(Topic.objects.filter(user=self.user, name__iexact="trees").count(), 1)

    def test_toggle(self):
        self.client.force_login(self.user)
        url = reverse("toggle_topic", args=[self.topic.pk])
        response = self.client.post(url, {"value": "true"}, headers={"x-requested-with": "fetch"})
        self.assertEqual(response.json(), {"value": True})
        self.topic.refresh_from_db()
        self.assertIsNotNone(self.topic.completed_at)
        self.client.post(url, {"value": "false"})
        self.topic.refresh_from_db()
        self.assertFalse(self.topic.done)
        self.assertIsNone(self.topic.completed_at)

    def test_cannot_touch_other_users_items(self):
        self.client.force_login(self.user)
        for name in ["toggle_topic", "delete_topic"]:
            response = self.client.post(reverse(name, args=[self.foreign.pk]), {"value": "true"})
            self.assertEqual(response.status_code, 404)
        self.client.post(reverse("questions"), {
            "title": "Sneaky", "topics": [self.foreign.pk], "difficulty": "easy",
        })
        self.assertFalse(Question.objects.exists())

    def test_edit(self):
        self.client.force_login(self.user)
        url = reverse("edit_topic", args=[self.topic.pk])
        self.assertContains(self.client.get(url), "Arrays")
        # Changing only the capitalisation is not a duplicate of itself.
        self.assertRedirects(
            self.client.post(url, {"name": "ARRAYS"}), reverse("topic_detail", args=[self.topic.pk])
        )
        Topic.objects.create(user=self.user, name="Trees")
        self.assertContains(self.client.post(url, {"name": "trees"}), "You already have this topic.")
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.name, "ARRAYS")

        question = Question.objects.create(user=self.user, title="Two Sum")
        self.client.post(reverse("edit_question", args=[question.pk]), {
            "title": "3Sum", "topics": [self.topic.pk], "difficulty": "medium",
        })
        question.refresh_from_db()
        self.assertEqual((question.title, list(question.topics.all())), ("3Sum", [self.topic]))

    def test_cannot_edit_other_users_items(self):
        self.client.force_login(self.user)
        url = reverse("edit_topic", args=[self.foreign.pk])
        self.assertEqual(self.client.post(url, {"name": "Mine"}).status_code, 404)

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
        self.foreign = Topic.objects.create(user=other, name="Graphs")

    def test_requires_login(self):
        self.assertEqual(self.client.get("/api/topics/").status_code, 403)
        for name in ["schema", "docs"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_docs_load(self):
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("docs")), "swagger-ui")
        self.assertContains(self.client.get(reverse("schema")), "/api/topics/")

    def test_crud_and_completion(self):
        self.client.force_login(self.user)
        response = self.client.post("/api/topics/", {"name": "Trees"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.post("/api/topics/", {"name": "trees"}).status_code, 400)
        url = f"/api/topics/{response.json()['id']}/"
        patch = lambda done: self.client.patch(url, {"done": done}, content_type="application/json").json()
        self.assertIsNotNone(patch(True)["completed_at"])
        self.assertIsNone(patch(False)["completed_at"])
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_isolated_between_users(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/api/topics/").json(), [])
        self.assertEqual(self.client.delete(f"/api/topics/{self.foreign.pk}/").status_code, 404)
        response = self.client.post("/api/questions/", {"title": "x", "topics": [self.foreign.pk]})
        self.assertEqual(response.status_code, 400)


class StudyFeatureTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", password="s3cure-pass-123")
        self.client.force_login(self.user)
        self.arrays = Topic.objects.create(user=self.user, name="Arrays")
        self.hashing = Topic.objects.create(user=self.user, name="Hashing")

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

    def test_cannot_see_other_users_pages(self):
        other = User.objects.create_user("bob", password="s3cure-pass-123")
        topic = Topic.objects.create(user=other, name="Graphs")
        question = Question.objects.create(user=other, title="Secret")
        for url in [
            reverse("topic_detail", args=[topic.pk]),
            reverse("question_detail", args=[question.pk]),
        ]:
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.titles(), [])

    def test_topic_marks_and_revision(self):
        url = reverse("toggle_topic", args=[self.arrays.pk])
        for field in ["important", "needs_revision"]:
            self.client.post(url, {"field": field, "value": "true"})
        self.arrays.refresh_from_db()
        self.assertTrue(self.arrays.important and self.arrays.needs_revision)
        shown = self.client.get(reverse("topics"), {"show": "important"}).context["topics"]
        self.assertEqual(list(shown), [self.arrays])
        self.client.post(reverse("edit_topic", args=[self.hashing.pk]), {
            "name": "Hashing", "revision_date": "2020-01-01",
        })
        due = self.client.get(reverse("progress")).context["due"]
        self.assertEqual(due, [self.hashing])
