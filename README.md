ПЗПІ-24-2

Карбань Вадим

Програмна система для обліку зайнятості комірок за даними датчиків відстані

---

# SmartRack — IoT-Enabled Cell Occupancy Accounting System

Модульна програмна система для автоматизованого обліку зайнятості комірок лабораторних стелажів на основі 1D-датчиків відстані (Privacy-by-Design, без відеоспостереження та біометрії).

## Архітектура та структура репозиторію

Репозиторій організовано як масштабований монорепозиторій для послідовної реалізації всіх рівнів системи без дублювання коду між лабораторними роботами:

```text
.
├── docker-compose.yml       # Оркестрація інфраструктури (PostgreSQL 16; розширюється на повний стек)
├── backend/                 # Серверна частина: Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, pytest
│   ├── alembic/             # Міграції схеми PostgreSQL 16 (13 таблиць у 3НФ)
│   ├── app/                 # Шари API, core (i18n/auth/exceptions), db, models, repositories, schemas, services
│   ├── scripts/             # Допоміжні утиліти (експорт OpenAPI, симулятор контролера ESP32)
│   └── tests/               # Модульні та інтеграційні тести (pytest на PostgreSQL)
├── firmware/                # [ЛР4] Прошивка IoT-контролера ESP32-WROOM-32 (C++ / PlatformIO / VL53L0X / BLE / LittleFS)
├── web/                     # [2-й семестр] Вебклієнт (React 18 + TypeScript + Vite + Tailwind CSS)
├── mobile/                  # [2-й семестр] Мобільний клієнт Android (Kotlin + Jetpack Compose + CameraX QR + BLE)
├── infra/                   # Конфігурації інфраструктури та ініціалізація сервісів
│   └── postgres/            # SQL-скрипти ініціалізації баз даних (smartrack, smartrack_test)
└── docs/                    # Централізована документація проєкту
    ├── api/                 # Специфікація REST API у форматі OpenAPI 3.1 (openapi.json)
    ├── diagrams/            # Архітектурні діаграми (PlantUML) та ER/БД-схеми (Draw.io)
    └── reports/             # Текстові версії звітів і Vision & Scope (UTF-8)
```

## Швидкий старт (Backend + PostgreSQL 16)

1. **Запустити базу даних PostgreSQL 16 (Docker):**
   ```bash
   docker compose up -d
   ```

2. **Підготувати віртуальне середовище Python і залежності:**
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Застосувати міграції та наповнити БД початковими даними:**
   ```bash
   alembic upgrade head
   python -m app.db.seed
   ```

4. **Запустити сервер розробки та відкрити Swagger UI:**
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   Інтерактивна документація: `http://127.0.0.1:8000/docs`

5. **Запустити тести, симулятор ESP32 та експорт OpenAPI:**
   ```bash
   pytest -v
   python scripts/simulate_rack.py
   python scripts/export_openapi.py
   ```

## Дорожня карта розробки

- **Етап 1 (Vision & Scope):** сформовано вимоги, архітектуру 5 рівнів та модель станів (`docs/reports/arkpz-pzpi-24-2-karban-vadym-task1.txt`).
- **Етап 2 (БД, ORM та REST/WebSocket API):** реалізовано 13 базових таблиць PostgreSQL 16, репозиторії SQLAlchemy 2.0, базовий REST/WebSocket API, i18n (`uk`/`en`, `мм`/`in`, UTC+локальний час), GDPR та симулятор (`backend/`, `docs/diagrams/`).
- **Етап 3 (Бізнес-логіка та адміністрування — реалізовано):** розширено `backend/` до 49 шляхів REST API та 14 таблиць (міграція `b7e3c91a2d44` для `certificates`) — рушій правил `DISC_01`–`DISC_07` із one-click діями, AI-діагностика (Gemini + fallback), математична аналітика (`OR`, `IBR`, `SVU`, $\sigma$, CSV-експорт), адміністрування користувачів, retention purge, SHA-256 бекапи/експорт/імпорт та X.509-сертифікати (`18` тестів `pytest`, `docs/reports/arkpz-pzpi-24-2-karban-vadym-task3.txt`).
- **Етап 4 (IoT-клієнт):** реалізація прошивки ESP32 з датчиками відстані, офлайн-буфером LittleFS та BLE-калібруванням у `firmware/`.
- **Етап 5 (Клієнтські застосунки):** вебпанель у `web/` та мобільний Android-застосунок у `mobile/`.
