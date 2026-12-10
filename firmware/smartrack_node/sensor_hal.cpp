#include "sensor_hal.h"

#include <Wire.h>

void SensorHal::selectChannel(uint8_t ch) {
  Wire.beginTransmission(SMARTRACK_MUX_ADDR);
  Wire.write(ch < 8 ? static_cast<uint8_t>(1U << ch) : 0);
  Wire.endTransmission();
}

void SensorHal::disableAll() {
  Wire.beginTransmission(SMARTRACK_MUX_ADDR);
  Wire.write(0);
  Wire.endTransmission();
}

bool SensorHal::i2cPing(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

bool SensorHal::begin(const DeviceConfig& cfg) {
  Wire.begin(SMARTRACK_SDA_PIN, SMARTRACK_SCL_PIN);
  Wire.setClock(SMARTRACK_I2C_FREQ_HZ);
  muxPresent_ = i2cPing(SMARTRACK_MUX_ADDR);
  if (!muxPresent_) {
    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      online_[i] = false;
      errorStreak_[i] = 0;
    }
    return false;
  }

  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    reinitCell(i, cfg.cells[i].muxChannel);
  }
  disableAll();
  return true;
}

bool SensorHal::reinitCell(uint8_t cellIndex, uint8_t muxChannel) {
  if (cellIndex >= SMARTRACK_CELL_COUNT || muxChannel >= 8) {
    return false;
  }
  if (!i2cPing(SMARTRACK_MUX_ADDR)) {
    muxPresent_ = false;
    online_[cellIndex] = false;
    return false;
  }
  muxPresent_ = true;
  selectChannel(muxChannel);
  delay(5);

  if (!i2cPing(SMARTRACK_VL53L0X_ADDR)) {
    online_[cellIndex] = false;
    return false;
  }

  if (sensors_[cellIndex].begin(SMARTRACK_VL53L0X_ADDR, false, &Wire)) {
    online_[cellIndex] = true;
    errorStreak_[cellIndex] = 0;
    return true;
  }

  online_[cellIndex] = false;
  return false;
}

SensorSample SensorHal::readCell(uint8_t cellIndex, uint8_t muxChannel) {
  SensorSample sample{false, 0, 4, 0.0f};
  if (cellIndex >= SMARTRACK_CELL_COUNT || muxChannel >= 8) {
    return sample;
  }

  if (!online_[cellIndex]) {
    if (!reinitCell(cellIndex, muxChannel)) {
      return sample;
    }
  }

  selectChannel(muxChannel);
  VL53L0X_RangingMeasurementData_t m;
  sensors_[cellIndex].rangingTest(&m, false);

  sample.rangeStatus = m.RangeStatus;
  sample.rawMm = m.RangeMilliMeter;

  bool inRange = (m.RangeStatus != 4) && (m.RangeMilliMeter >= 20) && (m.RangeMilliMeter <= 2000);
  if (!inRange) {
    errorStreak_[cellIndex]++;
    if (errorStreak_[cellIndex] >= 5) {
      errorStreak_[cellIndex] = 0;
      reinitCell(cellIndex, muxChannel);
    }
    return sample;
  }

  errorStreak_[cellIndex] = 0;
  sample.valid = true;
  if (m.RangeStatus == 0) {
    sample.signalQuality = 0.98f;
  } else if (m.RangeStatus == 1 || m.RangeStatus == 2) {
    sample.signalQuality = 0.85f;
  } else {
    sample.signalQuality = 0.65f;
  }
  return sample;
}

bool SensorHal::isOnline(uint8_t cellIndex) const {
  if (cellIndex >= SMARTRACK_CELL_COUNT) {
    return false;
  }
  return online_[cellIndex];
}

bool SensorHal::isMuxPresent() const {
  return muxPresent_;
}

void SensorHal::scanMuxBus(Stream& out) {
  if (!i2cPing(SMARTRACK_MUX_ADDR)) {
    muxPresent_ = false;
    out.println("PCA9548A (0x70) NOT FOUND");
    return;
  }
  muxPresent_ = true;
  out.println("PCA9548A (0x70) OK:");
  for (uint8_t ch = 0; ch < 8; ch++) {
    selectChannel(ch);
    delay(4);
    out.printf("  CH%u: ", ch);
    bool any = false;
    for (uint8_t addr = 1; addr < 127; addr++) {
      if (addr == SMARTRACK_MUX_ADDR) {
        continue;
      }
      if (i2cPing(addr)) {
        out.printf("0x%02X ", addr);
        any = true;
      }
    }
    if (!any) {
      out.print("empty");
    }
    out.println();
  }
  disableAll();
}
