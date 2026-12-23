# Foydalanish oqimi

## Asosiy jarayon

```mermaid
flowchart TD
  a[Administrator xizmat yaratadi] --> b[San'atkor va produserga xabar boradi]
  b --> c[Tushum qayd etiladi]
  b --> d[Produser yoki administrator xarajat kiritadi]
  d --> e{Administrator qarori}
  e -->|tasdiqlandi| f[Xarajat ledgerga yoziladi]
  e -->|rad etildi| g[Kirituvchiga sabab yuboriladi]
  c --> h[Xizmat yakunlanadi]
  f --> h
  h --> i[Tizim sof foyda, komissiya va ulushlarni hisoblaydi]
  i --> j{Administrator tekshiradi}
  j -->|qaytarish| h
  j -->|tasdiqlash| k[Hisob muhrlanadi, ulushlar qarzdorlikka yoziladi]
  k --> l[To'liq yoki qisman to'lovlar]
  k -->|xato topilsa| m[Tuzatish yoki storno]
  m --> h
```

## Tizimga qo'shilish

1. Administrator Web App'da san'atkor yoki produser kartasini yaratadi va taklif havolasini oladi.
2. Odam havolani ochib botda Start bosadi, Telegram akkaunti profilga ulanadi. Havola bir marta ishlaydi.
3. Bot rolga mos menyuni ko'rsatadi, Web App parolsiz ochiladi. Taklifsiz odam hech narsani ko'rmaydi.

## Sahifalar

| Sahifa | Administrator | Produser | San'atkor |
|---|---|---|---|
| Asosiy | Butun tizim ko'rsatkichlari | O'z xizmatlari va ulushi | O'z daromadi va balansi |
| Xizmatlar | Yaratish va boshqarish | O'z xizmatlari, xarajat kiritish | O'z xizmatlari |
| Xarajatlar | Kiritish, tasdiqlash, rad etish | O'zi kiritganlari va xizmatlariniki | Ko'rish |
| To'lovlar | Hamma ulushlar, to'lov qilish | "Ulushim" | "Balansim" |
| San'atkorlar | Bor | O'ziga biriktirilganlar | Yo'q |
| Produserlar | Bor | Yo'q | Yo'q |
| Tranzaksiyalar | Butun ledger | O'ziga tegishli | O'ziga tegishli |
| Hisobotlar | Butun tizim, PDF va Excel | O'ziniki, ruxsat bo'lsa eksport | O'ziniki, ruxsat bo'lsa eksport |
| Bildirishnomalar, Profil | Bor | Bor | Bor |
| Sozlamalar | Komissiya, foydalanuvchilar, audit | Yo'q | Yo'q |

## Bot menyulari

| Rol | Tugmalar |
|---|---|
| Administrator | Dashboard, San'atkorlar, Produserlar, Yangi xizmat, Daromad kiritish, Xarajatlar, To'lovlar, Hisobotlar, Sozlamalar |
| Produser | Mening san'atkorlarim, Xizmatlar, Xarajat kiritish, Daromadlar, Mening ulushim, To'lovlar |
| San'atkor | Mening xizmatlarim, Daromadlarim, Xarajatlar, Mening balansim, To'lovlarim, Hisobotlar |

"Yangi xizmat" va "Sozlamalar" Web App'ni ochadi. Tushum, xarajat va xarajat tasdig'i botning o'zida bajariladi.

## Wireframe

Telefonda pastda beshta tugma bor, qolgan sahifalar "Yana" ichida. Kompyuterda shu menyu chap tomonda to'liq turadi.

```
 ASOSIY (administrator)        XIZMAT                         BALANSIM (san'atkor)
+--------------------------+  +--------------------------+  +--------------------------+
| PayDesk              (o) |  | To'y: Sardor             |  | Olishim kerak            |
| Umumiy holat  [+ Xizmat] |  | [Hisob-kitob qilingan]   |  | 2 320 000 UZS            |
| +----------------------+ |  | +----------------------+ |  | Jami 4 320 000           |
| | Sof foyda            | |  | | Haqiqiy tushum   10M | |  | To'langan 2 000 000      |
| | Tushum | Xarajat     | |  | | Xarajatlar       -2M | |  +--------------------------+
| | Komissiya            | |  | | Sof foyda         8M | |  | Ulushlar                 |
| +----------------------+ |  | | Komissiya 10%   800k | |  | To'y    [Qisman to'langan]|
| [Bugun]      [Bu oy]     |  | | San'atkor / produser | |  | Birrov        [To'langan]|
| [San'atkor]  [Produser]  |  | +----------------------+ |  +--------------------------+
| Kutayotgan ishlar      > |  | Ulushlar to'lovi       > |  | To'lovlar tarixi         |
| Oylik grafik             |  | Xarajatlar             > |  |                          |
| So'nggi xizmatlar      > |  | Mijoz to'lovi, hujjatlar |  |                          |
+--------------------------+  +--------------------------+  +--------------------------+
| Asosiy Xizmat Xaraj To'lov Yana |                         | Asosiy Xizmat Balans Hisob Yana |
+--------------------------+                                +--------------------------+
```
