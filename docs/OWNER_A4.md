# Phase A.4 · быстрый старт владельца

Статус на момент подготовки: **production не изменён**. Публичный клиент
(`4cbab85`) и ветка `release` не затронуты. Новый backend и Worker можно
включить только после вашего согласования и наличия доступа к Bothost,
Cloudflare и Resend.

## Что уже готово

- Backend PR #4 (`review/a1-account-integration`) содержит изменения PR #2 и
  PR #3; merge-коммит интеграции — `9b74965`, текущий head — `f75135a`.
  PR остаётся draft и не смержен.
- Клиентский PR #42 (`feature/kk-account-phase-a`) выпускает отдельный
  артефакт `KartaAccount-A4-Beta`: `KartaAccount.luau` (сетевой beta-клиент),
  offline `KartaPreview.*`, README, BETA_TESTER и ZIP. В public release
  изменений нет.
- Проверки: Linux CI — после push веток; локально — Python/JS/Worker тесты,
  локальный HTTPS Device E2E, native Studio preview и backup/restore на
  изолированной БД.

## Перед развёртыванием

1. Убедиться, что оба CI зелёные, и согласовать окно остановки бота.
2. Сохранить существующие значения Bothost и Cloudflare: `BOT_TOKEN`,
   `KK_SMTP_PASSWORD`, `KK_OWNER_KKID`, `KK_OWNER_TELEGRAM`,
   `KK_OWNER_TOTP_SEED`, `KK_EDGE_SECRET` (если задан вручную),
   `KK_PUBLIC_ORIGIN`, `KK_ORIGIN`. Не перевыпускать их без причины.
3. Сделать backup аккаунт-базы **до** обновления. Если доступна консоль:
   `python -m kk.account_backup backup /app/data/kk-a4-before.sqlite` (можно
   при работающем приложении). Если консоли нет — штатный снапшот тома.
   Дополнительно сохранить `.edge-secret` вне тома. Проверить копию:
   `python -m kk.account_backup verify /app/data/kk-a4-before.sqlite`.
4. Не задавать `KK_ALLOW_PILOT_MIGRATION=1`, не менять `KK_DB` и не создавать
   новое приложение/том.

## Обновление

1. Закрыть внешний трафик (Worker) и остановить приложение Bothost; убедиться,
   что остался один polling-процесс или он остановлен.
2. Развернуть ветку `review/a1-account-integration` в существующем Bothost с
   его Dockerfile. Первый запуск применит только `kk/005.sql`.
3. Обновить Worker из `ops/accounts.mjs` той же ветки; сохранить
   `KK_ENABLED=1`, `KK_PUBLIC_ORIGIN`, `KK_ORIGIN`, `KK_EDGE_SECRET` и маршрут.
   Новый Worker буферизует POST-тело и поддерживает `/health`, `profiles/edit`,
   `profiles/delete`.
4. Включить Worker только после проверки origin на `/health` и `/kk/v1/csrf`.
5. Выдать один тестовый Beta Tester ключ, пройти регистрацию/активацию на
   тестовом аккаунте, создать профиль, подключить устройство и проверить
   состояния доступа. Не использовать данные других людей.

## Проверка после запуска

- `curl -fsS https://kk.michaelswarm.site/health` → `{"status":"ok"}`; `503` —
  проблема БД, stats-worker или polling.
- `curl -fsS https://kk.michaelswarm.site/kk/v1/csrf` → JSON `csrf` и cookie
  `__Host-kk` с `Secure`, `HttpOnly`, `SameSite=Lax`.
- В Telegram @KKarta_app: `/start`, `/admin`, `/admin beta_keys N` (создаёт
  только заявку, ключи выдаются после пароля/TOTP на сайте).
- Owner: значок Founder, `Closed beta overview`, выдача/отзыв лицензии,
  Direct grant по KK ID, бейджи, управление профилями.
- Тестовый клиент: splash → вход/подтверждение → device token → Welcome →
  Framework → KK Account; отдельно — отзыв устройства и лицензии.
- Проверить `PRAGMA integrity_check`, `PRAGMA foreign_key_check` и версии
  схемы 2–5 на остановленной/защищённой копии.

## Backup/restore

```text
python -m kk.account_backup backup <новый-файл.sqlite>
python -m kk.account_backup verify <файл.sqlite>
# только при остановленном приложении:
python -m kk.account_backup restore <файл.sqlite>
```

`restore` сам проверяет process-lock, integrity, foreign keys, версии и
checksum схемы и заменяет БД атомарно. После восстановления следующий запуск
применит недостающие миграции. База содержит email, PHC-пароли, хеши
устройств/ключей и аудит: хранить копии как секрет. `.edge-secret`, SMTP-пароль
и TOTP-сиды в копию не входят.

## Откат

- Сначала закрыть трафик и остановить приложение. Для отката кода вернуть
  предыдущий согласованный коммит и пересобрать существующий Bothost. Схему 5
  не откатывать: A.1-код проверяет версии 2–4 и продолжает работать на схеме 5.
- Worker-откат — вернуть предыдущий `ops/accounts.mjs` с тем же секретом.
- При откате данных использовать только согласованную копию; потеря данных
  после её снятия — отдельное решение владельца.
- Не запускать две версии одновременно и не переиспользовать старые токены.

## Ограничения и блокеры

- Нет production-доступа/согласования: production не развёрнут и не проверен
  live; `/health` на production пока 404, публичный сайт — старой версии.
- Сетевой `KartaAccount.luau` требует executor-глобалы и не проверялся в
  Roblox Studio; native-проверка выполнена только для offline preview.
- Реальное vault-хранилище хоста не предоставлено; Remember Device остаётся
  Session only.
- Rate limit приложения хранится в памяти; WAF/лимиты Cloudflare нужно
  настроить отдельно.
- Восстановление проверено на изолированной базе, не на production.
