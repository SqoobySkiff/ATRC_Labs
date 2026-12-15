#ifndef SMARTRACK_NET_CLIENT_H
#define SMARTRACK_NET_CLIENT_H

#include "app_types.h"
#include "config_store.h"
#include "ring_buffer.h"

class NetClient {
 public:
  void begin(const DeviceConfig& cfg);
  void loopMaintain(const DeviceConfig& cfg, uint32_t nowMs);
  bool reconnectWifi(const DeviceConfig& cfg);

  bool syncTimeNtp();
  bool syncTimeFromIso(const char* isoUtc);
  bool isTimeSynced() const;
  bool getCurrentEpoch(uint32_t& outSec, uint16_t& outMs, uint8_t cellIndex);
  static void formatIso8601Utc(uint32_t epochSec, uint16_t epochMs, char* outBuf, size_t outSize);

  void setSimulatedOffline(bool offline);
  bool isSimulatedOffline() const;
  bool isWifiConnected() const;
  bool isOnline() const;

  bool checkHealth(const DeviceConfig& cfg);
  bool pullServerConfig(DeviceConfig& cfg, ConfigStore& store);
  bool pushCalibration(const DeviceConfig& cfg, uint8_t cellIndex, const char* source);
  bool sendStream(
      const DeviceConfig& cfg,
      uint8_t cellIndex,
      const DspOutput& dsp,
      uint32_t epochSec,
      uint16_t epochMs
  );
  size_t flushBatch(const DeviceConfig& cfg, OfflineRingBuffer& ringBuffer);
  bool pollRemoteCommand(const DeviceConfig& cfg, RemoteCommand& outCmd);
  bool reportCommandFailure(
      const DeviceConfig& cfg,
      const char* jobId,
      const char* cellCode,
      const char* reason
  );
  void getMacAddress(char* outBuf, size_t outSize) const;

 private:
  static int64_t daysFromCivil(int64_t y, unsigned m, unsigned d);
  bool setSystemEpochUtc(uint32_t epochSec, uint32_t usec);

  bool simulatedOffline_ = false;
  bool timeSynced_ = false;
  uint32_t lastReconnectAttemptMs_ = 0;
  uint32_t reconnectBackoffMs_ = 5000UL;
  uint32_t lastCellSec_[SMARTRACK_CELL_COUNT] = {0};
  uint16_t lastCellMs_[SMARTRACK_CELL_COUNT] = {0};
  uint32_t fallbackBaseEpochSec_ = 1796000000UL;
  uint32_t fallbackBaseMillis_ = 0;
};

#endif
