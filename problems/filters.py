from django.db.models import Q
from django.utils import timezone

from .models import Question

STATUSES = {
    "unsolved": "Unsolved",
    "solved": "Solved",
    "revision": "Marked for revision",
    "due": "Revision due",
}


def filter_questions(queryset, params):
    """Apply the search box and filters. Unknown values are ignored."""
    search = params.get("q", "").strip()
    if search:
        matches = Question.objects.filter(
            Q(title__icontains=search)
            | Q(notes__icontains=search)
            | Q(answer__icontains=search)
            | Q(tags__name__icontains=search)
        )
        queryset = queryset.filter(pk__in=matches.values("pk"))

    topic = params.get("topic", "")
    if topic.isdecimal():
        queryset = queryset.filter(topics__pk=topic)

    tag = params.get("tag", "")
    if tag:
        queryset = queryset.filter(tags__name=tag.lower())

    difficulty = params.get("difficulty", "")
    if difficulty in Question.Difficulty.values:
        queryset = queryset.filter(difficulty=difficulty)

    status = params.get("status", "")
    if status == "solved":
        queryset = queryset.filter(done=True)
    elif status == "unsolved":
        queryset = queryset.filter(done=False)
    elif status == "revision":
        queryset = queryset.filter(needs_revision=True)
    elif status == "due":
        queryset = queryset.filter(revision_date__lte=timezone.localdate())

    if params.get("important") in ("1", "true"):
        queryset = queryset.filter(important=True)

    return queryset
