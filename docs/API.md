# API

Asos: `/api/v1/`. Kirish: `Authorization: Bearer <token>`. Pul satr ko'rinishida (`"3700000.00"`), valyuta `UZS` yoki `USD`. Xato: `{code, message, fields?}`. 🔑 belgili so'rovlarga `Idempotency-Key` sarlavhasi shart.

Ro'yxatlar foydalanuvchi ko'ra oladigan xonandalar bilan cheklangan. "S" faqat superadmin.

| Endpoint | Metod | Kim |
|---|---|---|
| `auth/telegram`, `auth/login`, `auth/logout`, `auth/me`, `auth/password`, `auth/totp/{setup,enable,disable}` | POST, GET | hamma / S |
| `users`, `users/{id}`, `users/{id}/invite` | GET, POST, PATCH | S |
| `artists`, `artists/{id}`, `artists/{id}/photo` | GET; POST, PATCH | hamma; S |
| `artists/{id}/admins`, `artists/{id}/admins/{user}` | POST, DELETE | S |
| `producers`, `producers/{id}` | GET; POST, PATCH | hamma; S |
| `dashboard` | GET | hamma |
| `orders` | GET; POST 🔑 | hamma; S va biriktirilgan admin |
| `orders/{id}`, `orders/{id}/void` | PATCH, POST (`reason` shart) | S |
| `costs`; `costs/{id}`, `costs/{id}/void` | GET; POST 🔑, PATCH, POST | admindan tashqari; S |
| `withdrawals`; `withdrawals/{id}/void` | GET; POST 🔑 (`party`, `allow_debt`) | admindan tashqari; S |
| `corrections` | POST 🔑 | S |
| `ledger` | GET | admindan tashqari |
| `days/{sana}` | GET | hamma |
| `days/{sana}/reports` | GET | admindan tashqari |
| `cash` ("Sanab oldim"), `cash/{id}/void` | POST 🔑, POST | S |
| `days/{sana}/close`, `days/{sana}/reopen` | POST 🔑 | S |
| `deliveries`, `deliveries/{id}/retry` | GET, POST | S |
| `groups`, `groups/{id}` | GET, PATCH (`artist`) | S |
| `messages`, `messages/{id}/confirm`, `messages/{id}/dismiss` | GET, POST | S va admin |
| `reports` | GET (`artist`, `date_from`, `date_to`, `period`) | hamma |
| `reports/export` (`format`: pdf, xlsx) | POST | S yoki ruxsat berilganlar |
| `reports/send` (`artist`, `targets`: GROUP, ARTIST, PRODUCER) | POST 🔑 | S |
| `settings/finance`, `audit` | GET, PATCH; GET | S |
| `notifications`, `notifications/unread` | GET, POST | hamma |

Filtrlar (`orders`, `costs`, `withdrawals`, `ledger`): `artist`, `date_from`, `date_to`, `party`, `category`, `currency`, `page`, `page_size`.

Muhim xato kodlari: `day_closed`, `cash_received`, `cash_outstanding`, `unresolved_messages`, `insufficient_balance`, `amount_changed`, `note_required`.
