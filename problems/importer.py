"""Bulk adding: a set of common topics, or questions from a CSV file."""
import csv
import io

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Question, Tag, Topic, clean_tag_names

COMMON_TOPICS = [
    "Arrays", "Strings", "Hashing", "Two Pointers", "Sliding Window", "Stacks",
    "Queues", "Linked Lists", "Binary Search", "Recursion", "Sorting", "Trees",
    "Heaps", "Tries", "Graphs", "Backtracking", "Greedy", "Dynamic Programming",
    "Bit Manipulation",
]
MAX_BYTES = 1_000_000
MAX_ROWS = 1000


def get_topic(name, create):
    """Find a shared topic ignoring case; only staff may create a missing one."""
    topic = Topic.objects.filter(name__iexact=name).first()
    if topic:
        return topic, False
    if not create:
        raise ValidationError(f'There is no topic called "{name}".')
    topic = Topic(name=name)
    topic.full_clean()
    topic.save()
    return topic, True


def add_common_topics():
    return sum(get_topic(name, create=True)[1] for name in COMMON_TOPICS)


def split(value):
    return [part.strip() for part in value.split(";") if part.strip()]


def read_rows(upload):
    if upload.size > MAX_BYTES:
        raise ValidationError("The file is larger than 1 MB.")
    try:
        text = upload.read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""))
        reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise ValidationError("Could not read the file. Save it as a UTF-8 CSV.")
    if "title" not in reader.fieldnames:
        raise ValidationError('The first line must name the columns, including "title".')
    if len(rows) > MAX_ROWS:
        raise ValidationError(f"Import at most {MAX_ROWS} questions at a time.")
    return rows


def import_row(user, row):
    cell = lambda name: (row.get(name) or "").strip()
    question = Question(
        user=user,
        title=cell("title"),
        difficulty=cell("difficulty").lower() or Question.Difficulty.EASY,
        url=cell("url"),
        notes=cell("notes"),
    )
    question.full_clean()
    tags = clean_tag_names(split(cell("tags")))
    if any(len(tag) > Tag._meta.get_field("name").max_length for tag in tags):
        raise ValidationError("A tag is too long.")
    # A bad topic name undoes the whole row.
    with transaction.atomic():
        topics = [get_topic(name, user.is_staff)[0] for name in split(cell("topics"))]
        question.save()
        question.topics.set(topics)
        question.set_tags(tags)


def import_questions(user, upload):
    """Return (number added, number already there, problems by line)."""
    added = skipped = 0
    problems = []
    seen = {t.lower() for t in Question.objects.filter(user=user).values_list("title", flat=True)}
    for number, row in enumerate(read_rows(upload), start=2):
        title = (row.get("title") or "").strip()
        if title.lower() in seen:
            skipped += 1
            continue
        try:
            import_row(user, row)
        except ValidationError as error:
            problems.append(f"Row {number}: {'; '.join(error.messages)}")
        else:
            seen.add(title.lower())
            added += 1
    return added, skipped, problems
