# Устройство кабинета

## C4 · Контекст

```mermaid
flowchart LR
  visitor[Посетитель] -->|Просмотр без входа| system[Кабинет Гектор]
  buyer[Покупатель] -->|Проверка товаров и счёта| system
  manager[Менеджер] -->|Согласование или отмена| system
  admin[Администратор компании] -->|Назначение прав| system
  system -->|Сервисные письма| resend[Resend]
  materials[Учебные материалы] -->|Однократный импорт| system
```

## C4 · Контейнеры

```mermaid
flowchart TB
  b[Браузер React] -->|HTTPS в production| g[Nginx и статика]
  g --> i[Identity · FastAPI]
  g --> o[Orders · FastAPI]
  o -->|JWT и активная сессия| i
  i --> redis[(Redis)]
  i --> di[(identity)]
  o --> dox[(orders)]
  o --> file[Закрытый PDF]
  i -->|Outbox| q[RabbitMQ]
  o -->|Outbox| q
  q --> n[Notifications · FastAPI]
  n --> dn[(notifications)]
  n -->|Адресаты компании| i
  n -->|HTTPS| r[Resend]
  m[Prometheus] -.-> i & o & n & q
  gr[Grafana] --> m
```

## Данные

```mermaid
erDiagram
 USERS ||--o| COMPANY_MEMBERS : assigned
 COMPANIES ||--o{ COMPANY_MEMBERS : includes
 USERS ||--o{ SESSIONS : starts
 SESSIONS ||--o{ REFRESH_TOKENS : rotates
 USERS ||--o| EMAIL_VERIFICATIONS : pending
 USERS ||--o| PASSWORD_RESETS : requests
 USERS o|--o{ SECURITY_EVENTS : audit
 ORDERS ||--|| PAYER_DETAILS : has
 ORDERS ||--|{ ORDER_ITEMS : contains
 ORDER_ITEMS ||--o| PRODUCT_OFFERS : matches
 ORDERS ||--o| INVOICES : snapshot
 INVOICES ||--|{ INVOICE_ITEMS : freezes
 INVOICES ||--|{ PAYMENT_STATUS_HISTORY : payment
 ORDERS ||--|{ ORDER_STATUS_HISTORY : processing
 ORDERS ||--o{ AUDIT_LOGS : actions
```

Связи на диаграмме относятся к одной логической БД каждая. Внешних ключей между сервисами нет. Identity и Orders ведут каждый свою outbox_events. В Notifications таблица deliveries использует UUID события и адресата для защиты от повторов. Идентификатор компании сверяется через Identity.

## Регистрация

```mermaid
sequenceDiagram
 participant B as Браузер
 participant I as Identity
 participant D as БД Identity
 participant Q as RabbitMQ
 participant N as Notifications
 participant R as Resend
 B->>I: email и пароль
 I->>I: Лимиты и Argon2id
 I->>D: Пользователь, HMAC кода и зашифрованный outbox
 I-->>B: 202
 I->>Q: Событие v1 с ID
 Q-->>I: Publisher confirm
 Q->>N: Запрос на письмо
 N->>R: POST с Idempotency-Key
 R-->>N: Принят и ID провайдера
 N-->>Q: ACK после записи
 B->>I: Email, пароль и код
 I->>D: Проверка попыток, активация, удаление кода
```

## Решение менеджера

```mermaid
sequenceDiagram
 participant M as Менеджер
 participant O as Orders
 participant I as Identity
 participant D as БД Orders
 participant N as Очередь и Notifications
 M->>O: PATCH с версией и причиной
 O->>I: Активны ли пользователь и сессия
 I-->>O: Компания и роль
 O->>D: Блокировка строки своей компании
 alt Версия устарела или переход запрещён
 O-->>M: 409
 else Переход допустим
 O->>D: Этап, версия, история, аудит и outbox одной транзакцией
 O-->>M: Новое состояние
 O->>N: orders.status_changed.v1
 end
```

## Скачивание

```mermaid
sequenceDiagram
 participant B as Покупатель
 participant O as Orders
 participant I as Identity
 participant P as PostgreSQL
 participant F as Файл
 B->>O: GET invoice/download
 alt Закрытая заявка
 O->>I: Сессия и членство
 else Открытая демонстрация
 O->>O: Только public и 853933
 end
 O->>P: Счёт по компании и номеру
 O->>F: Чтение по фиксированному пути
 O->>O: Сверка SHA-256 с БД и манифестом
 O-->>B: PDF attachment либо ошибка
```
