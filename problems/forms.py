from django import forms

from .models import Question, Tag, Topic, clean_tag_names


DATE_INPUT = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class RevisionRulesMixin:
    def clean(self):
        data = super().clean()
        # A newly chosen date marks the item; unmarking it drops the date.
        if data.get("revision_date") and "revision_date" in self.changed_data:
            data["needs_revision"] = True
        elif not data.get("needs_revision"):
            data["revision_date"] = None
        return data


class TopicForm(RevisionRulesMixin, forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["name", "description", "important", "needs_revision", "revision_date"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Binary Search"}),
            "description": forms.Textarea(attrs={"rows": 12}),
            "revision_date": DATE_INPUT,
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user

    def clean_name(self):
        name = self.cleaned_data["name"]
        others = Topic.objects.filter(user=self.instance.user).exclude(pk=self.instance.pk)
        if others.filter(name__iexact=name).exists():
            raise forms.ValidationError("You already have this topic.")
        return name


class DescriptionForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["description"]
        widgets = {
            "description": forms.Textarea(attrs={
                "rows": 14, "placeholder": "Paste or write your notes, links and examples here.",
            }),
        }


class AnswerForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["answer"]
        widgets = {
            "answer": forms.Textarea(attrs={
                "rows": 16, "class": "code", "spellcheck": "false",
                "placeholder": "Write your approach, code and complexity here.",
            }),
        }


class QuestionForm(RevisionRulesMixin, forms.ModelForm):
    tags = forms.CharField(
        required=False, help_text="Separate with commas, e.g. two-pointers, blind75"
    )

    class Meta:
        model = Question
        fields = [
            "title", "topics", "difficulty", "url", "notes", "answer",
            "important", "needs_revision", "revision_date",
        ]
        widgets = {
            "topics": forms.CheckboxSelectMultiple,
            "notes": forms.Textarea(attrs={"rows": 3}),
            "answer": forms.Textarea(attrs={"rows": 8, "class": "code", "spellcheck": "false"}),
            "revision_date": DATE_INPUT,
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user
        # Only offer (and accept) the current user's own topics.
        self.fields["topics"].queryset = Topic.objects.filter(user=user)
        if self.instance.pk:
            self.initial["tags"] = ", ".join(tag.name for tag in self.instance.tags.all())

    def clean_tags(self):
        names = clean_tag_names(self.cleaned_data["tags"].split(","))
        limit = Tag._meta.get_field("name").max_length
        if any(len(name) > limit for name in names):
            raise forms.ValidationError(f"Each tag can be at most {limit} characters.")
        return names

    def _save_m2m(self):
        # "tags" holds names, not objects, so save it ourselves.
        names = self.cleaned_data.pop("tags")
        super()._save_m2m()
        self.instance.set_tags(names)
