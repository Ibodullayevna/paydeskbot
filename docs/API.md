# API

Asosiy manzil: `/api/v1/`. Yo'llar oxirida `/` yo'q. Format JSON, fayl yuklash `multipart/form-data`.

- **Kirish:** `Authorization: Bearer <token>`. Token `auth/telegram` yoki `auth/login` dan olinadi.
- **Pul:** matn ko'rinishida, masalan `"4320000.00"`. Kiruvchi summa butun so'mda.
- **Ro'yxatlar:** `{count, next, previous, results}`, `page` va `page_size` (100 gacha).
- **Xatolar:** `{code, message, fields?}`. `message` foydalanuvchiga ko'rsatishga tayyor.
- **Takroriy so'rov:** `*` bilan belgilangan so'rovlarga `Idempotency-Key` sarlavhasi kerak. Shu kalit qayta kelsa, saqlangan javob qaytadi.
- **Ko'rish doirasi:** "o'ziniki" deganda administrator hammasini, produser va san'atkor faqat o'ziga tegishli yozuvlarni ko'radi. Begona yozuv uchun javob 404.

## Kirish va profil

| Metod | Yo'l | Kim | Vazifasi |
|---|---|---|---|
| POST | `auth/telegram` | hamma | Telegram `initData` bilan kirish, kerak bo'lsa TOTP kodi |
| POST | `auth/login` | administrator | Brauzerdan login, parol va TOTP bilan kirish |
| POST | `auth/logout` | kirgan | Sessiyani yopish |
| GET, PATCH | `auth/me` | kirgan | Profil va bildirishnoma sozlamasi |
| POST | `auth/password` | administrator | Brauzer uchun login va parol |
| POST | `auth/totp/setup`, `enable`, `disable` | administrator | Ikki bosqichli tasdiqlash |

## Odamlar

| Metod | Yo'l | Kim | Vazifasi |
|---|---|---|---|
| GET, POST | `users` | administrator | Foydalanuvchilar; administrator qo'shish faqat egaga |
| PATCH | `users/{id}` | administrator | Ma'lumot, faollik, ruxsatlar |
| POST | `users/{id}/invite` | administrator | Bir martalik taklif havolasi |
| GET | `artists`, `artists/{id}` | o'ziniki | Moliyaviy ko'rsatkichlar bilan |
| POST, PATCH | `artists`, `artists/{id}` | administrator | Yaratish, tahrirlash |
| GET | `producers`, `producers/{id}` | o'ziniki | |
| POST, PATCH | `producers`, `producers/{id}` | administrator | |
| GET, POST | `artists/{id}/photo`, `producers/{id}/photo` | ko'rish o'ziniki, yuklash administrator | Rasm |

## Xizmatlar va hisob-kitob

| Metod | Yo'l | Kim | Vazifasi |
|---|---|---|---|
| GET | `services`, `services/{id}` | o'ziniki | Filtr: `status`, `service_type`, `search`, `artist`, `producer`, `date_from`, `date_to` |
| POST* | `services` | administrator | Yangi xizmat |
| PATCH | `services/{id}` | administrator | Hisob-kitobgacha tahrirlash |
| POST | `services/{id}/status` | administrator | Holatni o'zgartirish |
| POST* | `services/{id}/income` | administrator | Haqiqiy tushum |
| POST* | `services/{id}/refund` | administrator | Mijozga qaytarish |
| POST, DELETE | `services/{id}/attachments[/{id}]` | administrator | Shartnoma, rasm |
| GET | `services/{id}/attachments/{id}` | o'ziniki | Faylni ochish |
| GET | `services/{id}/settlement` | o'ziniki | Joriy hisob va tarix |
| POST* | `services/{id}/settlement/submit` | administrator | Hisoblash; `accept_unpaid` |
| POST* | `services/{id}/settlement/approve` | administrator | Tasdiqlash |
| POST* | `services/{id}/settlement/send-back` | administrator | Tasdiqdan qaytarish |
| POST* | `services/{id}/settlement/reverse` | administrator | Storno, sabab bilan |
| POST* | `services/{id}/settlement/adjust` | administrator | Ulushni tomonlar orasida ko'chirish |

## Xarajat, ledger, to'lov

| Metod | Yo'l | Kim | Vazifasi |
|---|---|---|---|
| GET | `expenses`, `expenses/{id}`, `expenses/{id}/receipt` | o'ziniki | |
| POST* | `expenses` | administrator, produser | Chek bilan yuborish mumkin |
| PATCH | `expenses/{id}` | administrator, produser | Tasdiqlangunga qadar; produser faqat o'zi kiritganini |
| POST | `expenses/{id}/approve`, `reject`, `void` | administrator | Qaror; rad etish va bekor qilishda sabab |
| GET | `transactions` | o'ziniki | Ledger |
| POST | `transactions/{id}/void` | administrator | Tushum yoki qaytarish xatosini teskari yozuv bilan tuzatish |
| GET | `payables` | o'ziniki | Kimga qancha to'lanishi kerak |
| GET | `payments` | o'ziniki | |
| POST* | `payments` | administrator | To'liq yoki qisman to'lov |
| POST | `payments/{id}/confirm`, `fail`, `cancel` | administrator | To'lov holati |

## Hisobot va boshqalar

| Metod | Yo'l | Kim | Vazifasi |
|---|---|---|---|
| GET | `dashboard` | kirgan | Rolga mos ko'rsatkichlar |
| GET | `reports` | kirgan | `date_from`, `date_to`, `period` (`day`, `week`, `month`, `year`) |
| POST | `reports/export` | ruxsati bor | `pdf` yoki `xlsx`; havola yoki botga |
| GET | `reports/download/{token}` | havola egasi | Qisqa muddatli |
| POST | `files/link` | o'ziniki | Faylga qisqa muddatli havola |
| GET | `files/{token}` | havola egasi | |
| GET, POST | `notifications` | o'ziniki | Ro'yxat, o'qilgan deb belgilash |
| GET | `notifications/unread` | o'ziniki | O'qilmaganlar soni |
| GET, PATCH | `settings/finance` | administrator | Standart komissiya |
| GET | `audit` | administrator | Audit jurnali |

Xizmat holati: `/healthz`, `/readyz` (`/api/v1/` siz).
