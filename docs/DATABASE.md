# Ma'lumotlar bazasi

Barcha summalar `numeric`, foizlar `numeric(5,2)`. Quyida asosiy ustunlar; to'liq ta'rif har bir appning `models.py` faylida.

```mermaid
erDiagram
  USER ||--o| ARTIST : "profil"
  USER ||--o| PRODUCER : "profil"
  USER ||--o{ AUTH_SESSION : ""
  USER ||--o{ INVITE : ""
  USER ||--o{ NOTIFICATION : "oladi"
  USER |o--o{ AUDIT_LOG : "bajaradi"
  PRODUCER |o--o{ ARTIST : "boshqaradi"
  ARTIST ||--o{ SERVICE : ""
  PRODUCER |o--o{ SERVICE : ""
  SERVICE ||--o{ SERVICE_ATTACHMENT : ""
  SERVICE ||--o{ EXPENSE : ""
  SERVICE ||--o{ SETTLEMENT : "faoli bittadan ko'p emas"
  SERVICE ||--o{ PAYABLE : "har tomonga bitta"
  SERVICE ||--o{ TRANSACTION : ""
  SETTLEMENT ||--o{ ADJUSTMENT : ""
  PAYABLE ||--o{ PAYMENT : ""
  PAYMENT |o--o{ TRANSACTION : ""
  EXPENSE |o--o{ TRANSACTION : ""
  SETTLEMENT |o--o{ TRANSACTION : ""
  TRANSACTION |o--o| TRANSACTION : "storno"

  USER {
    bigint telegram_id UK
    string full_name
    string role "ADMIN, PRODUCER, ARTIST"
    bool is_owner
    bool totp_enabled
  }
  ARTIST {
    bigint producer_id FK
    numeric default_artist_percentage
    numeric default_producer_percentage
  }
  PRODUCER {
    numeric default_percentage
  }
  SERVICE {
    string title
    string service_type
    date event_date
    numeric agreed_amount
    numeric admin_percentage
    numeric artist_percentage
    numeric producer_percentage
    string status "7 holat"
  }
  EXPENSE {
    string category
    numeric amount
    date spent_on
    file receipt
    string status "PENDING, APPROVED, REJECTED, VOIDED"
  }
  SETTLEMENT {
    numeric gross_income
    numeric approved_expenses
    numeric net_profit
    numeric admin_commission
    numeric artist_share
    numeric producer_share
    json snapshot
    string status "PENDING, APPROVED, DISCARDED, REVERSED"
  }
  ADJUSTMENT {
    string from_party
    string to_party
    numeric amount
    string reason
  }
  TRANSACTION {
    string type "7 tur"
    numeric amount
    numeric cash_delta
    date occurred_on
    bigint reverses_id FK
  }
  PAYABLE {
    string party
    numeric amount
    numeric paid_amount
    string status
  }
  PAYMENT {
    numeric amount
    string method
    string status "PENDING, PAID, FAILED, CANCELLED"
    date paid_on
  }
  AUDIT_LOG {
    string action
    string object_type
    bigint object_id
    json old_values
    json new_values
    inet ip
  }
  NOTIFICATION {
    string kind
    string text
    string delivery
  }
```

Bog'lanmagan yordamchi jadvallar: `FinanceConfig` (bitta qator, standart komissiya) va `IdempotencyRecord` (foydalanuvchi va kalit bo'yicha saqlangan javob).

## Bazaning o'zi kafolatlaydigan qoidalar

| Qoida | Qanday |
|---|---|
| Ulushlar yig'indisi 100% | `CHECK` xizmat va san'atkor jadvallarida |
| Sof foyda = tushum - xarajat | `CHECK` |
| Komissiya + ulushlar = sof foyda | `CHECK` |
| Bir xizmatda bitta faol hisob-kitob | Shartli `UNIQUE` |
| Bir yozuv faqat bir marta storno qilinadi | `reverses` ustunida `UNIQUE` |
| Ledger, audit va tuzatishlar o'zgarmaydi | `UPDATE` va `DELETE` ni rad etadigan trigger |
| Tasdiqlangan hisob-kitob faqat stornoga o'tadi | Trigger |

## Ledger belgilari

`amount` o'z turi yo'nalishida yoziladi, storno esa manfiy bo'ladi. `cash_delta` kassadagi pul o'zgarishini bildiradi.

| Tur | `cash_delta` |
|---|---|
| `INCOME` | + |
| `EXPENSE`, `ARTIST_PAYOUT`, `PRODUCER_PAYOUT`, `REFUND` | - |
| `ADMIN_COMMISSION`, `ADJUSTMENT` | 0, bu tushgan pulni bo'lish xolos |
