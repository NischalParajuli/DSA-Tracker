from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.topics, name="topics"),
    path("questions/", views.questions, name="questions"),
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
