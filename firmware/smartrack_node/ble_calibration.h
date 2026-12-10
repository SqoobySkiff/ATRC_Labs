#ifndef SMARTRACK_BLE_CALIBRATION_H
#define SMARTRACK_BLE_CALIBRATION_H

#include <BLECharacteristic.h>
#include <BLEServer.h>
#include "app_types.h"

class BleCalibrationServer {
 public:
  void begin(const DeviceConfig* cfg);
  bool hasPendingCommand();
  bool popCommand(BleCommand& outCmd);
  void updateLiveTelemetry(uint8_t cellIndex, const CellConfig& cellCfg, const DspOutput& dsp);
  void publishCommandStatus(const char* statusJson);
  void syncCellParamsCharacteristic(const CellConfig& cellCfg);
  void syncNetConfigCharacteristic();
  bool isClientConnected() const;
  bool isAuthorized() const;
  uint8_t getSelectedCellIndex() const;

  void handleConnect();
  void handleDisconnect();
  void handleAuthWrite(const uint8_t* data, size_t len);
  void handleCellSelectWrite(const uint8_t* data, size_t len);
  void handleCellParamsWrite(const uint8_t* data, size_t len);
  void handleCalibCmdWrite(const uint8_t* data, size_t len);
  void handleNetConfigWrite(const uint8_t* data, size_t len);

 private:
  void enqueueCommand(const BleCommand& cmd);
  void publishAuthState(const char* statusStr);

  const DeviceConfig* cfg_ = nullptr;
  BLEServer* server_ = nullptr;
  BLECharacteristic* authChar_ = nullptr;
  BLECharacteristic* cellSelectChar_ = nullptr;
  BLECharacteristic* liveTelemetryChar_ = nullptr;
  BLECharacteristic* cellParamsChar_ = nullptr;
  BLECharacteristic* calibCmdChar_ = nullptr;
  BLECharacteristic* netConfigChar_ = nullptr;

  bool connected_ = false;
  bool authorized_ = false;
  uint8_t selectedCell_ = 0;

  portMUX_TYPE cmdMux_ = portMUX_INITIALIZER_UNLOCKED;
  BleCommand pendingCmd_{};
  bool hasPending_ = false;
};

#endif
