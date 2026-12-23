# HTTP и события

Публичная точка входа — тот же origin, что у приложения. Основной префикс `/api/v1`. Статические OpenAPI JSON доступны для [Identity](../contracts/identity.json) и [Orders](../contracts/orders.json). Внутренние маршруты не опубликованы через Nginx. Swagger доступен у локального сервиса напрямую во время разработки, production его отключает.

|Метод и маршрут|Назначение|
|---|---|
|GET /demo/order|Публичная заявка. Параметр scenario принимает actual, received, sourcing, confirmed, paid|
|GET /demo/export|CSV UTF-8 BOM, параметры сценария как у заявки|
|GET /demo/invoice/download|Исходный PDF attachment|
|GET /auth/options|Доступность настройки почтовой функции|
|POST /auth/register, /auth/verify-email, /auth/resend-code|Регистрация, подтверждение паролем и кодом, новый код|
|POST /auth/login, /auth/refresh, /auth/logout, /auth/logout-all|Сессии и ротация|
|POST /auth/forgot-password, /auth/reset-password|Запрос и применение одноразового сброса. Токен берётся из фрагмента URL и отправляется в JSON|
|GET /users/me, /users/me/sessions|Профиль и сессии|
|DELETE /users/me/sessions/{sid}|Отзыв своей сессии|
|POST /users/me/password|Смена с проверкой текущего пароля|
|PUT /users/membership|Администратор назначает роль в своей компании проверенному адресу|
|GET /orders|Своя компания, q, page с единицы, sort asc или desc|
|GET /orders/{number}|Строки, расчёты, плательщик, счёт, версия, возможные переходы и история одним запросом|
|GET /orders/{number}/export, /orders/{number}/invoice/download|Экспорт или документ доступной компании|
|PATCH /manager/orders/{number}/status|Поля stage, version, reason. Цена, компания и оплата не принимаются|
|POST /manager/orders/{number}/notify-invoice|Запросить уведомление об учебном счёте один раз|

Изменяющие запросы должны содержать точный Origin и `X-Gektor-CSRF: 1`. Браузер посылает HttpOnly cookies. Внешние X-Role и X-User-ID не участвуют в проверке. Ошибки приложения возвращают application/problem+json с status, title, detail, instance. Сетевые ошибки Nginx могут иметь другое тело. 401 означает истёкший или отсутствующий вход, 403 — отсутствие разрешения, 404 — ресурс не найден в компании, 409 — конфликт состояния, 422 — ошибка полей, 429 — лимит. При 409 сначала перечитайте заявку.

События `identity.email_verification_requested.v1`, `identity.password_reset_requested.v1`, `identity.password_changed.v1`, `orders.status_changed.v1` и `orders.invoice_available.v1` передаются на durable exchange events. Идентификаторы сообщения и корреляции — UUID. В зашифрованном теле id, kind, until и данные конкретного уведомления. TTL кода 300 секунд, сброса 900, прочих событий 3600. В брокер не отправляется пароль. Подтверждение Resend записывается как accepted. Статус доставки до почтового ящика неизвестен. Вебхуки не задействованы.
