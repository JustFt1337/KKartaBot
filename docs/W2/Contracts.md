# Контракты, приватность и приёмка

[W2.4 · отчёт и приёмка](W24.md) · [Актуальные источники, проекции и ограничения](NativeCatalog.md) · [Guiding Star](GuidingStar.md)

[Реализация W2.2 и W2.3, измерения и ограничения](Lab.md) · [Действующий контракт стенда](Telemetry.openapi.json)


## Действующий /kk/v1 (POST JSON, no-store)

- pair {} → user_code (10 base32), device_code (43), expires_in 600, interval 5. В браузер только /pair#USER_CODE. Браузер сверяет устройство и scopes, pair/inspect показывает активные profiles и free. pair/decision после подтверждения с pid либо new_profile и approve. Повторный подсчёт мест под BEGIN IMMEDIATE. 409 limit оставляет выбор существующего профиля. Пароль, MFA, cookies, CSRF и pair_ticket остаются на сайте.
- pair/poll {device_code,cancel?} → pending либо однократный token. 429 wait соблюдать интервал, 410 expired начать заново. device {} с Authorization Bearer → username, display, kkid, avatar, badges, role, state, license(status,ends,slots,features), used, profile, profile_id, device, seen, expires. W2.1 добавляет free, term и avatar_label. device/logout {} отзывает только этот токен. Устройство живёт до 30 дней, первый контакт за 600 с. Не пересылать заголовок при redirect.
- Сервер выводит uid,pid из digest и проверяет срок, generation, profile_rev, активность и feature при каждой операции и повторно перед доставкой. Клиентский таймер лишь обновляет представление. При 401 стереть локальный доступ, 403 остановить защищённые действия и показать причину, при timeout/5xx блокировать сетевые модули до новой проверки. Старый клиент совместим с добавочными полями. Device не даёт web/admin-прав.

## Предлагаемые маршруты W2.3+ (закрыты в W2.1)

|Маршрут|Содержание и ответы|
|---|---|
|POST /kk/v2/sessions|Bearer, {schema:1,run_id,consent_rev,channels}. Проверить серверные настройки и права, вернуть sid, server_time, next_seq, retry_after. Повтор по (did,run_id) возвращает тот же sid.|
|POST /kk/v2/batches|Bearer, JSON ≤64 KiB, без сжатия, {sid,seq,observed_at,elapsed_ms,consent_rev,samples:[{offset_ms,metric,value,quality,unit}]}. UTC seconds и монотонный offset от начала пакета. До 256 точек. 202 {ack,missing_ranges}, 200 при идентичном повторе, 409 при другом digest с тем же seq.|
|POST /kk/v2/end|{sid,seq,elapsed_ms,reason} с проверкой привязки устройства. Идемпотентное закрытие. Отсутствие end означает неизвестный исход.|
|GET /kk/v2/profiles/{pid}/latest, /sessions, /range, /inventory, /collections|Web session владельца. from inclusive, to exclusive, step raw/hour, cursor, limit ≤500. {as_of,revision,coverage,rows,next_cursor}. Диапазон ≤48 ч raw или 30 дней hourly. ETag зависит от uid, pid, согласия и версии, Cache-Control private, no-cache.|
|POST /kk/v2/incidents|Bearer + diagnostics, отдельное согласие, sid диагностики, report_id, schema kk.diagnostics.report/1 и allowlisted payload. 202 после durable commit. GET /kk/v2/profiles/{pid}/incidents и /incidents/{id} только владельцу.|
|POST /kk/v2/export и /erase|Web session, CSRF и step-up, pid, категории, период, request_id. 202 с job_id, выдача только инициатору.|

Валидировать целые seq ≥1, конечные числа, единицы, версию схемы, согласие и принадлежность sid. Decimal передавать строкой. Недоступные точки — null с причиной. Отклонить будущее >120 с или старше TTL, 422 на неизвестный metric. Обновлять latest только по более свежему наблюдению, ack — наибольшая непрерывная последовательность. Online по server receive свежего heartbeat <90 с, stale до 5 мин, далее offline. Backfill, открытие кабинета и проверка device не обновляют присутствие. Буфер клиента до 120 пакетов или 2 MiB в RAM. После сети дослать с теми же seq, jitter 2…60 с, учитывать Retry-After. При вытеснении пометить gap и открыть новый sid. Не переносить очередь в другой профиль.

## Доставка и защита

Classic: kk/protocol.decode требует scene, сравнивает с fixture. Создать новый адаптер проверенных окон в контракт kk_classic, сохранить Decimal, phases, интервалы с пробелами и coverage. Не вызывать fixture для новых данных. В job записывать идентичность источника и диапазон/ревизию, перед рендером фиксировать окно, не держать DB lock. Переиспользовать metrics.calculate, series, plots, presentation и Telegram.send_document. Перенести visible, RU/EN, timezone, quiet, auto, upload, alerts и проверку перехода false→true. Дубликат события не уведомляет повторно. При отзыве, отключении или смене получателя отменять очередь. Без Telegram разрешать историю при отдельном согласии.

Diagnostics: из #40 сохранить два alternating ring slots на 5 минут, lease раз в секунду и снимок раз в 5 с. Разделить capture, local save, upload и Telegram. Все выключены до выбора. Для чужого живого lease восстановление запрещено. После устаревания проверить последнюю целую ревизию pending, unclean_shutdown не приравнивать к kick. События rejoin только слушать, не создавать второй teleport. Финализировать один report_id при исходе или дедлайне, вынести HTTP за пределы игрового потока. Локально до 10 файлов/7 дней, экспорт и очистка. Старые файлы не отправлять автоматически.

В #15 предел 2 MiB и 30 дней, текущий ops/accounts.mjs пропускает лишь 16 KiB вне S1. Для incidents ввести точечное исключение 512 KiB и согласованный серверный лимит, обрезать низкоприоритетные сэмплы с отметкой до сериализации. На сервере до 4 MiB на профиль и 7 дней, далее только метаданные до 30 дней. Проверять allowlist до записи на диск и повторно перед отправкой. Исключить произвольные логи, ввод, URL, координаты, имена, chat, заголовки, пути и приватные серверы. Сохранить только безопасные числовые счётчики. Ключ (uid,pid,report_id), digest и outbox в одной транзакции. 400/409/413/415/422 → rejected, 401/403 → остановить, 429/5xx → ограниченный retry. Получатель из verified identity. После неоднозначного ответа Telegram показать uncertain, не обещать exactly-once. Отдельная очередь JSON и просмотр владельцем не зависят от upload статистики.

Worker расширять явными method/path, не пересылать cookies клиента устройства, редактировать логи, не кешировать ответы. Обновлять edge tests, Docker и миграции совместно. Не доверять клиентскому Roblox ID, display, путям или произвольному destination. В неподконтрольном хосте нельзя гарантировать секретность памяти. Session Only, отзыв на сайте и отсутствие бессрочного ключа ограничивают риск. Никаких изменений DNS, Edge Secret, production или зависимостей от MichaelSwarm.

## Матрица приёмки

|Сценарий|Ожидание|Проверка|
|---|---|---|
|Два одобрения на одно место, повторный poll, отмена, expiry|Одна выдача, без скрытых профилей|tests/test_rights.py|
|Вход, activation, Browser Confirmation, revoke|TLS localhost и реальный Device, повтор отклонён|WebsiteW1/e2e.py + W1_CLIENT|
|Разные устройства, профили, смена generation|Только соответствующий grant работает|test_rights и test_account_stats|
|Edge, пароль, MFA, export backup|Секреты не возвращаются клиенту|tests/edge.mjs, test_accounts, test_account_backup|
|Офлайн, сброс, повторный вход, старый callback|Нет доступа по старой сессии, UI продолжает работать|Клиентский check.mjs и обязательная ручная приёмка|
|Replay, out-of-order, TTL, delete, две вкладки|Нет двойных точек и межпрофильных чтений|Будущая W2.3–4|
|Пустые интервалы, RU/EN, смена Telegram|Нет ложных нулей и отправки новому чату|Будущая W2.5|
|Crash при записи, отказ Bot API, rejoin|Один инцидент без повторного teleport|Будущая W2.6|
