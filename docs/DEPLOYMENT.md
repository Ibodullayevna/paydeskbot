# Ishga tushirish

## Nima kerak

- Linux server: Docker va Docker Compose plugin bilan, kamida 2 GB RAM.
- Domen, uning A yozuvi server IP manziliga yo'naltirilgan. 80 va 443 portlar ochiq.
- Telegram bot tokeni.

Telegram Web App faqat HTTPS manzilda ochiladi. Sertifikatni Caddy o'zi oladi va yangilaydi.

## 1. Bot yaratish

1. [@BotFather](https://t.me/BotFather) da `/newbot` yuboring, token va bot nomini saqlang.
2. O'z Telegram ID raqamingizni bilib oling, masalan [@userinfobot](https://t.me/userinfobot) orqali.

Buyruqlar va Web App menyu tugmasini bot ishga tushganda o'zi o'rnatadi.

## 2. Sozlash

```bash
git clone https://github.com/Ibodullayevna/paydeskbot.git
cd paydeskbot
cp .env.example .env
chmod 600 .env
```

`.env` faylida "Majburiy" bo'limini to'ldiring. `DJANGO_ALLOWED_HOSTS` ichida `localhost` qolishi shart, health check undan foydalanadi.

## 3. Ishga tushirish

```bash
docker compose up -d --build
docker compose ps
curl https://pay.example.uz/readyz
```

`migrate` konteyneri ishini tugatib to'xtaydi, qolganlari `running` bo'lishi kerak.

## 4. Birinchi administrator

```bash
docker compose exec api python manage.py create_owner --telegram-id 123456789 --name "Ism Familiya"
```

Endi botga `/start` yuboring. Keyin Web App'da **Profil > Xavfsizlik** bo'limida ikki bosqichli tasdiqlashni yoqing, **Sozlamalar** da komissiyani tekshiring.

## Yangilash

```bash
docker compose exec backup sh /backup.sh once
git pull
docker compose up -d --build
```

Migratsiyalar avtomatik bajariladi.

## Zaxira nusxa

`backup` konteyneri har kuni `backups/` papkasiga baza (`db-*.dump`) va yuklangan fayllarni (`media-*.tar.gz`) yozadi. 14 kundan eski nusxalar o'chadi (`BACKUP_KEEP_DAYS`).

Nusxalar shu serverning o'zida turadi, server yo'qolsa ular ham yo'qoladi. Ularni har kuni boshqa joyga ko'chiring:

```bash
# boshqa kompyuterda, cron orqali
rsync -a server:/opt/paydeskbot/backups/ ~/paydeskbot-backups/
```

`.env` faylini ham alohida, xavfsiz joyda saqlang.

Tiklash **joriy ma'lumotlarni to'liq almashtiradi** va tasdiq so'raydi:

```bash
./deploy/restore.sh backups/db-SANA.dump backups/media-SANA.tar.gz
```

Tiklashni oyda bir marta alohida serverda sinab ko'ring.

## Kuzatuv

| Nima | Qanday |
|---|---|
| Holat | `https://DOMEN/readyz`: tashqi monitoring xizmatiga ulang |
| Loglar | `docker compose logs -f api bot worker` |
| Moliyaviy tafovut | Logda `Ledger mismatch`: darhol tekshiring |
| Zaxira nusxa xatosi | `docker compose logs backup` ichida `Backup FAILED` |

## Muammolar

| Belgi | Sabab |
|---|---|
| Web App tugmasi yo'q | `WEBAPP_URL` `https://` bilan boshlanmagan |
| Barcha so'rovga 400 | Domen `DJANGO_ALLOWED_HOSTS` ichida yo'q |
| Bot `Conflict` xatosi | Shu token bilan ikkinchi bot nusxasi ishlayapti |
| Sertifikat olinmadi | DNS yozuvi yoki 80-port, `docker compose logs web` |
| Administrator kod qurilmasini yo'qotdi | Bosh administrator uchun quyidagi buyruq |

```bash
docker compose exec api python manage.py shell -c \
  "from accounts.models import User; User.objects.filter(telegram_id=123456789).update(totp_enabled=False, totp_secret='')"
```

`bot` va `beat` xizmatlarini ko'paytirmang: har biridan bittadan ishlashi kerak.
