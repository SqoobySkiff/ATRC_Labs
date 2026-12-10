# SmartRack IoT Firmware (`firmware/smartrack_node/`)

Програмне забезпечення IoT-клієнта **SmartRack** для мікроконтролера **ESP32-WROOM-32** із 4 лазерними ToF-датчиками **VL53L0X**, підключеними через I2C-мультиплексор **PCA9548A** для стелажа конфігурації **1×4 (`A1–A4`)**.

## Апаратна схема стенду 1×4

| Вузол | Параметр / Адреса / Піни | Призначення |
| :--- | :--- | :--- |
| ESP32-WROOM-32 | GPIO `21` (SDA), GPIO `22` (SCL), `100 кГц` | Шина I2C до мультиплексора |
| PCA9548A | `0x70` (`A0=A1=A2=GND`) | 8-канальний I2C-мультиплексор |
| VL53L0X #1..#4 | `0x29` на каналах `CH0`, `CH1`, `CH2`, `CH3` | Комірки `A1`, `A2`, `A3`, `A4` |

## Встановлення та прошивка в Arduino IDE

1. Встановіть підтримку плати **ESP32 by Espressif Systems** (Boards Manager).
2. Встановіть у **Library Manager** лише дві бібліотеки:
   - **`Adafruit_VL53L0X`**
   - **`ArduinoJson`** (версія 7.x або 6.x)
   *(Решта бібліотек — `Wire`, `WiFi`, `HTTPClient`, `Preferences`, `LittleFS`, `BLEDevice` — вбудовані в ядро ESP32.)*
3. Відкрийте `firmware/smartrack_node/smartrack_node.ino`.
4. **Обов'язково** оберіть у меню:
   - **Tools → Partition Scheme → `No OTA (2MB APP / 2MB SPIFFS)`** *(або `Minimal SPIFFS (1.9MB APP with OTA/190KB SPIFFS)` — стандартна схема 1.2 МБ замала для одночасної роботи Wi-Fi + BLE + HTTPS/HTTPClient)*.
   - За бажанням скопіюйте `local_secrets.h.example` у `local_secrets.h` (цей файл у `.gitignore`) та впишіть SSID/пароль Wi-Fi і IP сервера.
5. Завантажте прошивку та відкрийте **Serial Monitor (`115200 baud`, Newline)**.

## Бізнес-логіка (4-етапна DSP + офлайн-стійкість)

1. **Медіанний фільтр ($W=5$)** — прибирає імпульсні оптичні викиди VL53L0X.
2. **Експоненціальне ковзне середнє (EMA, $\alpha=0.3$)** — згладжує високочастотний шум.
3. **Тригер Шмітта з гістерезисом** — пороги $T_{\text{enter}} = B - \theta_{\Delta}$ та $T_{\text{exit}} = \min(B, B - \theta_{\Delta} + \theta_{\text{hyst}})$.
4. **Таймер стабілізації (Debounce, $3000\text{ мс}$)** — захист від проносу руки або короткочасного перекриття.
5. **Офлайн кільцевий буфер (`LittleFS`)** — файли `/ringbuf.bin` і `/ringmeta.bin` до **1000 записів** із контрольною сумою **IEEE 802.3 CRC32** та пакетною синхронізацією в `POST /api/v1/telemetry/batch`.

## Консоль налаштування (Serial CLI, `115200 baud`)

- `help` — довідка команд
- `status` — стан Wi-Fi, UTC, BLE, LittleFS, датчиків і порогів комірок
- `scan` — сканування I2C-каналів `CH0..CH7` на PCA9548A
- `wifi <ssid> <password>` — зберегти Wi-Fi у NVS, підключитись та підтягнути конфігурацію сервера
- `server <url>` — встановити URL сервера (наприклад `http://192.168.0.190:8000`)
- `rack <code > <token>` — змінити ідентифікатор стелажа та `X-Device-Token`
- `pin <6_digits>` — змінити PIN-код BLE GATT (типово `240201`)
- `map <A1..A4> <0..7>` — переназначити канал PCA9548A для комірки
- `set <A1..A4> <base> <delta> <hyst> <deb_ms>` — вручну задати параметри комірки
- `calibrate <A1..A4|all>` — 25-точкове $\sigma$-калібрування нуля порожньої комірки та синхронізація із сервером
- `sync` — підтягнути параметри комірок і UTC-час з `GET /api/v1/telemetry/config`
- `flush` — примусово вивантажити офлайн-буфер у `POST /api/v1/telemetry/batch`
- `offline <on|off>` — імітувати втрату мережі для тесту LittleFS-буфера
- `stream <on|off>` — увімкнути/вимкнути щосекундний вивід вимірів у Serial
- `factory-reset` / `reboot` — скидання NVS + буфера або перезавантаження ESP32

## BLE GATT-сервіс калібрування (`0000a000-0000-1000-8000-00805f9b34fb`)

| UUID | Характеристика | Права | Призначення |
| :--- | :--- | :--- | :--- |
| `0xA001` | Auth PIN | R/W/Notify | Запис 6-значного PIN (типово `240201`) → `{"auth":"AUTHORIZED"}` |
| `0xA002` | Cell Select | R/W | Вибір комірки `A1..A4` або індексу `0..3` |
| `0xA003` | Live Telemetry | R/Notify | Потік ~10 Гц: `raw`, `filtered`, `sigma`, `height`, `state` |
| `0xA004` | Cell Params | R/W | JSON порогів комірки (`baseline_mm`, `threshold_delta_mm`, `hysteresis_mm`, `debounce_ms`) |
| `0xA005` | Calib Command | R/W/Notify | Команди `ZERO` (`0x01`), `COMMIT` (`0x02`), `ZERO_ALL` (`0x03`) |
| `0xA006` | Net Config | R/W | JSON оновлення `wifi_ssid`, `wifi_pass`, `server_url`, `rack_code`, `device_token` |
