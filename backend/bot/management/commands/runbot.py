import asyncio

from django.core.management.base import BaseCommand

from bot.app import run


class Command(BaseCommand):
    help = "Run the Telegram bot with long polling."

    def handle(self, *args, **options):
        asyncio.run(run())
