#ifndef SMARTRACK_APP_TYPES_H
#define SMARTRACK_APP_TYPES_H

#include <Arduino.h>
#include <stddef.h>
#include <stdint.h>

#define SMARTRACK_SDA_PIN 21
#define SMARTRACK_SCL_PIN 22
#define SMARTRACK_I2C_FREQ_HZ 100000UL
#define SMARTRACK_MUX_ADDR 0x70
#define SMARTRACK_VL53L0X_ADDR 0x29

#define SMARTRACK_CELL_COUNT 4
#define SMARTRACK_MEDIAN_WINDOW 5
#define SMARTRACK_SIGMA_WINDOW 25
#define SMARTRACK_CALIB_SAMPLES 25
#define SMARTRACK_CALIB_MIN_VALID 15
#define SMARTRACK_CALIB_MAX_SIGMA_MM 15.0f

#define SMARTRACK_RING_CAPACITY 1000
#define SMARTRACK_BATCH_CHUNK 25
#define SMARTRACK_FIRMWARE_VERSION "1.4.1"

#define BLE_SERVICE_UUID "0000a000-0000-1000-8000-00805f9b34fb"
#define BLE_AUTH_CHAR_UUID "0000a001-0000-1000-8000-00805f9b34fb"
#define BLE_CELL_SELECT_CHAR_UUID "0000a002-0000-1000-8000-00805f9b34fb"
#define BLE_LIVE_TELEMETRY_CHAR_UUID "0000a003-0000-1000-8000-00805f9b34fb"
#define BLE_CELL_PARAMS_CHAR_UUID "0000a004-0000-1000-8000-00805f9b34fb"
#define BLE_CALIB_CMD_CHAR_UUID "0000a005-0000-1000-8000-00805f9b34fb"
#define BLE_NET_CONFIG_CHAR_UUID "0000a006-0000-1000-8000-00805f9b34fb"

enum class CellState : uint8_t {
  EMPTY = 0,
  OCCUPIED = 1,
  CALIBRATING = 2,
  SENSOR_ERROR = 3
};

inline const char* cellStateToString(CellState state) {
  switch (state) {
    case CellState::EMPTY:
      return "EMPTY";
    case CellState::OCCUPIED:
      return "OCCUPIED";
    case CellState::CALIBRATING:
      return "CALIBRATING";
    case CellState::SENSOR_ERROR:
    default:
      return "SENSOR_ERROR";
  }
}

struct CellConfig {
  char cellCode[8];
  uint8_t muxChannel;
  uint16_t baselineMm;
  uint16_t thresholdDeltaMm;
  uint16_t hysteresisMm;
  uint32_t debounceMs;
  float lastSigmaMm;
};

struct DeviceConfig {
  uint32_t version;
  char wifiSsid[64];
  char wifiPass[64];
  char serverUrl[128];
  char rackCode[64];
  char deviceToken[96];
  uint32_t blePin;
  uint32_t sampleIntervalMs;
  uint32_t heartbeatIntervalMs;
  float emaAlpha;
  CellConfig cells[SMARTRACK_CELL_COUNT];
};

struct SensorSample {
  bool valid;
  uint16_t rawMm;
  uint8_t rangeStatus;
  float signalQuality;
};

struct DspOutput {
  bool valid;
  bool sensorError;
  bool stateChanged;
  bool isSettling;
  CellState prevState;
  CellState state;
  uint16_t rawMm;
  uint16_t medianMm;
  uint16_t filteredMm;
  uint16_t prevDistanceMm;
  uint16_t estimatedHeightMm;
  uint32_t stabilizationMs;
  float sigmaMm;
  float signalQuality;
};

enum class RecordType : uint8_t {
  READING = 1,
  TRANSITION = 2
};

struct __attribute__((packed)) BufferedRecord {
  uint32_t magic;
  uint8_t type;
  uint8_t cellIndex;
  uint8_t fromState;
  uint8_t toState;
  uint32_t epochSec;
  uint16_t epochMs;
  uint16_t distanceMm;
  uint16_t secondaryMm;
  uint16_t baselineMm;
  uint32_t stabilizationMs;
  uint16_t qualityScaled;
  uint16_t reserved;
  uint32_t crc32;
};

enum class PendingBleAction : uint8_t {
  NONE = 0,
  UPDATE_CELL_PARAMS = 1,
  CALIBRATE_ZERO = 2,
  COMMIT_TO_SERVER = 3,
  CALIBRATE_ALL = 4,
  UPDATE_NET_CONFIG = 5
};

struct BleCommand {
  PendingBleAction action;
  uint8_t cellIndex;
  uint16_t baselineMm;
  uint16_t thresholdDeltaMm;
  uint16_t hysteresisMm;
  uint32_t debounceMs;
  char wifiSsid[64];
  char wifiPass[64];
  char serverUrl[128];
  char rackCode[64];
  char deviceToken[96];
};

struct RemoteCommand {
  bool hasCommand;
  char jobId[48];
  char action[24];
  char cells[SMARTRACK_CELL_COUNT][8];
  uint8_t cellCount;
};

#endif
