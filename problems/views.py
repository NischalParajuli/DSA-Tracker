from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .filters import STATUSES, filter_questions
from .forms import AnswerForm, DescriptionForm, QuestionForm, TopicForm
from .models import Question, Tag, Topic

MODELS = {"topic": Topic, "question": Question}
FORMS = {"topic": TopicForm, "question": QuestionForm}
TOGGLES = {"done", "important", "needs_revision"}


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


def with_question_counts(topics):
    return topics.annotate(
        question_count=Count("questions"),
        solved_count=Count("questions", filter=Q(questions__done=True)),
    ).order_by("created_at", "pk")


@login_required
def topics(request):
    form = TopicForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("topics")
    user_topics = Topic.objects.filter(user=request.user)
    show = request.GET.get("show", "")
    shown = user_topics
    if show == "important":
        shown = shown.filter(important=True)
    elif show == "revision":
        shown = shown.filter(needs_revision=True)
    return render(request, "problems/topics.html", {
        "form": form,
        "show": show,
        "topics": with_question_counts(shown),
        "progress": progress(user_topics),
    })


@login_required
def topic_detail(request, pk):
    topic = get_object_or_404(Topic, pk=pk, user=request.user)
    form = DescriptionForm(request.POST or None, instance=topic)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("topic_detail", pk=pk)
    return render(request, "problems/topic_detail.html", {
        "topic": topic,
        "form": form,
        "questions": topic.questions.prefetch_related("topics", "tags"),
        "progress": progress(topic.questions.all()),
    })


@login_required
def questions(request):
    form = QuestionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("questions")
    user_questions = filter_questions(Question.objects.filter(user=request.user), request.GET)
    return render(request, "problems/questions.html", {
        "form": form,
        "questions": user_questions.prefetch_related("topics", "tags"),
        "topics": Topic.objects.filter(user=request.user),
        "tags": Tag.objects.filter(user=request.user, questions__isnull=False).distinct(),
        "difficulties": Question.Difficulty.choices,
        "statuses": STATUSES.items(),
        "filters": request.GET,
        "filtered": any(request.GET.values()),
        "progress": progress(user_questions),
    })


@login_required
def question_detail(request, pk):
    question = get_object_or_404(Question, pk=pk, user=request.user)
    form = AnswerForm(request.POST or None, instance=question)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("question_detail", pk=pk)
    return render(request, "problems/question_detail.html", {"question": question, "form": form})


@login_required
def progress_report(request):
    all_questions = Question.objects.filter(user=request.user)
    all_topics = Topic.objects.filter(user=request.user)
    today = timezone.localdate()
    revisions = [
        *all_topics.filter(needs_revision=True),
        *all_questions.filter(needs_revision=True),
    ]
    dated = sorted((i for i in revisions if i.revision_date), key=lambda i: i.revision_date)
    return render(request, "problems/progress.html", {
        "topic_progress": progress(all_topics),
        "question_progress": progress(all_questions),
        "difficulties": [
            (label, progress(all_questions.filter(difficulty=value)))
            for value, label in Question.Difficulty.choices
        ],
        "topics": with_question_counts(all_topics),
        "due": [i for i in dated if i.revision_date <= today],
        "upcoming": [i for i in dated if i.revision_date > today],
        "undated": [i for i in revisions if not i.revision_date],
        "recent": all_questions.filter(done=True).order_by("-completed_at")[:5],
        "important_count": all_questions.filter(important=True).count(),
        "important_topic_count": all_topics.filter(important=True).count(),
    })


@login_required
def edit(request, kind, pk):
    item = get_object_or_404(MODELS[kind], pk=pk, user=request.user)
    form = FORMS[kind](request.POST or None, instance=item, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect(f"{kind}_detail", pk=pk)
    return render(request, "problems/edit.html", {"form": form, "kind": kind, "item": item})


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
    field = request.POST.get("field", "done")
    if field not in TOGGLES:
        return HttpResponseBadRequest("Unknown field.")
    value = request.POST.get("value") == "true"
    if field == "done":
        item.set_done(value)
    else:
        item.set_flag(field, value)
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"value": value})
    return back(request, f"{kind}s")


@login_required
@require_POST
def delete(request, kind, pk):
    get_object_or_404(MODELS[kind], pk=pk, user=request.user).delete()
    # Don't go back to the page of the item that no longer exists.
    if reverse(f"{kind}_detail", args=[pk]) in request.META.get("HTTP_REFERER", ""):
        return redirect(f"{kind}s")
    return back(request, f"{kind}s")
