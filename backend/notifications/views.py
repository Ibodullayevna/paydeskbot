from django.utils import timezone
from rest_framework import serializers
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "kind", "text", "service", "created_at", "read_at"]


class NotificationListView(ListAPIView):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)


class UnreadView(APIView):
    def get(self, request):
        return Response({"unread": Notification.objects.filter(recipient=request.user, read_at=None).count()})

    def post(self, request):
        """Mark everything as read."""
        Notification.objects.filter(recipient=request.user, read_at=None).update(read_at=timezone.now())
        return Response({"unread": 0})
