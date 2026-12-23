# Arxitektura

Modulli monolit: har bir soha alohida Django app, umumiy baza va bitta deploy. Moliyaviy amal bir nechta modulga tegadi (xizmat, ledger, ulush, audit), shuning uchun ular bitta tranzaksiyada bajarilishi kerak. Alohida servislarga bo'lish bu kafolatni qiyinlashtirardi.

```mermaid
flowchart LR
  user([Foydalanuvchi]) --> tg[Telegram]
  tg -->|Web App| web[Caddy + React]
  tg <-->|long polling| bot[bot: aiogram]
  web -->|/api/v1| api[api: Django + DRF]
  api --> services[Servis qatlami]
  bot --> services
  services --> db[(PostgreSQL)]
  api -.->|throttle, navbat| redis[(Redis)]
  redis --> worker[worker: Celery]
  beat[beat] --> redis
  worker --> db
  worker -->|bildirishnoma, hisobot| tg
  backup[backup] -->|kunlik nusxa| disk[(backups/)]
  db --> backup
```

## Qatlamlar

| Qatlam | Vazifasi |
|---|---|
| `views.py`, `bot/handlers` | Kiruvchi ma'lumotni tekshirish, javob berish. Biznes qoida yo'q |
| `services.py` | Barcha o'zgarishlar: huquq, holat, hisob, ledger, audit, bildirishnoma |
| `common/scope.py` | Kim nimani ko'rishi. Har bir moliyaviy o'qish shu yerdagi queryset'dan boshlanadi |
| `models.py` | Jadvallar va bazadagi cheklovlar |

Bot va Web App bir xil servislarni chaqiradi, shuning uchun qoidalar ikkalasida bir xil.

| Modul | Mas'uliyati |
|---|---|
| `accounts` | Foydalanuvchi, sessiya, taklif havolasi, ikki bosqichli tasdiqlash |
| `artists`, `producers` | Profillar va standart ulushlar |
| `services` | Xizmatlar, holatlar, hujjatlar |
| `expenses` | Xarajatlar va ularni tasdiqlash |
| `settlements` | Formula, hisob-kitob, tuzatish, storno |
| `transactions` | Ledger, qarzdorlik, to'lovlar, idempotentlik |
| `finance` | Komissiya sozlamasi, dashboard ko'rsatkichlari |
| `reports` | Hisobotlar, PDF va Excel |
| `notifications`, `audit`, `bot` | Bildirishnomalar, audit jurnali, Telegram bot |

## Xizmat holatlari

```mermaid
stateDiagram-v2
  [*] --> DRAFT
  [*] --> CONFIRMED
  DRAFT --> CONFIRMED
  CONFIRMED --> IN_PROGRESS
  CONFIRMED --> COMPLETED
  IN_PROGRESS --> COMPLETED
  COMPLETED --> SETTLEMENT_PENDING: hisoblash
  SETTLEMENT_PENDING --> COMPLETED: qaytarish
  SETTLEMENT_PENDING --> SETTLED: tasdiqlash
  SETTLED --> COMPLETED: storno
  DRAFT --> CANCELLED
  CONFIRMED --> CANCELLED
  IN_PROGRESS --> CANCELLED
  COMPLETED --> CANCELLED
```

## Topshiriqda aniq aytilmagan joylarda qabul qilingan qoidalar

- Summalar butun so'mgacha yaxlitlanadi (0,5 yuqoriga). Yaxlitlash qoldig'i produserga o'tadi, shuning uchun qismlar yig'indisi sof foydaga aniq teng.
- Xizmatda produser bo'lmasa, taqsimlanadigan pulning 100% i san'atkorniki.
- Komissiya foizi va standart ulushlar xizmat yaratilganda unga ko'chiriladi. Keyingi o'zgarish faqat yangi xizmatlarga ta'sir qiladi.
- Sof foyda nol yoki manfiy bo'lsa, komissiya ham, ulush ham hisoblanmaydi.
- Mijoz to'liq to'lamagan bo'lsa, hisob-kitob uchun administrator alohida rozilik beradi. Hisob haqiqatda tushgan puldan qilinadi.
- Tasdiq kutayotgan xarajat bo'lsa, hisob-kitob qilinmaydi.
- Qoralama xizmatni faqat administrator ko'radi. San'atkor va produserga xabar xizmat tasdiqlanganda boradi.
- San'atkor va produser faqat o'z ulushini ko'radi, komissiya va boshqa tomon ulushi API javobida ham yo'q.
- Stornodan keyin avval to'langan pul yo'qolmaydi: keyingi hisob-kitobdagi ulushdan hisoblanadi. Ortiqcha to'langan bo'lsa, alohida ko'rsatiladi.
- Boshqa administratorlarni faqat tizim egasi qo'shadi va o'zgartiradi.

## Pul yaxlitligi

- Barcha summalar `Decimal` va bazada `numeric`. API ularni matn ko'rinishida yuboradi, `float` hech qayerda ishlatilmaydi.
- Ledger faqat qo'shiladi. Xato yozuv o'chirilmaydi, teskari yozuv bilan qoplanadi.
- Har bir moliyaviy amal avval xizmat qatorini qulflaydi, shuning uchun parallel so'rovlar navbat bilan bajariladi.
- `Idempotency-Key` bir xil so'rov ikki marta kelganda pulni ikki marta yozmaydi.
- Har kuni ledger va qarzdorlik jadvali solishtiriladi, farq topilsa logga xato yoziladi.

## Xavfsizlik

- Telegram `initData` imzosi va muddati backendda tekshiriladi. Sessiya tokeni bazada faqat hash ko'rinishida saqlanadi.
- Yangi odam tizimga faqat administrator yaratgan bir martalik havola orqali ulanadi.
- Administrator uchun TOTP (Google Authenticator) bor. Brauzerdan parol bilan kirish faqat TOTP yoqilganda ishlaydi. Web App'ga kirishda ham kod so'raladi; bot ichidagi amallarda so'ralmaydi.
- Fayllar ochiq havolada turmaydi: turi va hajmi tekshiriladi, qisqa muddatli imzolangan havola orqali ochiladi.
- Kirish urinishlari va eksport soni cheklangan. Maxfiy qiymatlar faqat `.env` da, bot tokeni logga tushmaydi.
- Audit jurnali va tasdiqlangan hisob-kitoblarni PostgreSQL triggerlari himoya qiladi.

## Kuzatuv

`/healthz` jarayon ishlayotganini, `/readyz` baza va Redis bilan aloqani bildiradi. Loglar production'da JSON formatida.
