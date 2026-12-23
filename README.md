# PayDeskBot

San'atkorlar billingi va moliyaviy boshqaruvi: to'y, birrov, konsert va boshqa xizmatlardan tushgan pul, xarajatlar, komissiya va ulushlar hisobi. Bitta backend va bitta ma'lumotlar bazasi ustida Telegram bot va Telegram Web App ishlaydi.

## Hisob-kitob

```
Sof foyda             = haqiqiy tushum - tasdiqlangan xarajatlar
Komissiya             = sof foyda * komissiya foizi (standart 10%)
Taqsimlanadigan pul   = sof foyda - komissiya
San'atkor / produser  = taqsimlanadigan pul, foizlar bo'yicha (yig'indisi 100%)
```

Misol: 10 000 000 - 2 000 000 = 8 000 000; komissiya 800 000; qolgan 7 200 000 dan san'atkorga 60% = 4 320 000, produserga 40% = 2 880 000 UZS.

Formula bitta joyda yozilgan: `backend/settlements/services.py`, `calculate()`. Frontend faqat natijani ko'rsatadi.

## Hujjatlar

| Hujjat | Mazmuni |
|---|---|
| [Arxitektura](docs/ARCHITECTURE.md) | Komponentlar, qatlamlar, biznes qoidalar, xavfsizlik |
| [Ma'lumotlar bazasi](docs/DATABASE.md) | ERD, cheklovlar, o'zgarmas jadvallar |
| [API](docs/API.md) | Barcha endpointlar va ruxsatlar |
| [Foydalanish oqimi](docs/USER_FLOW.md) | Rollar bo'yicha yo'llar, bot menyulari, wireframe |
| [Ishga tushirish](docs/DEPLOYMENT.md) | Server, bot, zaxira nusxa, yangilash |

## Texnologiyalar

Django 6, Django REST Framework, PostgreSQL 17, Redis 7, Celery, aiogram 3; React, TypeScript, Vite, Tailwind, React Query; Docker Compose, Caddy.

## Lokal ishlab chiqish

PostgreSQL va Redis ishlab turishi kerak. Standart ulanish: `localhost`, baza, foydalanuvchi va parol `paydeskbot`; boshqasi `POSTGRES_*` va `REDIS_URL` orqali beriladi.

```bash
cd backend
uv sync
export DJANGO_DEBUG=1
uv run python manage.py migrate
uv run python manage.py create_owner --telegram-id 123456789 --name "Ism Familiya"
uv run python manage.py runserver

cd ../frontend
npm ci
npm run dev
```

Web App'ga kirish uchun Telegram imzosi kerak, shuning uchun bot tokeni ham kerak bo'ladi: `TELEGRAM_BOT_TOKEN`. Bot va navbat alohida ishga tushadi: `uv run python manage.py runbot`, `uv run celery -A config worker -B`.

## Testlar

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm test && npm run build
```
