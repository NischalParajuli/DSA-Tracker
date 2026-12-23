from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import QuestionForm, TopicForm
from .models import Question, Topic

MODELS = {"topic": Topic, "question": Question}
FORMS = {"topic": TopicForm, "question": QuestionForm}


def signup(request):
    if request.user.is_authenticated:
        return redirect("topics")
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("topics")
    return render(request, "registration/signup.html", {"form": form})


def progress(queryset):
    stats = queryset.aggregate(total=Count("pk"), done=Count("pk", filter=Q(done=True)))
    stats["percent"] = round(stats["done"] * 100 / stats["total"]) if stats["total"] else 0
    return stats


@login_required
def topics(request):
    form = TopicForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("topics")
    user_topics = Topic.objects.filter(user=request.user).annotate(
        question_count=Count("questions"),
        solved_count=Count("questions", filter=Q(questions__done=True)),
    ).order_by("created_at", "pk")
    return render(request, "problems/topics.html", {
        "form": form,
        "topics": user_topics,
        "progress": progress(Topic.objects.filter(user=request.user)),
    })


@login_required
def questions(request):
    form = QuestionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("questions")
    user_questions = Question.objects.filter(user=request.user)
    topic_id = request.GET.get("topic", "")
    if topic_id.isdecimal():
        user_questions = user_questions.filter(topic_id=topic_id)
    else:
        topic_id = ""
    return render(request, "problems/questions.html", {
        "form": form,
        "questions": user_questions.select_related("topic"),
        "topics": Topic.objects.filter(user=request.user),
        "selected_topic": topic_id,
        "progress": progress(user_questions),
    })


@login_required
def edit(request, kind, pk):
    item = get_object_or_404(MODELS[kind], pk=pk, user=request.user)
    form = FORMS[kind](request.POST or None, instance=item, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect(f"{kind}s")
    return render(request, "problems/edit.html", {"form": form, "kind": kind})


def back(request, fallback):
    """Return to the page the form was posted from, if it is on this site."""
    referer = request.META.get("HTTP_REFERER", "")
    if url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        return redirect(referer)
    return redirect(fallback)


@login_required
@require_POST
def toggle(request, kind, pk):
    item = get_object_or_404(MODELS[kind], pk=pk, user=request.user)
    item.set_done(request.POST.get("done") == "true")
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"done": item.done})
    return back(request, f"{kind}s")


@login_required
@require_POST
def delete(request, kind, pk):
    get_object_or_404(MODELS[kind], pk=pk, user=request.user).delete()
    return back(request, f"{kind}s")
