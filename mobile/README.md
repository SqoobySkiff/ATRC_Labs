# SmartRack Mobile Client (`mobile/`)

Мобільний Android-застосунок для користувачів та інженерів обслуговування (запланований на 2-й семестр).

## Плановий стек та відповідальність
- **Стек:** Kotlin, Jetpack Compose, CameraX, Google ML Kit Barcode Scanning, Android BLE (`BluetoothGatt`).
- **Функціональність:** сканування QR-кодів комірок (`GET /api/v1/cells/by-qr/{qrToken}`), підтвердження розміщення/вилучення предметів (`POST /api/v1/placements/confirm`), польове BLE-калібрування датчиків (`POST /api/v1/cells/{id}/calibration`).
