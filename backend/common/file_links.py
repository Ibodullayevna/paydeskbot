"""Short-lived signed links for private files.

Telegram's in-app browser cannot save a file fetched with an Authorization header, so the app asks for a
link first. Access is checked twice: when the link is made and again when it is opened.
"""

from django.conf import settings
from django.core import signing
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from services.models import ServiceAttachment

from .errors import NotFoundError
from .files import private_file_response
from .scope import expenses_for, services_for

SALT = "paydeskbot.file"


def find_file(user: User, kind: str, pk: int):
    if kind == "receipt":
        return get_object_or_404(expenses_for(user), pk=pk).receipt
    return get_object_or_404(ServiceAttachment.objects.filter(service__in=services_for(user)), pk=pk).file


class FileLinkInput(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["receipt", "attachment"])
    id = serializers.IntegerField(min_value=1)


class FileLinkView(APIView):
    def post(self, request):
        serializer = FileLinkInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind, pk = serializer.validated_data["kind"], serializer.validated_data["id"]
        if not find_file(request.user, kind, pk):
            raise NotFoundError("Fayl topilmadi.")
        token = signing.dumps([request.user.pk, kind, pk], salt=SALT)
        return Response({"path": reverse("file-open", args=[token])})


class FileOpenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token: str):
        try:
            user_id, kind, pk = signing.loads(token, salt=SALT, max_age=settings.EXPORT_LINK_SECONDS)
        except signing.BadSignature as exc:
            raise NotFoundError("Havola eskirgan.") from exc
        user = get_object_or_404(User, pk=user_id, is_active=True)
        return private_file_response(find_file(user, kind, pk))
