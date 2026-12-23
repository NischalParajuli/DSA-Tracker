from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.routers import SimpleRouter

from .filters import STATUSES, filter_questions
from .models import Question, Topic, TopicProgress
from .serializers import QuestionSerializer, TopicProgressSerializer, TopicSerializer


class OwnedViewSet(viewsets.ModelViewSet):
    """CRUD limited to the logged-in user's own records."""

    lookup_value_converter = "int"

    def get_queryset(self):
        queryset = super().get_queryset()
        # The schema generator calls this without a real user.
        if getattr(self, "swagger_fake_view", False):
            return queryset.none()
        return queryset.filter(user=self.request.user)

    @extend_schema(request=None)
    @action(detail=True, methods=["post"])
    def reviewed(self, request, pk=None):
        """Record a revision and schedule the next one."""
        item = self.get_object()
        review(item)
        return Response(self.get_serializer(item).data)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


def review(item):
    if not item.needs_revision:
        raise ValidationError("This is not marked for revision.")
    item.mark_reviewed()


class StaffWrites(IsAuthenticated):
    """Everyone signed in may read; only staff may change topics."""

    def has_permission(self, request, view):
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or request.user.is_staff
        )


@extend_schema(tags=["Topics"])
class TopicViewSet(viewsets.ModelViewSet):
    queryset = Topic.objects.all()
    serializer_class = TopicSerializer
    permission_classes = [StaffWrites]
    lookup_value_converter = "int"

    def my_record(self):
        return TopicProgress.objects.get_or_create(
            user=self.request.user, topic=self.get_object()
        )[0]

    @extend_schema(request=TopicProgressSerializer, responses=TopicProgressSerializer)
    @action(detail=True, methods=["patch"], permission_classes=[IsAuthenticated])
    def progress(self, request, pk=None):
        """Tick or mark a topic for yourself."""
        serializer = TopicProgressSerializer(self.my_record(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(request=None, responses=TopicProgressSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def reviewed(self, request, pk=None):
        """Record your revision of a topic and schedule the next one."""
        record = self.my_record()
        review(record)
        return Response(TopicProgressSerializer(record).data)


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
