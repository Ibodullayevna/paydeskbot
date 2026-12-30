"""Account lookup. It runs again for every update, so a revoked role or access takes effect at once."""

from accounts.models import User

NOT_REGISTERED = "Siz ro'yxatdan o'tmagansiz. Superadmindan taklif havolasini so'rang."


def load_user(telegram_id: int | None) -> User | None:
    user = User.objects.filter(telegram_id=telegram_id, is_active=True).first() if telegram_id else None
    if user and user.bot_blocked:  # Writing to the bot proves that it is no longer blocked.
        User.objects.filter(pk=user.pk).update(bot_blocked=False)
        user.bot_blocked = False
    return user
