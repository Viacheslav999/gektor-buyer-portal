# Матрица приёмки

Пути указаны относительно корня. Критерии исходного brief.md вынесены наверх. Статус «локально» означает воспроизводимую проверку на машине разработчика.

|Требование|Реализация|Код|Способ проверки|Тест|Факт|
|---|---|---|---|---|---|
|Заявка и реквизиты|Номер, компания, карточка и диалог|frontend/src/Detail.tsx, services/orders/app/seed.py|Открыть реквизиты, сравнить ИНН и КПП|demo.spec.ts, test_materials|Локально|
|Процесс, пройденные этапы, действие клиента|Этап, подсказка, история и 5 сценариев|Detail.tsx, services/orders/app/domain.py|Переключить приём, подбор, подтверждение|test_transitions, demo.spec.ts|Локально, ранние шаги без вымышленных дат|
|Оплата отдельно от обработки|Учебная проекция paid сохраняет 9/10|services/orders/app/main.py|Оплатить только в сценарии, вернуться в исходный|demo.spec.ts, test_manager_and_invoice|Локально|
|Все строки и их соответствие|Два названия в одной строке, SKU, ед., количество, цены и сроки|Products.tsx, storage.py|Сверить JSON, CSV и интерфейс|test_materials, test_bad_row|Локально, все 10|
|Обработка неизвестной цены|pending, null и пояснение|domain.py, Products.tsx|Оставить фильтром одну строку|Products.test.tsx, demo.spec.ts|Локально|
|Итог оценённых строк|Расчёт в копейках, отдельный снимок|domain.py, seed.py, migrations/versions/001.py|Сверить 9 строк и итог, попытка изменения|test_import, test_materials|13 178 600 коп.|
|Скачиваемый счёт|PDF attachment, контроль файла и доступа|storage.py, main.py, Shared.tsx|Скачать в браузере и сравнить SHA-256|demo.spec.ts, test_import, test_other_company|Совпадает|
|Desktop и мобильная вёрстка|Таблица и карточки, модальные окна|frontend/src/styles.css|320–1920 px, длинные строки и фокус|demo.spec.ts, axe|7 ширин, 2 проверки axe|
|Размещение без входа|Открытый корневой маршрут, TLS-конфигурация|infrastructure/nginx, compose.production.yaml|Прямой HTTPS и PDF|scripts/smoke.sh, локальный TLS|Публичный URL отложен|
|GitHub для проверяющего|Приватный репозиторий GitHub и workflow|.github/workflows/ci.yml|Проверить доступ без аккаунта или выдать доступ|git ls-files, Gitleaks|Репозиторий опубликован, доступ проверяющему не выдан|
|Описание и воспроизводимость|README, запуск, ограничения и AI|README.md, docs/|Повторить запуск и smoke|scripts/check.sh|Локально|

## Дополнительные требования

|Группа|Решение и путь|Как проверено|Статус и границы|
|---|---|---|---|
|Архитектура, стек, инфраструктура|services/*, common/, compose.yaml, Dockerfile, uv.lock, package-lock.json|Сборка 7 образов, запуск, повторные миграции|Локально. Одна физическая БД, отдельные логические базы. Изолированный Compose вместо Testcontainers|
|Идентификация и защита|services/identity/app, common/api.py|test_access_and_lifecycle, test_security, test_change_password, account.spec.ts|Локально с тестовой почтой. Один активный контекст компании|
|События и письма|common/events.py, services/notifications/app|test_rollback_and_retry, test_delivery_idempotence, test_template, account.spec.ts|Реальный RabbitMQ, тестовый получатель. Принятие Resend и доставка не проверены|
|API и менеджер|services/orders/app/main.py, Detail.tsx, contracts/|test_manager_and_invoice и второй браузер|Локально. Нет ввода новых предложений и выставления следующих счетов|
|Изоляция|Фильтр компании, introspection и разделение training/public|test_other_company, test_access_and_lifecycle|Локально. Нет самостоятельного подключения к компании|
|Интерфейс|Account.tsx, Products.tsx, Detail.tsx, Shared.tsx|Vitest и Playwright|Локально. Нет полного ручного аудита WCAG и всех браузеров|
|Безопасность и эксплуатация|docs/security, scripts/security.sh, scripts/backup.sh, scripts/restore.sh|Сканеры, локальные архивы, пробное восстановление|Частично. Нет внешнего хранилища и проверки аварийного переключения|
|Наблюдаемость|infrastructure/grafana, infrastructure/prometheus, common/api.py|API Grafana и запрос up в Prometheus|4 цели доступны. Выгрузка OTLP не проверена|
|Производительность|tests/load/read.js|k6 и Lighthouse|Локально, см. отчёты|
|Сборка, выпуск и эксплуатация VPS|.github/workflows/ci.yml, scripts/deploy.sh|Проверки компонентов локально, compose config, nginx TLS|Actions успешно; GHCR, DNS, публичная сеть и откат на VPS не проверены|


## Дополнительная инженерная доработка

|Группа|Решение|Статус|
|---|---|---|
|Realtime|SSE и Redis Pub/Sub|Интеграционный тест пройден|
|Кеширование|Redis и прогрев пяти сценариев|Проверено локально|
|Redis ACL|Раздельные пользователи и права|Проверено локально|
|Межсервисная защита|Раздельные ключи авторизации|10 тестов безопасности|
|CI|GitHub Actions|Успешно|
|CD|GHCR и автоматический откат|Реализовано, VPS не проверен|
