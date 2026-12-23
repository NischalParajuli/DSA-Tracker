from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.routers import SimpleRouter

from .filters import STATUSES, filter_questions
from .models import Question, Topic
from .serializers import QuestionSerializer, TopicSerializer


class OwnedViewSet(viewsets.ModelViewSet):
    """CRUD limited to the logged-in user's own records."""

    lookup_value_converter = "int"

    def get_queryset(self):
        queryset = super().get_queryset()
        # The schema generator calls this without a real user.
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        return queryset.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


@extend_schema(tags=["Topics"])
class TopicViewSet(OwnedViewSet):
    queryset = Topic.objects.all()
    serializer_class = TopicSerializer


@extend_schema(tags=["Questions"])
@extend_schema_view(
    list=extend_schema(parameters=[
        OpenApiParameter("q", str, description="Search title, notes, answer and tags."),
        OpenApiParameter("topic", int, description="Topic id."),
        OpenApiParameter("tag", str, description="Exact tag name."),
        OpenApiParameter("difficulty", str, enum=Question.Difficulty.values),
        OpenApiParameter("status", str, enum=list(STATUSES)),
        OpenApiParameter("important", bool, description="Only important questions."),
    ])
)
class QuestionViewSet(OwnedViewSet):
    queryset = Question.objects.prefetch_related("topics", "tags")
    serializer_class = QuestionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            queryset = filter_questions(queryset, self.request.query_params)
        return queryset


router = SimpleRouter()
router.register("topics", TopicViewSet)
router.register("questions", QuestionViewSet)
