from django.core.cache import cache
from rest_framework import mixins, serializers
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from accounts.views import validated
from artists.models import Artist
from common.api import IsAdmin, actor_from
from common.scope import artists_for

from . import processing
from .models import UNRESOLVED, GroupMessage, MessageStatus, TelegramGroup
from .services import GroupService

BOT_STATE = "bot:reads_all_group_messages"


class GroupSerializer(serializers.ModelSerializer):
    artist_name = serializers.CharField(source="artist.user.full_name", default=None)

    class Meta:
        model = TelegramGroup
        fields = ["id", "title", "chat_id", "artist", "artist_name", "is_member", "is_admin", "created_at"]


class GroupLinkInput(serializers.Serializer):
    artist = serializers.PrimaryKeyRelatedField(queryset=Artist.objects.all(), allow_null=True)


class GroupViewSet(GenericViewSet):
    permission_classes = [IsAdmin]
    queryset = TelegramGroup.objects.select_related("artist__user")

    def list(self, request):
        groups = GroupSerializer(self.get_queryset(), many=True).data
        # None until the bot has started once with the current database.
        return Response({"groups": groups, "bot_reads_all": cache.get(BOT_STATE)})

    def partial_update(self, request, pk: int):
        group = GroupService.link(actor_from(request), pk, validated(GroupLinkInput, request)["artist"])
        return Response(GroupSerializer(group).data)


class MessageSerializer(serializers.ModelSerializer):
    artist_name = serializers.CharField(source="artist.user.full_name", default=None)
    sender_name = serializers.CharField(source="sender.full_name", default=None)
    group_title = serializers.CharField(source="group.title")

    class Meta:
        model = GroupMessage
        fields = [
            "id",
            "day",
            "sent_at",
            "artist",
            "artist_name",
            "sender_name",
            "group_title",
            "text",
            "status",
            "problem",
            "has_error",
        ]


class IsAdminOrManager(BasePermission):
    def has_permission(self, request, view) -> bool:
        return request.user.is_authenticated and (request.user.is_admin or request.user.is_manager)


class MessageFilter(serializers.Serializer):
    artist = serializers.IntegerField(required=False)
    day = serializers.DateField(required=False)
    status = serializers.ChoiceField(
        choices=[*MessageStatus.choices, ("OPEN", "Hal qilinmagan")], required=False
    )


class MessageViewSet(mixins.ListModelMixin, GenericViewSet):
    permission_classes = [IsAdminOrManager]
    serializer_class = MessageSerializer

    def get_queryset(self):
        serializer = MessageFilter(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        filters = dict(serializer.validated_data)
        if filters.get("status") == "OPEN":
            filters.pop("status")
            filters["status__in"] = UNRESOLVED
        return GroupMessage.objects.filter(
            artist__in=artists_for(self.request.user), **filters
        ).select_related("artist__user", "sender", "group")


class MessageActionView(APIView):
    permission_classes = [IsAdminOrManager]

    def post(self, request, pk: int, step: str):
        operation = processing.confirm if step == "confirm" else processing.dismiss
        reply = operation(pk, actor_from(request))
        processing.mark_replied(pk)
        message = GroupMessage.objects.select_related("artist__user", "sender", "group").get(pk=pk)
        return Response({"reply": reply.text, "message": MessageSerializer(message).data})
