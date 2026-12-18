# W2 · Архитектура и матрица интеграции

[W2.4 · отчёт и приёмка](W24.md) · [Актуальные источники, проекции и ограничения](NativeCatalog.md) · [Guiding Star](GuidingStar.md)

[Реализация W2.2 и W2.3, измерения и ограничения](Lab.md) · [Действующий контракт стенда](Telemetry.openapi.json)


Проект для утверждения 17.12.2026. Состояние исходников, без предположений о развёрнутых версиях. [Клиент и каталог](https://github.com/JustFt1337/KonturnayaKarta/tree/feature/w2-native-account/docs/W2) · [ADR и ёмкость](Storage.md) · [Контракты, угрозы, миграция и приёмка](Contracts.md) · [Website Master Specification](../../WebsiteW0/README.md) · [матрица W0](../../WebsiteW0/Telemetry.md).

## Что наследуем

|Срез GitHub|Подтверждение и граница переноса|
|---|---|
|KonturnayaKarta #40 99b8da9|В release ветки есть кольца, lease, pending, recovery, outbox, Auto Rejoin и тесты Phase2.1. В main другой жизненный цикл rejoin, включая RBC. Переносить наблюдателей и тесты по отдельности.|
|#41 53b47b5|docs/kk-review, CloudConfigs задают модель uid, прав, Studio и ADR 05. Проектные OpenAPI, макеты и стоимость не доказывают наличия маршрутов.|
|#42 4bce386|Device, Account, Lucide, HostTest и build.py. Build встраивал вход только в артефакт. После logout требовался restart, проверка в окне ручная.|
|main 4babb95|Общая база #40/#42 4cbab85, далее 31 коммит на main. Используем текущие Bridge, Editors, Views, профильные транзакции, KartaCore, Stats, Dashboard и Webhook. Детали у клиента.|
|MichaelSwarm #15 58567f3|kk_store.prepare_report, accept_report, due_reports и KKService delivery дают очищенный JSON, дедупликацию и send_document. Старые key, Telegram ID и Roblox ID исключить из модели полномочий.|
|MichaelSwarm #16 c27b588 → KKartaBot #1 dbcc36e|metrics.py, series.py, render.py совпали по SHA-256 между #16 и W1. Сохранить layout, contract, plots, presentation, языки, безопасные ресурсы. В #1 собственные API, pilot/latest/seen/jobs, Worker, simulator. kk/diagnostics.py содержит offline subset, нет приёма и доставки.|
|#2 c68cdf8 → #3 3041e23|Accounts, cabinet, rights, account_bot, account_stats, миграции 002–004 (включая job_origin). Docker, конфигурация запуска, постоянный storage и Edge. Старый ops/worker.js не шаблон для авторизованных страниц.|
|#4 8eccaf7|005, резервирование, runtime_lock, администрирование, отзыв, права, тесты beta. Pilot после привязки задаёт предпочтения. Реальные полномочия проверяет rights.|
|design/website-w0 6525344 → #5 09d2df3|W0.3 — демонстрационные ряды, координаты, правила мутаций и экипировки. W1 React + подготовленные workflows кабинета, 006 appearance, avatars, visibility, отчёты и настройки. dashboard.tsx оставляет пустые поля без сессии. Пустой approved asset-pack исключает обещание полных изображений.|
|Новая работа|Единое наблюдение, согласия и буфер, приём версионных пакетов, сессии, ряды, range API, история инцидентов и адаптер наблюдений Classic. Ни один этот поток не включается при входе W2.1.|

## Граф зависимостей

```mermaid
flowchart TD
  A["KartaUI · Device"] --> B["KK Account · rights"]
  C["Локальные наблюдения"] --> D["Нормализация и согласие"]
  D --> E["Statistics"]
  D --> F["Diagnostics"]
  E --> G["Worker → KKartaBot"]
  F --> G
  G --> B
  B --> H["SQLite по uid и pid"]
  H --> I["Dashboard и Session History"]
  H --> J["Задания Classic и JSON"]
  J --> K["Telegram"]
  H --> L["Inventory и Collections"]
  L --> M["Hive Lab и Studio"]
  B --> N["Cloud Configs"]
  I --> O["Отдельная публичная проекция"]
```

Стрелка обозначает потребителя или вызов. Веб-кабинет читает только через API с web session. Профиль выбирается в браузере. Несколько устройств могут наблюдать один pid, каждое имеет свой sid. По умолчанию показывать последний свежий sid с выбором источника, никогда не суммировать параллельные балансы. Настройки KartaConfig локальны. Cloud Configs в будущем получает только явный экспорт по белому списку с версией и optimistic revision. Studio/Hive Lab работают с копией и отмечают симуляцию. Global Leaderboards требуют отдельного opt-in, проверки происхождения и защиты от подделки. Не публиковать клиентский баланс как подтверждённый рейтинг.

## Последовательность поставки

|Этап|Зависимость, работа, критерий выхода|
|---|---|
|W2.1|На W1 добавить минимальную проекцию device и native Account. Пройти TLS pairing, отзыв, повторный вход, parity release. До публичной поставки нужен проход в реальном хосте.|
|W2.2|На Account разделить согласия, собрать только доступные локальные показатели, реализовать typed samples, монотонное время, ограниченный буфер и экран предпросмотра. Без сети по умолчанию. Сверить два разрешённых запуска с UI вручную, включая пропуски и расход.|
|W2.3|После решения о хранении внедрить ingest, sid, дедупликацию и агрегаты под флагом. Проверить replay, TTL, export/delete, нагрузку и откат на копии.|
|W2.4|W1 подключить к latest, range и sessions. Проверить два аккаунта, смену устройства, offline, смену зоны, мобильный экран и недоступные точки.|
|W2.5|Classic получает окна W2.3. Сравнить контрольное окно с эталоном, неполное с sparse-сценарием, RU/EN, alerts, quiet hours, документ, отказ Telegram и отзыв очереди.|
|W2.6|Параллельно после W2.2 адаптировать #40/#15 в независимый канал. Проверить crash между версиями, успешный и неудачный rejoin, приватность документа и историю владельца.|
|W2.7|Снимки и diff Inventory/Collections, модель улья, доступный экспорт. Пройти isolation/delete и нагрузку. Отдельные решения по редактированию Studio, публикации конфигов и рейтингам.|
