# صَقْل (Saqil) by Thamer

Self-hosted video and image studio: upscale, 9:16, 60 fps, colour/denoise/sharpen, stabilise, audio cleanup, trim, compress, GIF, MP3.
Python standard library + FFmpeg.

## Run locally
```bash
SAQIL_PASSWORD='a-long-password' python3 saqil.py   # http://127.0.0.1:8777
```

## النشر على أوراكل (بجانب codeguard)
1. في DuckDNS أنشئ اسم جديد (مثل `saqil-thamer`) ووجّهه لنفس IP السيرفر.
2. ادمج تعديل Caddy في مستودع `haris-alkood`.
3. على السيرفر:
```bash
git clone https://github.com/t7us/thamer-tools.git ~/thamer-tools
bash ~/thamer-tools/saqil/deploy.sh
echo 'SAQIL_DOMAIN=saqil-thamer.duckdns.org' >> ~/codeguard/.env
cd ~/codeguard && sudo docker compose up -d
```
4. افتح الرابط؛ اسم المستخدم أي شيء، وكلمة المرور اللي طبعها السكربت (ومحفوظة في `saqil/.env`).

## تحديث تلقائي (اختياري)
أضف في إعدادات هذا المستودع نفس الأسرار `OCI_HOST` و`OCI_USER` و`OCI_SSH_KEY`، وبعدها كل دمج في `main` يحدّث السيرفر.
