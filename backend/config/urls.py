from datetime import date

from django.urls import include, path, re_path, register_converter

from accounts import views as accounts
from artists.views import ArtistAdminView, ProfileViewSet
from audit.views import AuditLogView
from books import views as books
from common import health
from finance.views import DashboardView, FinanceConfigView
from groups.views import GroupViewSet, MessageActionView, MessageViewSet
from notifications.views import NotificationListView, UnreadView
from producers.views import ProducerViewSet
from reports.views import DeliveryRetryView, ReportDownloadView, ReportExportView, ReportSendView, ReportView


class DateConverter:
    regex = r"\d{4}-\d{2}-\d{2}"
    to_python = staticmethod(date.fromisoformat)
    to_url = staticmethod(str)


register_converter(DateConverter, "date")

LIST = {"get": "list"}
COLLECTION = {"get": "list", "post": "create"}
ITEM = {"get": "retrieve", "patch": "partial_update"}
VOID = {"post": "void"}
PHOTO = {"get": "photo", "post": "photo"}

api = [
    path("auth/telegram", accounts.TelegramLoginView.as_view()),
    path("auth/login", accounts.PasswordLoginView.as_view()),
    path("auth/logout", accounts.LogoutView.as_view()),
    path("auth/me", accounts.MeView.as_view()),
    path("auth/password", accounts.PasswordView.as_view()),
    re_path(r"^auth/totp/(?P<step>setup|enable|disable)$", accounts.TotpView.as_view()),
    path("users", accounts.UserViewSet.as_view(COLLECTION)),
    path("users/<int:pk>", accounts.UserViewSet.as_view({"patch": "partial_update"})),
    path("users/<int:pk>/invite", accounts.UserViewSet.as_view({"post": "invite"})),
    path("artists", ProfileViewSet.as_view(COLLECTION)),
    path("artists/<int:pk>", ProfileViewSet.as_view(ITEM)),
    path("artists/<int:pk>/photo", ProfileViewSet.as_view(PHOTO)),
    path("producers", ProducerViewSet.as_view(COLLECTION)),
    path("producers/<int:pk>", ProducerViewSet.as_view(ITEM)),
    path("producers/<int:pk>/photo", ProducerViewSet.as_view(PHOTO)),
    path("artists/<int:pk>/admins", ArtistAdminView.as_view(http_method_names=["post", "options"])),
    path(
        "artists/<int:pk>/admins/<int:user_id>",
        ArtistAdminView.as_view(http_method_names=["delete", "options"]),
    ),
    path("orders", books.OrderViewSet.as_view(COLLECTION)),
    path("orders/<int:pk>", books.OrderViewSet.as_view({"patch": "partial_update"})),
    path("orders/<int:pk>/void", books.OrderViewSet.as_view(VOID)),
    path("costs", books.CostViewSet.as_view(COLLECTION)),
    path("costs/<int:pk>", books.CostViewSet.as_view({"patch": "partial_update"})),
    path("costs/<int:pk>/void", books.CostViewSet.as_view(VOID)),
    path("withdrawals", books.WithdrawalViewSet.as_view(COLLECTION)),
    path("withdrawals/<int:pk>/void", books.WithdrawalViewSet.as_view(VOID)),
    path("corrections", books.CorrectionView.as_view()),
    path("ledger", books.EntryViewSet.as_view(LIST)),
    path("cash", books.ReceiveCashView.as_view()),
    path("cash/<int:pk>/void", books.VoidReceiptView.as_view()),
    path("days/<date:day>", books.DayView.as_view()),
    path("days/<date:day>/reports", books.DayReportView.as_view()),
    path("days/<date:day>/close", books.DayActionView.as_view(), {"step": "close"}),
    path("days/<date:day>/reopen", books.DayActionView.as_view(), {"step": "reopen"}),
    path("deliveries", books.DeliveryListView.as_view()),
    path("deliveries/<int:pk>/retry", DeliveryRetryView.as_view()),
    path("groups", GroupViewSet.as_view(LIST)),
    path("groups/<int:pk>", GroupViewSet.as_view({"patch": "partial_update"})),
    path("messages", MessageViewSet.as_view(LIST)),
    path("messages/<int:pk>/confirm", MessageActionView.as_view(), {"step": "confirm"}),
    path("messages/<int:pk>/dismiss", MessageActionView.as_view(), {"step": "dismiss"}),
    path("dashboard", DashboardView.as_view()),
    path("reports", ReportView.as_view()),
    path("reports/export", ReportExportView.as_view()),
    path("reports/send", ReportSendView.as_view()),
    path("reports/download/<str:token>", ReportDownloadView.as_view(), name="report-download"),
    path("notifications", NotificationListView.as_view()),
    path("notifications/unread", UnreadView.as_view()),
    path("settings/finance", FinanceConfigView.as_view()),
    path("audit", AuditLogView.as_view()),
]

urlpatterns = [
    path("healthz", health.live),
    path("readyz", health.ready),
    path("api/v1/", include(api)),
]
