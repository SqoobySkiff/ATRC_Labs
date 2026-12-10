#include "ble_calibration.h"

#include <BLE2902.h>
#include <BLEDevice.h>
#include <BLEUtils.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "json_compat.h"

class ServerCallbacksImpl : public BLEServerCallbacks {
 public:
  explicit ServerCallbacksImpl(BleCalibrationServer* owner) : owner_(owner) {}
  void onConnect(BLEServer* server) override {
    (void)server;
    owner_->handleConnect();
  }
  void onDisconnect(BLEServer* server) override {
    (void)server;
    owner_->handleDisconnect();
  }

 private:
  BleCalibrationServer* owner_;
};

class AuthCharCallbacks : public BLECharacteristicCallbacks {
 public:
  explicit AuthCharCallbacks(BleCalibrationServer* owner) : owner_(owner) {}
  void onWrite(BLECharacteristic* pChar) override {
    auto raw = pChar->getValue();
    owner_->handleAuthWrite(reinterpret_cast<const uint8_t*>(raw.c_str()), raw.length());
  }

 private:
  BleCalibrationServer* owner_;
};

class CellSelectCallbacks : public BLECharacteristicCallbacks {
 public:
  explicit CellSelectCallbacks(BleCalibrationServer* owner) : owner_(owner) {}
  void onWrite(BLECharacteristic* pChar) override {
    auto raw = pChar->getValue();
    owner_->handleCellSelectWrite(reinterpret_cast<const uint8_t*>(raw.c_str()), raw.length());
  }

 private:
  BleCalibrationServer* owner_;
};

class CellParamsCallbacks : public BLECharacteristicCallbacks {
 public:
  explicit CellParamsCallbacks(BleCalibrationServer* owner) : owner_(owner) {}
  void onWrite(BLECharacteristic* pChar) override {
    auto raw = pChar->getValue();
    owner_->handleCellParamsWrite(reinterpret_cast<const uint8_t*>(raw.c_str()), raw.length());
  }

 private:
  BleCalibrationServer* owner_;
};

class CalibCmdCallbacks : public BLECharacteristicCallbacks {
 public:
  explicit CalibCmdCallbacks(BleCalibrationServer* owner) : owner_(owner) {}
  void onWrite(BLECharacteristic* pChar) override {
    auto raw = pChar->getValue();
    owner_->handleCalibCmdWrite(reinterpret_cast<const uint8_t*>(raw.c_str()), raw.length());
  }

 private:
  BleCalibrationServer* owner_;
};

class NetConfigCallbacks : public BLECharacteristicCallbacks {
 public:
  explicit NetConfigCallbacks(BleCalibrationServer* owner) : owner_(owner) {}
  void onWrite(BLECharacteristic* pChar) override {
    auto raw = pChar->getValue();
    owner_->handleNetConfigWrite(reinterpret_cast<const uint8_t*>(raw.c_str()), raw.length());
  }

 private:
  BleCalibrationServer* owner_;
};

void BleCalibrationServer::begin(const DeviceConfig* cfg) {
  cfg_ = cfg;
  char devName[48];
  snprintf(devName, sizeof(devName), "SmartRack-%s", cfg != nullptr ? cfg->rackCode : "node");

  BLEDevice::init(devName);
  server_ = BLEDevice::createServer();
  server_->setCallbacks(new ServerCallbacksImpl(this));

  BLEService* service = server_->createService(BLEUUID(BLE_SERVICE_UUID), 24);

  authChar_ = service->createCharacteristic(
      BLE_AUTH_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_NOTIFY
  );
  authChar_->addDescriptor(new BLE2902());
  authChar_->setCallbacks(new AuthCharCallbacks(this));

  cellSelectChar_ = service->createCharacteristic(
      BLE_CELL_SELECT_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE
  );
  cellSelectChar_->setCallbacks(new CellSelectCallbacks(this));
  if (cfg_ != nullptr) {
    cellSelectChar_->setValue(cfg_->cells[selectedCell_].cellCode);
  }

  liveTelemetryChar_ = service->createCharacteristic(
      BLE_LIVE_TELEMETRY_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY
  );
  liveTelemetryChar_->addDescriptor(new BLE2902());

  cellParamsChar_ = service->createCharacteristic(
      BLE_CELL_PARAMS_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE
  );
  cellParamsChar_->setCallbacks(new CellParamsCallbacks(this));

  calibCmdChar_ = service->createCharacteristic(
      BLE_CALIB_CMD_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE | BLECharacteristic::PROPERTY_NOTIFY
  );
  calibCmdChar_->addDescriptor(new BLE2902());
  calibCmdChar_->setCallbacks(new CalibCmdCallbacks(this));

  netConfigChar_ = service->createCharacteristic(
      BLE_NET_CONFIG_CHAR_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_WRITE
  );
  netConfigChar_->setCallbacks(new NetConfigCallbacks(this));

  publishAuthState("LOCKED");
  if (cfg_ != nullptr) {
    syncCellParamsCharacteristic(cfg_->cells[selectedCell_]);
    syncNetConfigCharacteristic();
  }
  publishCommandStatus("{\"status\":\"READY\"}");

  service->start();
  BLEAdvertising* advertising = BLEDevice::getAdvertising();
  advertising->addServiceUUID(BLE_SERVICE_UUID);
  advertising->setScanResponse(true);
  BLEDevice::startAdvertising();
}

void BleCalibrationServer::handleConnect() {
  connected_ = true;
  authorized_ = false;
  publishAuthState("LOCKED");
}

void BleCalibrationServer::handleDisconnect() {
  connected_ = false;
  authorized_ = false;
  publishAuthState("LOCKED");
  BLEDevice::startAdvertising();
}

void BleCalibrationServer::publishAuthState(const char* statusStr) {
  if (authChar_ == nullptr) {
    return;
  }
  char jsonBuf[64];
  snprintf(jsonBuf, sizeof(jsonBuf), "{\"auth\":\"%s\"}", statusStr);
  authChar_->setValue(jsonBuf);
  if (connected_) {
    authChar_->notify();
  }
}

void BleCalibrationServer::handleAuthWrite(const uint8_t* data, size_t len) {
  if (cfg_ == nullptr || data == nullptr || len == 0) {
    return;
  }
  char buf[32];
  size_t copyLen = len < (sizeof(buf) - 1) ? len : (sizeof(buf) - 1);
  memcpy(buf, data, copyLen);
  buf[copyLen] = '\0';

  uint32_t candidatePin = strtoul(buf, nullptr, 10);
  if (candidatePin == 0 && len == 4) {
    memcpy(&candidatePin, data, 4);
  }
  if (candidatePin == cfg_->blePin) {
    authorized_ = true;
    publishAuthState("AUTHORIZED");
  } else {
    authorized_ = false;
    publishAuthState("DENIED");
  }
}

void BleCalibrationServer::handleCellSelectWrite(const uint8_t* data, size_t len) {
  if (cfg_ == nullptr || data == nullptr || len == 0) {
    return;
  }
  int8_t nextIdx = -1;
  if (len == 1 && data[0] < SMARTRACK_CELL_COUNT) {
    nextIdx = static_cast<int8_t>(data[0]);
  } else {
    char codeBuf[12];
    size_t copyLen = len < (sizeof(codeBuf) - 1) ? len : (sizeof(codeBuf) - 1);
    memcpy(codeBuf, data, copyLen);
    codeBuf[copyLen] = '\0';
    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      if (strcasecmp(cfg_->cells[i].cellCode, codeBuf) == 0) {
        nextIdx = static_cast<int8_t>(i);
        break;
      }
    }
    if (nextIdx < 0 && codeBuf[0] >= '0' && codeBuf[0] <= '3' && codeBuf[1] == '\0') {
      nextIdx = static_cast<int8_t>(codeBuf[0] - '0');
    }
  }
  if (nextIdx >= 0 && nextIdx < SMARTRACK_CELL_COUNT) {
    selectedCell_ = static_cast<uint8_t>(nextIdx);
    cellSelectChar_->setValue(cfg_->cells[selectedCell_].cellCode);
    syncCellParamsCharacteristic(cfg_->cells[selectedCell_]);
  }
}

void BleCalibrationServer::handleCellParamsWrite(const uint8_t* data, size_t len) {
  if (!authorized_ || cfg_ == nullptr || data == nullptr || len == 0) {
    publishCommandStatus("{\"error\":\"UNAUTHORIZED\"}");
    return;
  }
  String raw;
  raw.concat(reinterpret_cast<const char*>(data), len);
  SMARTRACK_JSON_DOC(doc, 512);
  if (deserializeJson(doc, raw) != DeserializationError::Ok) {
    publishCommandStatus("{\"error\":\"INVALID_JSON\"}");
    return;
  }

  BleCommand cmd{};
  cmd.action = PendingBleAction::UPDATE_CELL_PARAMS;
  cmd.cellIndex = selectedCell_;
  const CellConfig& cur = cfg_->cells[selectedCell_];
  cmd.baselineMm = doc["baseline_mm"] | cur.baselineMm;
  cmd.thresholdDeltaMm = doc["threshold_delta_mm"] | cur.thresholdDeltaMm;
  cmd.hysteresisMm = doc["hysteresis_mm"] | cur.hysteresisMm;
  cmd.debounceMs = doc["debounce_ms"] | cur.debounceMs;
  enqueueCommand(cmd);
}

void BleCalibrationServer::handleCalibCmdWrite(const uint8_t* data, size_t len) {
  if (!authorized_ || data == nullptr || len == 0) {
    publishCommandStatus("{\"error\":\"UNAUTHORIZED\"}");
    return;
  }
  char textCmd[24];
  size_t copyLen = len < (sizeof(textCmd) - 1) ? len : (sizeof(textCmd) - 1);
  memcpy(textCmd, data, copyLen);
  textCmd[copyLen] = '\0';

  BleCommand cmd{};
  cmd.cellIndex = selectedCell_;
  if ((len == 1 && data[0] == 0x01) || strcasecmp(textCmd, "ZERO") == 0) {
    cmd.action = PendingBleAction::CALIBRATE_ZERO;
  } else if ((len == 1 && data[0] == 0x02) || strcasecmp(textCmd, "COMMIT") == 0) {
    cmd.action = PendingBleAction::COMMIT_TO_SERVER;
  } else if ((len == 1 && data[0] == 0x03) || strcasecmp(textCmd, "ZERO_ALL") == 0) {
    cmd.action = PendingBleAction::CALIBRATE_ALL;
  } else {
    publishCommandStatus("{\"error\":\"UNKNOWN_CMD\"}");
    return;
  }
  enqueueCommand(cmd);
}

void BleCalibrationServer::handleNetConfigWrite(const uint8_t* data, size_t len) {
  if (!authorized_ || cfg_ == nullptr || data == nullptr || len == 0) {
    publishCommandStatus("{\"error\":\"UNAUTHORIZED\"}");
    return;
  }
  String raw;
  raw.concat(reinterpret_cast<const char*>(data), len);
  SMARTRACK_JSON_DOC(doc, 768);
  if (deserializeJson(doc, raw) != DeserializationError::Ok) {
    publishCommandStatus("{\"error\":\"INVALID_JSON\"}");
    return;
  }

  BleCommand cmd{};
  cmd.action = PendingBleAction::UPDATE_NET_CONFIG;
  strlcpy(cmd.wifiSsid, doc["wifi_ssid"] | cfg_->wifiSsid, sizeof(cmd.wifiSsid));
  strlcpy(cmd.wifiPass, doc["wifi_pass"] | cfg_->wifiPass, sizeof(cmd.wifiPass));
  strlcpy(cmd.serverUrl, doc["server_url"] | cfg_->serverUrl, sizeof(cmd.serverUrl));
  strlcpy(cmd.rackCode, doc["rack_code"] | cfg_->rackCode, sizeof(cmd.rackCode));
  strlcpy(cmd.deviceToken, doc["device_token"] | cfg_->deviceToken, sizeof(cmd.deviceToken));
  enqueueCommand(cmd);
}

void BleCalibrationServer::enqueueCommand(const BleCommand& cmd) {
  taskENTER_CRITICAL(&cmdMux_);
  pendingCmd_ = cmd;
  hasPending_ = true;
  taskEXIT_CRITICAL(&cmdMux_);
}

bool BleCalibrationServer::hasPendingCommand() {
  bool flag = false;
  taskENTER_CRITICAL(&cmdMux_);
  flag = hasPending_;
  taskEXIT_CRITICAL(&cmdMux_);
  return flag;
}

bool BleCalibrationServer::popCommand(BleCommand& outCmd) {
  bool popped = false;
  taskENTER_CRITICAL(&cmdMux_);
  if (hasPending_) {
    outCmd = pendingCmd_;
    hasPending_ = false;
    popped = true;
  }
  taskEXIT_CRITICAL(&cmdMux_);
  return popped;
}

void BleCalibrationServer::updateLiveTelemetry(
    uint8_t cellIndex,
    const CellConfig& cellCfg,
    const DspOutput& dsp
) {
  if (liveTelemetryChar_ == nullptr || cellIndex != selectedCell_) {
    return;
  }
  char jsonBuf[192];
  snprintf(
      jsonBuf,
      sizeof(jsonBuf),
      "{\"cell\":\"%s\",\"raw\":%u,\"filtered\":%u,\"sigma\":%.2f,\"height\":%u,\"state\":\"%s\"}",
      cellCfg.cellCode,
      static_cast<unsigned>(dsp.rawMm),
      static_cast<unsigned>(dsp.filteredMm),
      static_cast<double>(dsp.sigmaMm),
      static_cast<unsigned>(dsp.estimatedHeightMm),
      cellStateToString(dsp.state)
  );
  liveTelemetryChar_->setValue(jsonBuf);
  if (connected_) {
    liveTelemetryChar_->notify();
  }
}

void BleCalibrationServer::publishCommandStatus(const char* statusJson) {
  if (calibCmdChar_ == nullptr || statusJson == nullptr) {
    return;
  }
  calibCmdChar_->setValue(statusJson);
  if (connected_) {
    calibCmdChar_->notify();
  }
}

void BleCalibrationServer::syncCellParamsCharacteristic(const CellConfig& cellCfg) {
  if (cellParamsChar_ == nullptr) {
    return;
  }
  char jsonBuf[160];
  snprintf(
      jsonBuf,
      sizeof(jsonBuf),
      "{\"cell\":\"%s\",\"ch\":%u,\"baseline_mm\":%u,\"delta_mm\":%u,\"hyst_mm\":%u,\"debounce_ms\":%lu}",
      cellCfg.cellCode,
      static_cast<unsigned>(cellCfg.muxChannel),
      static_cast<unsigned>(cellCfg.baselineMm),
      static_cast<unsigned>(cellCfg.thresholdDeltaMm),
      static_cast<unsigned>(cellCfg.hysteresisMm),
      static_cast<unsigned long>(cellCfg.debounceMs)
  );
  cellParamsChar_->setValue(jsonBuf);
}

void BleCalibrationServer::syncNetConfigCharacteristic() {
  if (netConfigChar_ == nullptr || cfg_ == nullptr) {
    return;
  }
  char jsonBuf[256];
  snprintf(
      jsonBuf,
      sizeof(jsonBuf),
      "{\"wifi_ssid\":\"%s\",\"server_url\":\"%s\",\"rack_code\":\"%s\"}",
      cfg_->wifiSsid,
      cfg_->serverUrl,
      cfg_->rackCode
  );
  netConfigChar_->setValue(jsonBuf);
}

bool BleCalibrationServer::isClientConnected() const {
  return connected_;
}

bool BleCalibrationServer::isAuthorized() const {
  return authorized_;
}

uint8_t BleCalibrationServer::getSelectedCellIndex() const {
  return selectedCell_;
}
