# Arxitektura

Modulli monolit: har bir soha alohida Django app, umumiy baza va bitta deploy. Pul amallari bir nechta modulga tegadi, shuning uchun ular bitta tranzaksiyada bajariladi.

```mermaid
flowchart LR
  group([Xonanda guruhi]) <--> tg[Telegram]
  user([Foydalanuvchi]) --> tg
  user -->|brauzer| web
  tg -->|Web App| web[Caddy + React]
  tg <-->|long polling| bot[bot: aiogram]
  web -->|/api/v1| api[api: Django + DRF]
  api --> services[Servis qatlami]
  bot --> services
  services --> db[(PostgreSQL)]
  api -.-> redis[(Redis)]
  redis --> worker[worker: Celery]
  beat[beat] --> redis
  worker -->|hisobot, bildirishnoma| tg
```

| Modul | Mas'uliyati |
|---|---|
| `groups` | Telegram guruhlar, adminlar, xabarni o'qish (`parser.py`) va qayta ishlash (`processing.py`) |
| `books` | Formula (`calc.py`), to'ylar, xarajatlar, balanslar, pul qabul qilish, kunni yakunlash (`services.py`) |
| `reports` | Davr hisobotlari, Telegram matni, PDF, Excel, yuborish navbati |
| `accounts`, `artists`, `producers` | Odamlar, rollar, foizlar |
| `finance` | Admin haqi foizi, yangi kun soati, dashboard |
| `notifications`, `audit`, `bot` | Bildirishnomalar, audit jurnali, bot |
| `services`, `expenses`, `settlements`, `transactions` | Birinchi versiya arxivi: faqat jadvallar. `transactions/idempotency.py` hozir ham ishlatiladi |

Qatlamlar: `views.py` va `bot/handlers` faqat kiruvchi ma'lumotni qabul qiladi; barcha qoidalar `services.py` da; kim nimani ko'rishini `common/scope.py` belgilaydi.

## Guruhdagi xabar yo'li

1. Xabar o'qiladi. Hisob-kitob bo'lmasa, bot jim turadi.
2. Guruh `chat_id` bo'yicha xonanda topiladi, yozgan odam shu xonandaning admini yoki superadmin ekani tekshiriladi.
3. Hamma summa aniq bo'lsa, hisob formula bilan tekshiriladi va saqlanadi. To'g'ri summa saqlanadi, admin yozgan xato summa emas.
4. Bitta savol qolsa (noma'lum xarajat, faqat kirim yozilgan, aynan shunday hisob bugun bor), tasdiqlash tugmasi chiqadi. Tushunarsiz bo'lsa, bot qanday yozishni so'raydi.
5. "Saqlandi" javobi faqat tranzaksiya yakunlangandan keyin yuboriladi. Xatoda "saqlanmadi" va "Qayta saqlash" tugmasi chiqadi.

Xabar `(chat_id, message_id)` bo'yicha yagona, shuning uchun bot qayta ishga tushsa ham ikki marta hisoblanmaydi. Xabar tahrirlansa, eski yozuv bekor qilinib, yangisi kiritiladi, ikkalasi tarixda qoladi. Xabarni o'chirish haqida Telegram botga xabar bermaydi: saqlangan to'yni platformada bekor qilish kerak.

## Biznes qoidalar

- Foizlar har bir to'yga nusxalanadi. Kelishuv o'zgarsa, eski to'ylar o'zgarmaydi.
- So'm butun songacha yaxlitlanadi, dollar sentgacha. Yaxlitlash qoldig'i yo'qolmaydi: ulushlar yig'indisi har doim jami pulga teng.
- Noma'lum to'y xarajati (masalan, ovqat) tasdiqlansa, 10% dan oldin ayriladi. Klip, studiya kabi qo'shimcha xarajatlar 10% ga ta'sir qilmaydi.
- Admin topshirishi kerak bo'lgan pul = sof summa. Admin haqi alohida balansda turadi va superadmin uni alohida beradi.
- Pul qabul qilingan kundagi to'yni tuzatish uchun avval qabul qilish yozuvi bekor qilinadi.
- Balansdan ko'p pul faqat alohida tasdiq bilan, qarz sifatida beriladi.
- Kun yakunlanishi uchun hamma pul qabul qilingan bo'lishi kerak. Yakunlangan kunga hech narsa yozilmaydi. Uni faqat superadmin sabab yozib ochadi, qayta yakunlansa hisobotning yangi versiyasi chiqadi.
- Tungi soat 5 gacha (sozlanadi) yozilgan hisob oldingi kunga kiradi. Xabarning birinchi qatorida sana yozish ham mumkin.
- Produser balansi nol bo'lmaguncha xonandaning produserini almashtirib bo'lmaydi.

## Pul aniqligi

- Pul `Decimal`, API da satr. Float ishlatilmaydi.
- `books_entry` faqat qo'shiladigan jurnal: balans shu qatorlar yig'indisi. UPDATE va DELETE ni bazadagi trigger rad etadi. Kun o'zgarganda faqat farq yoziladi, shuning uchun bir pul ikki marta taqsimlanmaydi.
- Har bir amal avval kun qatorini, keyin balansni qulflaydi.
- Pul so'rovlari `Idempotency-Key` bilan yuboriladi, takror bosish ikkinchi amal yaratmaydi.
- Har kuni `books.tasks.verify_ledger` balanslarni jurnal bilan solishtiradi.
- Yozuvlar o'chirilmaydi, sabab bilan bekor qilinadi. Kim, qachon va eski qiymat audit jurnalida.

## Xavfsizlik

- Telegram `initData` imzosi va muddati backendda tekshiriladi. Brauzerdan faqat superadmin parol va ikki bosqichli kod bilan kiradi.
- Har bir o'qish foydalanuvchi ko'ra oladigan xonandalardan boshlanadi, begona yozuv 404 qaytaradi.
- Hisobot yuborishda manzil har safar xonandaning o'z guruhidan olinadi.
- Sirlar faqat `.env` da. Bot tokeni loglarga yozilmaydi.
