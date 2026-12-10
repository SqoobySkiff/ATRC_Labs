#ifndef SMARTRACK_SERIAL_CLI_H
#define SMARTRACK_SERIAL_CLI_H

#include <Stream.h>
#include "app_types.h"
#include "ble_calibration.h"
#include "config_store.h"
#include "dsp_pipeline.h"
#include "net_client.h"
#include "ring_buffer.h"
#include "sensor_hal.h"

typedef bool (*CalibrateCellCallback)(uint8_t cellIndex, const char* source, Stream& out);

class SerialCli {
 public:
  void poll(
      Stream& io,
      DeviceConfig& cfg,
      ConfigStore& store,
      SensorHal& hal,
      CellDspPipeline dsp[SMARTRACK_CELL_COUNT],
      OfflineRingBuffer& ringBuf,
      NetClient& net,
      BleCalibrationServer& ble,
      bool& livePrintEnabled,
      CalibrateCellCallback calibrateCb
  );
  void printHelp(Stream& out) const;
  void printStatus(
      Stream& out,
      const DeviceConfig& cfg,
      const SensorHal& hal,
      const CellDspPipeline dsp[SMARTRACK_CELL_COUNT],
      const OfflineRingBuffer& ringBuf,
      const NetClient& net,
      const BleCalibrationServer& ble
  ) const;

 private:
  void executeLine(
      char* line,
      Stream& out,
      DeviceConfig& cfg,
      ConfigStore& store,
      SensorHal& hal,
      CellDspPipeline dsp[SMARTRACK_CELL_COUNT],
      OfflineRingBuffer& ringBuf,
      NetClient& net,
      BleCalibrationServer& ble,
      bool& livePrintEnabled,
      CalibrateCellCallback calibrateCb
  );

  char lineBuf_[256] = {0};
  size_t lineLen_ = 0;
};

#endif
