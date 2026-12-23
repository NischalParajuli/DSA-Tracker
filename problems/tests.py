from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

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
        response = self.client.post(url, {"done": "true"}, headers={"x-requested-with": "fetch"})
        self.assertEqual(response.json(), {"done": True})
        self.topic.refresh_from_db()
        self.assertIsNotNone(self.topic.completed_at)
        self.client.post(url, {"done": "false"})
        self.topic.refresh_from_db()
        self.assertFalse(self.topic.done)
        self.assertIsNone(self.topic.completed_at)

    def test_cannot_touch_other_users_items(self):
        self.client.force_login(self.user)
        for name in ["toggle_topic", "delete_topic"]:
            response = self.client.post(reverse(name, args=[self.foreign.pk]), {"done": "true"})
            self.assertEqual(response.status_code, 404)
        self.client.post(reverse("questions"), {
            "title": "Sneaky", "topic": self.foreign.pk, "difficulty": "easy",
        })
        self.assertFalse(Question.objects.exists())

    def test_edit(self):
        self.client.force_login(self.user)
        url = reverse("edit_topic", args=[self.topic.pk])
        self.assertContains(self.client.get(url), "Arrays")
        # Changing only the capitalisation is not a duplicate of itself.
        self.assertRedirects(self.client.post(url, {"name": "ARRAYS"}), reverse("topics"))
        Topic.objects.create(user=self.user, name="Trees")
        self.assertContains(self.client.post(url, {"name": "trees"}), "You already have this topic.")
        self.topic.refresh_from_db()
        self.assertEqual(self.topic.name, "ARRAYS")

        question = Question.objects.create(user=self.user, title="Two Sum")
        self.client.post(reverse("edit_question", args=[question.pk]), {
            "title": "3Sum", "topic": self.topic.pk, "difficulty": "medium",
        })
        question.refresh_from_db()
        self.assertEqual((question.title, question.topic), ("3Sum", self.topic))

    def test_cannot_edit_other_users_items(self):
        self.client.force_login(self.user)
        url = reverse("edit_topic", args=[self.foreign.pk])
        self.assertEqual(self.client.post(url, {"name": "Mine"}).status_code, 404)

    def test_add_and_filter_questions(self):
        self.client.force_login(self.user)
        self.client.post(reverse("questions"), {
            "title": "Two Sum", "topic": self.topic.pk, "difficulty": "easy",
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
        response = self.client.post("/api/questions/", {"title": "x", "topic": self.foreign.pk})
        self.assertEqual(response.status_code, 400)
