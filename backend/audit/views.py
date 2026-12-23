from rest_framework import serializers
from rest_framework.generics import ListAPIView

from common.api import IsAdmin

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", default=None)

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "user",
            "user_name",
            "source",
            "action",
            "object_type",
            "object_id",
            "object_label",
            "old_values",
            "new_values",
            "ip",
            "created_at",
        ]


class AuditLogView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        params = self.request.query_params
        queryset = AuditLog.objects.select_related("user")
        if params.get("object_type"):
            queryset = queryset.filter(object_type=params["object_type"])
        if params.get("object_id", "").isdigit():
            queryset = queryset.filter(object_id=params["object_id"])
        if params.get("action"):
            queryset = queryset.filter(action__startswith=params["action"])
        return queryset
