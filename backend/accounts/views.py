import segno
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from common.api import AuthThrottle, IsAdmin, actor_from

from .models import User
from .serializers import (
    CodeInput,
    MeSerializer,
    MeUpdateInput,
    PasswordInput,
    PasswordLoginInput,
    TelegramLoginInput,
    UserCreateInput,
    UserSerializer,
    UserUpdateInput,
)
from .services import AuthService, InviteService, UserService


def validated(serializer_class, request, **kwargs) -> dict:
    serializer = serializer_class(data=request.data, **kwargs)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


class TelegramLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]
    throttle_scope = "auth"

    def post(self, request):
        data = validated(TelegramLoginInput, request)
        token, user = AuthService.login_telegram(
            data["init_data"], data.get("totp_code"), actor_from(request)
        )
        return Response({"token": token, "user": MeSerializer(user).data})


class PasswordLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]
    throttle_scope = "auth"

    def post(self, request):
        data = validated(PasswordLoginInput, request)
        token, user = AuthService.login_password(**data, actor=actor_from(request))
        return Response({"token": token, "user": MeSerializer(user).data})


class LogoutView(APIView):
    def post(self, request):
        request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    def patch(self, request):
        data = validated(MeUpdateInput, request)
        request.user.telegram_notifications = data["telegram_notifications"]
        request.user.save(update_fields=["telegram_notifications"])
        return Response(MeSerializer(request.user).data)


class PasswordView(APIView):
    permission_classes = [IsAdmin]
    throttle_classes = [AuthThrottle]
    throttle_scope = "auth"

    def post(self, request):
        AuthService.set_password(actor_from(request), **validated(PasswordInput, request))
        return Response(MeSerializer(request.user).data)


class TotpView(APIView):
    permission_classes = [IsAdmin]
    throttle_classes = [AuthThrottle]
    throttle_scope = "auth"

    def post(self, request, step: str):
        actor = actor_from(request)
        if step == "setup":
            uri = AuthService.begin_totp(actor)
            return Response(
                {"qr": segno.make(uri).svg_data_uri(scale=5, border=2), "secret": request.user.totp_secret}
            )
        code = validated(CodeInput, request)["code"]
        (AuthService.enable_totp if step == "enable" else AuthService.disable_totp)(actor, code)
        request.user.refresh_from_db()
        return Response(MeSerializer(request.user).data)


class UserViewSet(mixins.ListModelMixin, GenericViewSet):
    permission_classes = [IsAdmin]
    serializer_class = UserSerializer

    def get_queryset(self):
        queryset = User.objects.prefetch_related("artist_links__artist__user")
        if role := self.request.query_params.get("role"):
            queryset = queryset.filter(role=role)
        if search := self.request.query_params.get("search"):
            queryset = queryset.filter(full_name__icontains=search)
        return queryset

    def create(self, request):
        user = UserService.create(actor_from(request), **validated(UserCreateInput, request))
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        target = get_object_or_404(User, pk=pk)
        user = UserService.update(actor_from(request), target, validated(UserUpdateInput, request))
        return Response(UserSerializer(user).data)

    def invite(self, request, pk=None):
        link, invite = InviteService.create(actor_from(request), get_object_or_404(User, pk=pk))
        return Response({"link": link, "expires_at": invite.expires_at}, status=status.HTTP_201_CREATED)
