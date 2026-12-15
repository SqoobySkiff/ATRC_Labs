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
├── docker-compose.yml       # Повне розгортання: PostgreSQL 16 + FastAPI Backend + Nginx React Web UI
├── backend/                 # Серверна частина: Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, pytest
│   ├── Dockerfile           # Образ серверної частини (автоміграції Alembic + seed + Uvicorn :8000)
│   ├── alembic/             # Міграції схеми PostgreSQL 16 (14 таблиць у 3НФ)
│   ├── app/                 # Шари API, core (i18n/auth/exceptions), db, models, repositories, schemas, services
│   ├── scripts/             # Допоміжні утиліти (smoke_test.py, export_openapi.py, simulate_rack.py)
│   └── tests/               # Модульні та інтеграційні тести (20 тестів pytest на PostgreSQL)
├── firmware/                # IoT-клієнт ESP32-WROOM-32 + PCA9548A + 4x VL53L0X (1x4: A1–A4)
│   └── smartrack_node/      # Модульний Arduino-скетч (4-етапний DSP, LittleFS CRC32, BLE GATT, Serial CLI, NVS)
├── web/                     # Вебклієнт: React 18, TypeScript, Tailwind CSS, WebSocket, Recharts + Nginx :3000
├── mobile/                  # Мобільний клієнт Android (запланований наступний етап)
├── infra/                   # Конфігурації інфраструктури та ініціалізація сервісів
│   └── postgres/            # SQL-скрипти ініціалізації баз даних (smartrack, smartrack_test)
└── docs/                    # Централізована документація проєкту
    ├── api/                 # Специфікація REST API у форматі OpenAPI 3.1 (51 шлях в openapi.json)
    ├── diagrams/            # Архітектурні діаграми (PlantUML) та ER/БД-схеми (Draw.io)
    └── reports/             # Текстові версії звітів і Vision & Scope (UTF-8)
```

## Швидке розгортання однією командою (Docker Compose)

1. **Зібрати та запустити повний стек (`smartrack-postgres` + `smartrack-backend` + `smartrack-web`):**
   ```bash
   docker compose up -d --build
   docker compose ps
   ```
   Сервер автоматично застосовує міграції Alembic (`alembic upgrade head`), ініціалізує чисту конфігурацію стелажа **1×4 (`A1–A4`)** без дублювання вже відкаліброваних значень, відкриває API на порту `8000` (Swagger UI: `http://127.0.0.1:8000/docs`) та вебклієнт *Control Room* на порту `3000` (`http://127.0.0.1:3000`).

2. **Перевірити розгортання димовим тестом (через Backend та Nginx-проксі):**
   ```bash
   python backend/scripts/smoke_test.py --base-url http://127.0.0.1:3000
   ```

## Локальний запуск для розробки та тестування (`backend/`)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pytest -v
```

## Прошивка та підключення IoT-стенду ESP32 (`firmware/`)

Детальні інструкції щодо підключення `ESP32-WROOM-32 + PCA9548A + 4×VL53L0X`, налаштування Arduino IDE (`No OTA 2MB APP / 2MB SPIFFS`), команд `Serial CLI` (`115200 baud`) і характеристик `BLE GATT` наведено у `firmware/README.md`.

## Етапи виконання проєкту

- **ЛР №1 (Vision & Scope):** сформовано вимоги, 5-рівневу архітектуру, правила `DISC_01`–`DISC_07` та модель станів (`docs/reports/arkpz-pzpi-24-2-karban-vadym-task1.txt`).
- **ЛР №2 (БД, ORM та REST/WebSocket API):** реалізовано базову схему PostgreSQL 16, репозиторії SQLAlchemy 2.0, REST/WebSocket API, i18n (`uk`/`en`, `мм`/`in`, UTC+локальний час), GDPR та Draw.io діаграми (`docs/reports/arkpz-pzpi-24-2-karban-vadym-task2.txt`).
- **ЛР №3 (Бізнес-логіка та адміністрування):** реалізовано рушій `DISC_01`–`DISC_07` із one-click діями, 3-рівневу AI-діагностику (Google Gemini + fallback), математичну аналітику (`OR`, `IBR`, `SVU`, $\sigma$, CSV з UTF-8 BOM), адміністрування користувачів, retention purge, SHA-256 бекапи/імпорт та X.509-сертифікати (`docs/reports/arkpz-pzpi-24-2-karban-vadym-task3.txt`).
- **ЛР №4 (IoT-клієнт ESP32):** реалізовано модульну прошивку `v1.3.0` (4-етапний DSP, 25-точкове $\sigma$-калібрування, LittleFS CRC32 буфер, NVS, BLE GATT з 6-значним PIN, Serial CLI), адаптацію бекенду під реальний стелаж `1×4` (`GET /telemetry/config`, `POST /telemetry/calibration`) та наскрізну перевірку на реальному обладнанні (`docs/reports/arkpz-pzpi-24-2-karban-vadym-task4.txt`).
- **ЛР №5 (Розгортання та демонстрація):** контейнеризовано серверну частину (`backend/Dockerfile`, `docker-compose.yml`), розроблено `smoke_test.py` та UML-діаграму розгортання (`docs/diagrams/uml_deployment_lab5.puml`, `docs/reports/arkpz-pzpi-24-2-karban-vadym-task5.txt`).
