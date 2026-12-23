from django.urls import include, path, re_path

from accounts import views as accounts
from artists.views import ProfileViewSet
from audit.views import AuditLogView
from common import health
from common.file_links import FileLinkView, FileOpenView
from expenses.views import ExpenseDecisionView, ExpenseViewSet
from finance.views import DashboardView, FinanceConfigView
from notifications.views import NotificationListView, UnreadView
from producers.views import ProducerViewSet
from reports.views import ReportDownloadView, ReportExportView, ReportView
from services.views import AttachmentView, ServiceViewSet
from settlements.views import SettlementStepView, SettlementView
from transactions.views import PayableViewSet, PaymentActionView, PaymentViewSet, TransactionViewSet

LIST = {"get": "list"}
COLLECTION = {"get": "list", "post": "create"}
ITEM = {"get": "retrieve", "patch": "partial_update"}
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
    path("services", ServiceViewSet.as_view(COLLECTION)),
    path("services/<int:pk>", ServiceViewSet.as_view(ITEM)),
    path("services/<int:pk>/status", ServiceViewSet.as_view({"post": "change_status"})),
    path("services/<int:pk>/income", ServiceViewSet.as_view({"post": "income"})),
    path("services/<int:pk>/refund", ServiceViewSet.as_view({"post": "refund"})),
    path("services/<int:pk>/attachments", AttachmentView.as_view(http_method_names=["post", "options"])),
    path(
        "services/<int:pk>/attachments/<int:attachment_id>",
        AttachmentView.as_view(http_method_names=["get", "delete", "options"]),
    ),
    path("services/<int:pk>/settlement", SettlementView.as_view()),
    path("services/<int:pk>/settlement/<slug:step>", SettlementStepView.as_view()),
    path("expenses", ExpenseViewSet.as_view(COLLECTION)),
    path("expenses/<int:pk>", ExpenseViewSet.as_view(ITEM)),
    path("expenses/<int:pk>/receipt", ExpenseViewSet.as_view({"get": "receipt"})),
    re_path(r"^expenses/(?P<pk>\d+)/(?P<step>approve|reject|void)$", ExpenseDecisionView.as_view()),
    path("transactions", TransactionViewSet.as_view(LIST)),
    path("transactions/<int:pk>/void", TransactionViewSet.as_view({"post": "void"})),
    path("payables", PayableViewSet.as_view(LIST)),
    path("payments", PaymentViewSet.as_view(COLLECTION)),
    re_path(r"^payments/(?P<pk>\d+)/(?P<step>confirm|fail|cancel)$", PaymentActionView.as_view()),
    path("dashboard", DashboardView.as_view()),
    path("reports", ReportView.as_view()),
    path("reports/export", ReportExportView.as_view()),
    path("reports/download/<str:token>", ReportDownloadView.as_view(), name="report-download"),
    path("files/link", FileLinkView.as_view()),
    path("files/<str:token>", FileOpenView.as_view(), name="file-open"),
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
