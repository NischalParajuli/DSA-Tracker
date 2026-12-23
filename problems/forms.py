from django import forms

from .models import Question, Topic


class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["name"]
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. Binary Search"})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user

    def clean_name(self):
        name = self.cleaned_data["name"]
        others = Topic.objects.filter(user=self.instance.user).exclude(pk=self.instance.pk)
        if others.filter(name__iexact=name).exists():
            raise forms.ValidationError("You already have this topic.")
        return name


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["title", "topic", "difficulty", "url", "notes"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.user = user
        # Only offer (and accept) the current user's own topics.
        self.fields["topic"].queryset = Topic.objects.filter(user=user)
