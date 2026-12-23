from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.topics, name="topics"),
    path("questions/", views.questions, name="questions"),
    path("progress/", views.progress_report, name="progress"),
    path("today/", views.today, name="today"),
    path("import/", views.bulk_add, name="import"),
    path("topics/<int:pk>/revision/", views.topic_revision, name="topic_revision"),
    path("topics/<int:pk>/reviewed/", views.reviewed, {"kind": "topic"}, name="reviewed_topic"),
    path("questions/<int:pk>/reviewed/", views.reviewed, {"kind": "question"}, name="reviewed_question"),
    path("topics/<int:pk>/", views.topic_detail, name="topic_detail"),
    path("questions/<int:pk>/", views.question_detail, name="question_detail"),
    path("topics/<int:pk>/toggle/", views.toggle, {"kind": "topic"}, name="toggle_topic"),
    path("topics/<int:pk>/edit/", views.edit, {"kind": "topic"}, name="edit_topic"),
    path("topics/<int:pk>/delete/", views.delete, {"kind": "topic"}, name="delete_topic"),
    path("questions/<int:pk>/toggle/", views.toggle, {"kind": "question"}, name="toggle_question"),
    path("questions/<int:pk>/edit/", views.edit, {"kind": "question"}, name="edit_question"),
    path("questions/<int:pk>/delete/", views.delete, {"kind": "question"}, name="delete_question"),
    path("signup/", views.signup, name="signup"),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
