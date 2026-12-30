# Hisob-kitob boti (PayDeskBot)

Xonandalarning to'y hisob-kitobi: admin guruhga hisobni yozadi, Telegram bot uni tekshirib platformaga saqlaydi. Balanslar, xarajatlar, pul berish, pulni qabul qilish va hisobotlar web platformada boshqariladi.

| Qayerda | Nima qilinadi |
|---|---|
| Telegram guruh | Admin hisob-kitob yozadi, bot tekshiradi, saqlaydi va javob beradi |
| Telegram shaxsiy chat | Bildirishnomalar va kunlik yakuniy hisobot. Botda hisobot menyusi yo'q |
| Web platforma (Telegram Web App yoki brauzer) | Qolgan hamma narsa |

## Rollar

| Rol | Huquqi |
|---|---|
| Superadmin | Hammasi: xarajat, pul berish, pulni sanab olish, kunni yakunlash, tuzatish |
| Admin | Faqat biriktirilgan xonandalar: hisob yozadi, to'ylar va topshiriladigan pulni ko'radi. Ulush va balanslarni ko'rmaydi |
| Xonanda | Faqat o'z hisobotlari, ulushi, olgan puli va balansi |
| Produser | O'ziga biriktirilgan barcha xonandalar hisobotlari va jamlanma |

## Hisoblash

```
Sof summa        = to'y puli - muzikantlar - mashina - boshqa to'y xarajatlari
Admin haqi       = sof summa * 10%
Qolgan pul       = sof summa - admin haqi - qo'shimcha xarajatlar (klip, studiya, ...)
Xonanda/produser = qolgan pul, foiz bo'yicha (50/50, 60/40, ...)
```

Misol: 5 000 000 - 1 000 000 - 300 000 = 3 700 000; admin haqi 370 000; qolgan 3 330 000 dan 60% = 1 998 000 xonandaga, 1 332 000 produserga.

Formula bitta joyda: `backend/books/calc.py`. So'm va dollar alohida hisoblanadi va hech qachon qo'shilmaydi. Sun'iy intellekt ishlatilmaydi.

Guruhga yozish namunasi (ming, mln, $, kirill yozuvi va bir xabarda bir nechta to'y ham tushuniladi):

```
To'y puli: 5 000 000
Muzikantlar: 1 000 000
Mashina: 300 000
Qoldi: 3 700 000
```

## Ishga tushirish

```bash
cp .env.example .env      # "Majburiy" bo'limini to'ldiring
docker compose up -d --build
docker compose exec api python manage.py create_owner --telegram-id 123456789 --name "Ism Familiya"
```

Bot yaratish, @BotFather sozlamalari va guruhlarni ulash: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## `.env` sozlamalari

| O'zgaruvchi | Nima |
|---|---|
| `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` | Tasodifiy maxfiy qiymatlar |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME` | @BotFather dan |
| `SITE_ADDRESS`, `WEBAPP_URL`, `DJANGO_ALLOWED_HOSTS` | Domen |

`.env` gitga qo'shilmaydi. Qolganlari `.env.example` da izohlangan.

## Hujjatlar

[Arxitektura va qoidalar](docs/ARCHITECTURE.md) · [Ma'lumotlar bazasi](docs/DATABASE.md) · [API](docs/API.md) · [Foydalanish](docs/USER_FLOW.md) · [Ishga tushirish](docs/DEPLOYMENT.md)

## Ishlab chiqish

Django 6, DRF, PostgreSQL 17, Redis 7, Celery, aiogram 3; React, TypeScript, Vite, Tailwind; Docker Compose, Caddy. PostgreSQL va Redis `localhost` da ishlab turishi kerak (baza, foydalanuvchi va parol: `paydeskbot`).

```bash
cd backend && uv sync && export DJANGO_DEBUG=1
uv run python manage.py migrate
uv run python manage.py runserver              # API
uv run python manage.py runbot                 # bot, TELEGRAM_BOT_TOKEN kerak
uv run celery -A config worker -B              # hisobot va bildirishnomalar
cd ../frontend && npm ci && npm run dev        # web
```

## Testlar

Testlar alohida `test_paydeskbot` bazasida ishlaydi, haqiqiy ma'lumotlarga tegmaydi.

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm test && npm run build
```
