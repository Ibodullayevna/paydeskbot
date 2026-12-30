from datetime import timedelta

from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.views import validated
from books.days import today
from books.models import DayStatus, Party
from books.services import cash_due
from common.api import IsAdmin, PercentInput, actor_from
from common.scope import artists_for
from groups.models import UNRESOLVED, GroupMessage
from reports.services import ReportFilter, ReportService, build_rows, count_orders, total, visible_figures

from .models import FinanceConfig
from .services import FinanceConfigService


class DashboardView(APIView):
    """Everything on the first page, for the artists the person may see."""

    def get(self, request):
        day = today()
        artists = list(artists_for(request.user).filter(user__is_active=True))
        ids = [artist.pk for artist in artists]
        periods = {
            "today": (day, day),
            "week": (day - timedelta(days=day.weekday()), day),
            "month": (day.replace(day=1), day),
        }
        data = {
            "date": day,
            "artists": len(artists),
            "producers": len({a.producer_id for a in artists} - {None}),
        }
        for name, (start, end) in periods.items():
            rows = build_rows(ids, start, end)
            data[name] = {
                "orders": count_orders(ids, start, end),
                "totals": visible_figures(request.user, total(list(rows.values()))),
            }
        due = cash_due(artist_id__in=ids, day__status=DayStatus.OPEN)
        outstanding: dict[str, dict] = {}
        for (due_day, _, currency), amount in due.items():
            entry = outstanding.setdefault(currency, {"amount": 0, "days": set()})
            entry["amount"] += amount
            entry["days"].add(due_day)
        data["outstanding"] = {
            currency: {"amount": entry["amount"], "days": sorted(entry["days"])}
            for currency, entry in outstanding.items()
        }
        if not request.user.is_manager:
            balances: dict[str, dict[str, object]] = {}
            for artist in artists_for(request.user).prefetch_related("accounts"):
                for account in artist.accounts.all():
                    row = balances.setdefault(account.currency, dict.fromkeys(Party.values, 0))
                    row[account.party] += account.balance
            data["balances"] = balances
        if request.user.is_admin or request.user.is_manager:
            data["unresolved"] = GroupMessage.objects.filter(artist_id__in=ids, status__in=UNRESOLVED).count()
        data["series"] = ReportService.series(ids, ReportFilter(day - timedelta(days=13), day, "day"))
        return Response(data)


class FinanceConfigSerializer(serializers.Serializer):
    admin_percentage = PercentInput()
    day_start_hour = serializers.IntegerField(min_value=0, max_value=12)


class FinanceConfigView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(FinanceConfigSerializer(FinanceConfig.current()).data)

    def patch(self, request):
        changes = validated(FinanceConfigSerializer, request, partial=True)
        return Response(
            FinanceConfigSerializer(FinanceConfigService.update(actor_from(request), **changes)).data
        )
