from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.routers import SimpleRouter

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
    list=extend_schema(
        parameters=[OpenApiParameter("topic", int, description="Only this topic's questions.")]
    )
)
class QuestionViewSet(OwnedViewSet):
    queryset = Question.objects.all()
    serializer_class = QuestionSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        topic = self.request.query_params.get("topic", "") if self.request else ""
        if self.action == "list" and topic.isdecimal():
            queryset = queryset.filter(topic_id=topic)
        return queryset


router = SimpleRouter()
router.register("topics", TopicViewSet)
router.register("questions", QuestionViewSet)
