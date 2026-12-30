# Foydalanish

## Kundalik ish

1. **Admin** to'ydan keyin xonandaning guruhiga hisobni yozadi. Bot tekshiradi, xatoni ko'rsatadi va saqlaydi. Xabar platformada bir necha soniyada o'zi paydo bo'ladi.
2. Bot savol bersa, admin tugmani bosadi yoki xabarni tahrirlaydi. Hal bo'lmagan xabarlar **Guruhlar > Xabarlar** da turadi.
3. **Superadmin** kun davomida qo'shimcha xarajatlarni (**Xarajatlar**) va berilgan pullarni (**Balanslar > Pul berish**) kiritadi.
4. Admin pulni topshirganda superadmin **Kun yakuni** da "Sanab oldim" ni bosadi. Summa kam yoki ko'p bo'lsa, sababini yozadi: farq alohida saqlanadi, to'y daromadi o'zgarmaydi.
5. Hamma pul qabul qilingach, **Kunni yakunlash va hisobot yuborish** bosiladi:
   - har bir xonandaning hisoboti faqat o'z guruhiga va shaxsiy chatiga;
   - produserga uning har bir xonandasi hisoboti va umumiy hisobot.
6. Yetib bormagan hisobot sababi bilan ko'rinadi, "Qayta yuborish" bilan yuboriladi.

## Xatoni tuzatish

| Holat | Yechim |
|---|---|
| Admin guruhda xato yozdi | Xabarni tahrirlaydi, bot qayta hisoblaydi |
| To'yni butunlay olib tashlash | To'ylar > to'y > Bekor qilish (sabab bilan) |
| Shu to'yga boshqa foiz | To'ylar > to'y > Tuzatish > Xonanda ulushi |
| Pul noto'g'ri qabul qilindi | Kun yakuni > yozuv > Bekor qilish, keyin qayta "Sanab oldim" |
| Kun yakunlanganidan keyin xato topildi | Kunni qayta ochish, tuzatish, qayta yakunlash. Yangi versiya yuboriladi |

## Botning javoblari

| Vaziyat | Javob |
|---|---|
| Hisob to'g'ri | "✅ Hisob-kitob to'g'ri!" va "📥 Hisob-kitob platformaga saqlandi." |
| Hisob xato | "❌ Hisob-kitobda xatolik aniqlandi!", to'g'ri summa va farq |
| Yakuniy summa yozilmagan | "✅ Hisob-kitob tekshirildi." va hisoblangan qoldiq |
| Shubhali | Savol va "Ha, saqlansin" / "Yo'q" tugmalari |
| Tushunarsiz | Nima yetishmayotgani va yozish namunasi |
| Saqlab bo'lmadi | "⚠️ Hisob-kitob platformaga saqlanmadi." va "Qayta saqlash" tugmasi |
| Hisob-kitobga aloqasi yo'q gap | Javob bermaydi |
