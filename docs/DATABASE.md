# Ma'lumotlar bazasi

```mermaid
erDiagram
  ARTIST ||--o| TELEGRAM_GROUP : guruhi
  ARTIST ||--o{ ARTIST_ADMIN : adminlari
  USER ||--o{ ARTIST_ADMIN : biriktirilgan
  PRODUCER ||--o{ ARTIST : produseri
  TELEGRAM_GROUP ||--o{ GROUP_MESSAGE : xabarlar
  GROUP_MESSAGE ||--o{ ORDER : yaratdi
  DAY ||--o{ ORDER : kuni
  ARTIST ||--o{ ORDER : toylar
  ORDER ||--|{ ORDER_LINE : summalar
  ARTIST ||--o{ COST : xarajatlar
  ARTIST ||--o{ ACCOUNT : balanslar
  ACCOUNT ||--o{ ENTRY : jurnal
  ACCOUNT ||--o{ WITHDRAWAL : pul_olish
  ARTIST ||--o{ CASH_RECEIPT : pul_qabul
  DAY ||--o{ DAY_REPORT : yakuniy_hisobot
  DAY ||--o{ REPORT_DELIVERY : yuborish
```

| Jadval | Mazmuni |
|---|---|
| `groups_telegramgroup` | `chat_id` yagona; bitta guruh bitta xonandaga |
| `groups_artistadmin` | Admin va xonanda bog'lanishi |
| `groups_groupmessage` | Guruhdagi hisob-kitob matni, holati, javobi. `(chat_id, message_id)` yagona |
| `books_day` | Ish kuni: ochiq yoki yakunlangan, hisobot versiyasi |
| `books_order`, `books_orderline` | To'y, uning foizlari va summalari (kirim, muzikantlar, mashina, boshqa) |
| `books_cost` | Qo'shimcha xarajatlar |
| `books_account` | Balans: xonanda, tomon (xonanda, produser, admin haqi) va valyuta bo'yicha yagona |
| `books_entry` | Balans harakatlari jurnali, faqat qo'shiladi |
| `books_withdrawal` | Olingan pullar, qarz belgisi bilan |
| `books_cashreceipt` | Sanab olingan pul: kutilgan, haqiqiy, farq |
| `books_dayreport` | Yakuniy hisobot nusxasi, versiyalari bilan, faqat qo'shiladi |
| `books_reportdelivery` | Telegramga yuborish navbati, urinishlar va xatolar |

## Bazadagi cheklovlar

- Summalar musbat, foizlar 0-100, `farq = haqiqiy - kutilgan`.
- `books_entry` va `books_dayreport` da UPDATE/DELETE trigger bilan taqiqlangan (`books/0003`).
- Tashqi kalitlar `PROTECT`: moliyaviy yozuvi bor xonanda yoki kun o'chmaydi.

## Migratsiyalar

Yangi: `groups/0001`, `books/0001-0003`, `accounts/0002` (Admin roli), `finance/0002` (yangi kun soati), `notifications/0002` (yangi xabar turlari). Hammasi faqat qo'shadi. Birinchi versiya jadvallari (`services_*`, `expenses_*`, `settlements_*`, `transactions_*`) va ulardagi ma'lumotlar arxiv sifatida qoladi.
