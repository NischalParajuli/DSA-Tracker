from collections import Counter
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q
from django.http import Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import pluralize
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .filters import STATUSES, filter_questions
from .forms import AnswerForm, DescriptionForm, QuestionForm, TopicForm, TopicRevisionForm
from .importer import COMMON_TOPICS, add_common_topics, import_questions
from .models import Question, Tag, Topic, TopicProgress
from .reader import paginate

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


def require_staff(user):
    if not user.is_staff:
        raise PermissionDenied


def topics_for(user, topics=None):
    """Shared topics with this user's marks (as .mine) and question counts."""
    topics = Topic.objects.all() if topics is None else topics
    own = Q(questions__user=user)
    topics = list(
        topics.annotate(
            question_count=Count("questions", filter=own),
            solved_count=Count("questions", filter=own & Q(questions__done=True)),
        ).order_by("created_at", "pk")
    )
    saved = {p.topic_id: p for p in TopicProgress.objects.filter(user=user)}
    for topic in topics:
        topic.mine = saved.get(topic.pk) or TopicProgress(user=user)
        topic.mine.topic = topic
    return topics


def topic_totals(user):
    total = Topic.objects.count()
    done = TopicProgress.objects.filter(user=user, done=True).count()
    return {"total": total, "done": done, "percent": round(done * 100 / total) if total else 0}


@login_required
def topics(request):
    if request.method == "POST":
        require_staff(request.user)
    form = TopicForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("topics")
    show = request.GET.get("show", "")
    shown = Topic.objects.all()
    if show == "important":
        shown = shown.filter(progress__user=request.user, progress__important=True)
    elif show == "revision":
        shown = shown.filter(progress__user=request.user, progress__needs_revision=True)
    return render(request, "problems/topics.html", {
        "form": form,
        "show": show,
        "topics": topics_for(request.user, shown),
        "progress": topic_totals(request.user),
    })


def current_page(request, topic, total):
    """The page asked for, else where this user stopped reading."""
    key = f"page:{topic.pk}"
    asked = request.GET.get("page", "")
    number = int(asked) if asked.isdecimal() else request.session.get(key, 1)
    number = max(1, min(number, total or 1))
    if asked:
        request.session[key] = number
    return number


@login_required
def topic_detail(request, pk):
    topic = get_object_or_404(Topic, pk=pk)
    if request.method == "POST":
        require_staff(request.user)
    form = DescriptionForm(request.POST or None, instance=topic)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("topic_detail", pk=pk)
    mine = topic.progress_for(request.user)
    pages = paginate(topic.description)
    number = current_page(request, topic, len(pages))
    my_questions = topic.questions.filter(user=request.user)
    return render(request, "problems/topic_detail.html", {
        "topic": topic,
        "mine": mine,
        "pages": pages,
        "page": pages[number - 1] if pages else None,
        "number": number,
        "form": form,
        "revision_form": TopicRevisionForm(instance=mine),
        "questions": my_questions.prefetch_related("topics", "tags"),
        "progress": progress(my_questions),
    })


@login_required
@require_POST
def topic_revision(request, pk):
    """Let any user pick their own revision date for a topic."""
    topic = get_object_or_404(Topic, pk=pk)
    form = TopicRevisionForm(request.POST, instance=topic.progress_for(request.user))
    if form.is_valid():
        mine = form.save(commit=False)
        mine.needs_revision = bool(mine.revision_date)
        mine.save()
    else:
        messages.error(request, "Enter a valid date.")
    return redirect("topic_detail", pk=pk)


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
        "topics": Topic.objects.all(),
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


def last_seven_days(questions, today):
    """How many questions were solved on each of the past seven days."""
    days = [today - timedelta(days=n) for n in range(6, -1, -1)]
    solved = Counter(
        timezone.localdate(when)
        for when in questions.filter(completed_at__date__gte=days[0])
        .values_list("completed_at", flat=True)
    )
    return [{"date": day, "count": solved[day], "today": day == today} for day in days]


def encouragement(stats, week_total):
    """A short, honest line about where the user stands."""
    if not stats["total"]:
        return "A fresh start. Add your first question and we'll track it from there."
    if stats["done"] == stats["total"]:
        return "Everything on your list is solved. Time to add something harder?"
    if not stats["done"]:
        return "The first one is the hardest. Pick an easy question and get going."
    if not week_total:
        return "It's been a quiet week. One question today gets you moving again."
    if stats["percent"] >= 50:
        return "You're past halfway. Keep that rhythm going."
    return "Nice work this week. Every solved question adds up."


@login_required
def today(request):
    date = timezone.localdate()
    marked = [
        *(
            (item, "Topic") for item in TopicProgress.objects.filter(
                user=request.user, needs_revision=True
            ).select_related("topic")
        ),
        *((item, "Question") for item in Question.objects.filter(user=request.user, needs_revision=True)),
    ]
    due = [pair for pair in marked if not pair[0].revision_date or pair[0].revision_date <= date]
    later = [item for item, _ in marked if item.revision_date and item.revision_date > date]
    return render(request, "problems/today.html", {
        "due": sorted(due, key=lambda pair: pair[0].revision_date or date),
        "next_up": min(later, key=lambda item: item.revision_date, default=None),
    })


def own_item(user, kind, pk):
    """The user's record to tick or mark: their question, or their topic marks."""
    if kind == "question":
        return get_object_or_404(Question, pk=pk, user=user)
    topic = get_object_or_404(Topic, pk=pk)
    return TopicProgress.objects.get_or_create(user=user, topic=topic)[0]


@login_required
@require_POST
def reviewed(request, kind, pk):
    item = own_item(request.user, kind, pk)
    if not item.needs_revision:
        raise Http404
    item.mark_reviewed()
    messages.success(request, f"{item}: next revision on {date_format(item.revision_date, 'j M')}.")
    return back(request, "today")


@login_required
def bulk_add(request):
    if request.method == "POST":
        if request.POST.get("action") == "topics":
            require_staff(request.user)
            count = add_common_topics()
            messages.success(request, f"Added {count} topic{pluralize(count)}.")
            return redirect("topics")
        upload = request.FILES.get("file")
        if not upload:
            messages.error(request, "Choose a CSV file first.")
            return redirect("import")
        try:
            added, skipped, problems = import_questions(request.user, upload)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect("import")
        messages.success(
            request, f"Added {added} question{pluralize(added)}, skipped {skipped} already there."
        )
        for problem in problems[:10]:
            messages.error(request, problem)
        if len(problems) > 10:
            messages.error(request, f"{len(problems) - 10} more rows had problems.")
        return redirect("import" if problems else "questions")
    return render(request, "problems/import.html", {"common": COMMON_TOPICS})


@login_required
def progress_report(request):
    all_questions = Question.objects.filter(user=request.user)
    marks = TopicProgress.objects.filter(user=request.user).select_related("topic")
    today = timezone.localdate()
    revisions = [
        *marks.filter(needs_revision=True),
        *all_questions.filter(needs_revision=True),
    ]
    dated = sorted((i for i in revisions if i.revision_date), key=lambda i: i.revision_date)
    stats = progress(all_questions)
    week = last_seven_days(all_questions, today)
    week_total = sum(day["count"] for day in week)
    return render(request, "problems/progress.html", {
        "week": week,
        "week_total": week_total,
        "message": encouragement(stats, week_total),
        "topic_progress": topic_totals(request.user),
        "question_progress": stats,
        "difficulties": [
            (label, progress(all_questions.filter(difficulty=value)))
            for value, label in Question.Difficulty.choices
        ],
        "topics": topics_for(request.user),
        "due": [i for i in dated if i.revision_date <= today],
        "upcoming": [i for i in dated if i.revision_date > today],
        "undated": [i for i in revisions if not i.revision_date],
        "recent": all_questions.filter(done=True).order_by("-completed_at")[:5],
        "important_count": all_questions.filter(important=True).count(),
        "important_topic_count": marks.filter(important=True).count(),
    })


@login_required
def edit(request, kind, pk):
    if kind == "topic":
        require_staff(request.user)
        item = get_object_or_404(Topic, pk=pk)
        form = TopicForm(request.POST or None, instance=item)
    else:
        item = get_object_or_404(Question, pk=pk, user=request.user)
        form = QuestionForm(request.POST or None, instance=item, user=request.user)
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
    item = own_item(request.user, kind, pk)
    field = request.POST.get("field", "done")
    if field not in TOGGLES:
        return HttpResponseBadRequest("Unknown field.")
    value = request.POST.get("value") == "true"
    if field == "done":
        item.set_done(value)
    else:
        item.set_flag(field, value)
    if request.headers.get("x-requested-with") == "fetch":
        label = date_format(item.revision_date, "j M Y") if item.revision_date else ""
        return JsonResponse({"value": value, "revision_date": label})
    return back(request, f"{kind}s")


@login_required
@require_POST
def delete(request, kind, pk):
    if kind == "topic":
        require_staff(request.user)
        get_object_or_404(Topic, pk=pk).delete()
    else:
        get_object_or_404(Question, pk=pk, user=request.user).delete()
    # Don't go back to the page of the item that no longer exists.
    if reverse(f"{kind}_detail", args=[pk]) in request.META.get("HTTP_REFERER", ""):
        return redirect(f"{kind}s")
    return back(request, f"{kind}s")
