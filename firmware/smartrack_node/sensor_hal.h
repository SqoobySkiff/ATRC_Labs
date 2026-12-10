#ifndef SMARTRACK_SENSOR_HAL_H
#define SMARTRACK_SENSOR_HAL_H

#include <Adafruit_VL53L0X.h>
#include <Stream.h>
#include "app_types.h"

class SensorHal {
 public:
  bool begin(const DeviceConfig& cfg);
  bool reinitCell(uint8_t cellIndex, uint8_t muxChannel);
  SensorSample readCell(uint8_t cellIndex, uint8_t muxChannel);
  bool isOnline(uint8_t cellIndex) const;
  bool isMuxPresent() const;
  void scanMuxBus(Stream& out);

 private:
  void selectChannel(uint8_t ch);
  void disableAll();
  bool i2cPing(uint8_t addr);

  Adafruit_VL53L0X sensors_[SMARTRACK_CELL_COUNT];
  bool online_[SMARTRACK_CELL_COUNT] = {false};
  uint8_t errorStreak_[SMARTRACK_CELL_COUNT] = {0};
  bool muxPresent_ = false;
};

#endif
