# راهنمای امضای امن APK اندروید

این راهنما برای برنامه «قبله‌نمای مکه ایران» است. کلید امضا را فقط روی دستگاه خودتان بسازید؛ آن را در مخزن GitHub یا چت نفرستید.

## ۱) ساخت کلید روی گوشی اندروید

1. از فروشگاه معتبر، Termux را نصب کنید (ترجیحاً نسخه رسمی F-Droid یا GitHub پروژه Termux).
2. Termux را باز کنید و این فرمان‌ها را اجرا کنید:

```sh
pkg update -y
pkg install openjdk-17 git -y
git clone --depth 1 --branch fix/android-release-signing-play-protect https://github.com/farzin0369/Youtube1.git
cd Youtube1
bash tools/generate_android_signing_key.sh
```

3. اسکریپت دو رمز تازه و قوی می‌خواهد. رمزها را در جای امن و آفلاین نگه دارید. بهتر است هرکدام حداقل ۱۲ تا ۱۶ نویسه و غیرقابل حدس باشد.
4. در پایان دو فایل محلی ساخته می‌شود:
   - `ghebleh-release.jks` — کلید خصوصی امضا
   - `ghebleh-release.base64` — نسخه متنی برای قرار دادن در GitHub Secret

**هرگز این دو فایل یا رمزها را در مخزن عمومی، پیام‌رسان یا چت ارسال نکنید.** از فایل JKS دو نسخه پشتیبان رمزگذاری‌شده و امن نگه دارید. اگر این کلید گم شود، به‌روزرسانی روی نصب‌های امضاشده با همین کلید ممکن است دیگر امکان‌پذیر نباشد.

## ۲) افزودن چهار GitHub Actions Secret

در GitHub مخزن `farzin0369/Youtube1` را باز کنید:
Settings → Secrets and variables → Actions → New repository secret

چهار Secret زیر را دقیقاً با همین نام بسازید:

| نام Secret | مقداری که باید وارد شود |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | تمام محتوای فایل `ghebleh-release.base64` |
| `ANDROID_KEYSTORE_PASSWORD` | رمز اولی که برای keystore ساختید |
| `ANDROID_KEY_ALIAS` | دقیقاً `ghebleh-release` |
| `ANDROID_KEY_PASSWORD` | رمز دوم کلید |

برای دیدن محتوای فایل base64 در Termux:
```sh
cat ghebleh-release.base64
```
متن طولانی را کامل کپی کنید و فقط در Secret مربوط به GitHub قرار دهید. پس از ثبت Secretها، متن base64 را از کلیپ‌بورد پاک کنید.

## ۳) اجرای ساخت

به Actions → Build Android APK بروید و Run workflow را روی شاخه
`fix/android-release-signing-play-protect` اجرا کنید. در اجرای موفق، Artifact با نام
`GheblehNemayeIran-release-apk` باید ایجاد شود.

## نکات امنیتی و Play Protect

- فایل JKS رمزگذاری‌شده با دو رمز است؛ Secretهای GitHub نیز به‌صورت محرمانه نگهداری می‌شوند.
- کلید امضا را عوض نکنید و از آن پشتیبان بگیرید؛ نسخه‌های بعدی باید با همان کلید امضا شوند.
- امضای Release به‌تنهایی تضمین نمی‌کند Play Protect هشدار را حذف کند. هشدار ممکن است به ناشناخته بودن برنامه یا شهرت/ارزیابی آن مربوط باشد.
- برای توزیع رسمی و اعتماد بیشتر، انتشار از مسیر Google Play و طی بررسی‌های آن مناسب‌تر است.
- این اسکریپت کلید را محلی تولید می‌کند؛ کلید یا رمزها را به هیچ سرویس ثالثی نمی‌فرستد.
