#include <Arduino.h>
#include <stdlib.h>

#include "app_types.h"
#include "ble_calibration.h"
#include "config_store.h"
#include "dsp_pipeline.h"
#include "net_client.h"
#include "ring_buffer.h"
#include "sensor_hal.h"
#include "serial_cli.h"

DeviceConfig gConfig;
ConfigStore gConfigStore;
SensorHal gSensorHal;
CellDspPipeline gDsp[SMARTRACK_CELL_COUNT];
OfflineRingBuffer gRingBuffer;
NetClient gNetClient;
BleCalibrationServer gBleServer;
SerialCli gSerialCli;

bool gLivePrintEnabled = true;
uint32_t gLastSampleMs = 0;
uint32_t gLastPrintMs = 0;
uint32_t gLastFlushMs = 0;
uint32_t gLastCmdPollMs = 0;
uint32_t gLastTimeSyncMs = 0;
uint32_t gLastHeartbeatMs[SMARTRACK_CELL_COUNT] = {0};
uint16_t gLastSentDistanceMm[SMARTRACK_CELL_COUNT] = {0};
bool gPrevSensorError[SMARTRACK_CELL_COUNT] = {false};

bool runZeroCalibration(uint8_t cellIndex, const char* source, Stream& out) {
  if (cellIndex >= SMARTRACK_CELL_COUNT) {
    return false;
  }
  CellConfig& cell = gConfig.cells[cellIndex];
  if (!gSensorHal.isOnline(cellIndex)) {
    gSensorHal.reinitCell(cellIndex, cell.muxChannel);
  }
  if (!gSensorHal.isOnline(cellIndex)) {
    out.printf("Calibrate %s FAIL: sensor offline on CH%u\n", cell.cellCode, cell.muxChannel);
    gBleServer.publishCommandStatus("{\"status\":\"FAIL\",\"reason\":\"SENSOR_OFFLINE\"}");
    return false;
  }

  gDsp[cellIndex].setCalibrating(true);
  uint16_t samples[SMARTRACK_CALIB_SAMPLES];
  size_t validCount = 0;

  out.printf("Calibrating %s (CH%u): collecting %u samples...\n",
             cell.cellCode,
             cell.muxChannel,
             SMARTRACK_CALIB_SAMPLES);

  for (uint8_t i = 0; i < SMARTRACK_CALIB_SAMPLES; i++) {
    SensorSample s = gSensorHal.readCell(cellIndex, cell.muxChannel);
    if (s.valid) {
      samples[validCount++] = s.rawMm;
    }
    delay(40);
  }

  uint16_t meanMm = 0;
  float sigmaMm = 0.0f;
  bool ok = CellDspPipeline::computeCalibrationStats(samples, validCount, meanMm, sigmaMm);
  if (!ok) {
    gDsp[cellIndex].setCalibrating(false);
    out.printf("Calibrate %s REJECTED (valid=%u, mean=%u, sigma=%.2f)\n",
               cell.cellCode,
               static_cast<unsigned>(validCount),
               static_cast<unsigned>(meanMm),
               static_cast<double>(sigmaMm));
    gBleServer.publishCommandStatus("{\"status\":\"REJECTED\",\"reason\":\"UNSTABLE_SIGNAL\"}");
    return false;
  }

  cell.baselineMm = meanMm;
  cell.lastSigmaMm = sigmaMm;
  gConfigStore.saveCell(cellIndex, cell);
  gDsp[cellIndex].reset(meanMm);
  gLastSentDistanceMm[cellIndex] = meanMm;

  if (cellIndex == gBleServer.getSelectedCellIndex()) {
    gBleServer.syncCellParamsCharacteristic(cell);
  }

  bool synced = gNetClient.pushCalibration(gConfig, cellIndex, source);
  char statusJson[160];
  snprintf(
      statusJson,
      sizeof(statusJson),
      "{\"status\":\"OK\",\"cell\":\"%s\",\"baseline_mm\":%u,\"sigma\":%.2f,\"server_sync\":%s}",
      cell.cellCode,
      static_cast<unsigned>(meanMm),
      static_cast<double>(sigmaMm),
      synced ? "true" : "false"
  );
  gBleServer.publishCommandStatus(statusJson);
  out.printf("Calibrated %s OK: baseline=%umm, sigma=%.2fmm, server_sync=%s\n",
             cell.cellCode,
             static_cast<unsigned>(meanMm),
             static_cast<double>(sigmaMm),
             synced ? "OK" : "OFFLINE");
  return true;
}

void processPendingBleCommand() {
  if (!gBleServer.hasPendingCommand()) {
    return;
  }
  BleCommand cmd{};
  if (!gBleServer.popCommand(cmd)) {
    return;
  }

  if (cmd.action == PendingBleAction::UPDATE_CELL_PARAMS && cmd.cellIndex < SMARTRACK_CELL_COUNT) {
    CellConfig& c = gConfig.cells[cmd.cellIndex];
    if (cmd.baselineMm >= 50 && cmd.baselineMm <= 2000) {
      c.baselineMm = cmd.baselineMm;
    }
    if (cmd.thresholdDeltaMm >= 10 && cmd.thresholdDeltaMm <= 200) {
      c.thresholdDeltaMm = cmd.thresholdDeltaMm;
    }
    if (cmd.hysteresisMm >= 2 && cmd.hysteresisMm <= 50) {
      c.hysteresisMm = cmd.hysteresisMm;
    }
    if (cmd.debounceMs >= 500 && cmd.debounceMs <= 60000) {
      c.debounceMs = cmd.debounceMs;
    }
    gConfigStore.saveCell(cmd.cellIndex, c);
    gDsp[cmd.cellIndex].reset(c.baselineMm);
    gBleServer.syncCellParamsCharacteristic(c);
    bool synced = gNetClient.pushCalibration(gConfig, cmd.cellIndex, "DEVICE_BLE");
    gBleServer.publishCommandStatus(synced ? "{\"status\":\"PARAMS_SAVED\"}" : "{\"status\":\"PARAMS_LOCAL\"}");
    return;
  }

  if (cmd.action == PendingBleAction::CALIBRATE_ZERO) {
    runZeroCalibration(cmd.cellIndex, "DEVICE_BLE", Serial);
    return;
  }

  if (cmd.action == PendingBleAction::CALIBRATE_ALL) {
    bool allOk = true;
    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      if (!runZeroCalibration(i, "DEVICE_BLE", Serial)) {
        allOk = false;
      }
    }
    gBleServer.publishCommandStatus(allOk ? "{\"status\":\"ALL_OK\"}" : "{\"status\":\"PARTIAL_FAIL\"}");
    return;
  }

  if (cmd.action == PendingBleAction::COMMIT_TO_SERVER && cmd.cellIndex < SMARTRACK_CELL_COUNT) {
    gConfigStore.saveCell(cmd.cellIndex, gConfig.cells[cmd.cellIndex]);
    bool synced = gNetClient.pushCalibration(gConfig, cmd.cellIndex, "DEVICE_BLE");
    gBleServer.publishCommandStatus(synced ? "{\"status\":\"COMMITTED\"}" : "{\"status\":\"COMMIT_OFFLINE\"}");
    return;
  }

  if (cmd.action == PendingBleAction::UPDATE_NET_CONFIG) {
    strlcpy(gConfig.wifiSsid, cmd.wifiSsid, sizeof(gConfig.wifiSsid));
    strlcpy(gConfig.wifiPass, cmd.wifiPass, sizeof(gConfig.wifiPass));
    strlcpy(gConfig.serverUrl, cmd.serverUrl, sizeof(gConfig.serverUrl));
    strlcpy(gConfig.rackCode, cmd.rackCode, sizeof(gConfig.rackCode));
    strlcpy(gConfig.deviceToken, cmd.deviceToken, sizeof(gConfig.deviceToken));
    gConfigStore.save(gConfig);
    gBleServer.syncNetConfigCharacteristic();
    if (gNetClient.reconnectWifi(gConfig)) {
      gNetClient.syncTimeNtp();
      gNetClient.pullServerConfig(gConfig, gConfigStore);
    }
    gBleServer.publishCommandStatus("{\"status\":\"NET_UPDATED\"}");
  }
}

void dispatchTelemetry(uint8_t cellIndex, const DspOutput& dsp, uint32_t nowMs) {
  if (dsp.isSettling && !dsp.stateChanged && dsp.sensorError == gPrevSensorError[cellIndex]) {
    return;
  }
  bool shouldSend = false;
  if (dsp.stateChanged) {
    shouldSend = true;
  } else if (dsp.sensorError != gPrevSensorError[cellIndex]) {
    shouldSend = true;
  } else if (dsp.valid && dsp.state == CellState::OCCUPIED &&
             abs(static_cast<int32_t>(dsp.filteredMm) - static_cast<int32_t>(gLastSentDistanceMm[cellIndex])) >= 15) {
    shouldSend = true;
  } else if ((nowMs - gLastHeartbeatMs[cellIndex]) >= gConfig.heartbeatIntervalMs) {
    shouldSend = true;
  }

  if (!shouldSend) {
    return;
  }

  gPrevSensorError[cellIndex] = dsp.sensorError;
  if (!dsp.valid && !dsp.sensorError) {
    return;
  }

  uint32_t epochSec = 0;
  uint16_t epochMs = 0;
  gNetClient.getCurrentEpoch(epochSec, epochMs, cellIndex);

  if (gNetClient.isOnline()) {
    if (gNetClient.sendStream(gConfig, cellIndex, dsp, epochSec, epochMs)) {
      gLastHeartbeatMs[cellIndex] = nowMs;
      if (dsp.valid) {
        gLastSentDistanceMm[cellIndex] = dsp.filteredMm;
      }
      return;
    }
  }

  if (dsp.stateChanged) {
    gRingBuffer.pushTransition(
        cellIndex,
        epochSec,
        epochMs,
        dsp.prevState,
        dsp.state,
        dsp.prevDistanceMm,
        dsp.filteredMm,
        dsp.stabilizationMs
    );
  }
  if (dsp.valid) {
    gRingBuffer.pushReading(
        cellIndex,
        epochSec,
        epochMs,
        dsp.filteredMm,
        gConfig.cells[cellIndex].baselineMm,
        dsp.state == CellState::OCCUPIED,
        dsp.signalQuality
    );
    gLastSentDistanceMm[cellIndex] = dsp.filteredMm;
  }
  gLastHeartbeatMs[cellIndex] = nowMs;
}

void setup() {
  Serial.begin(115200);
  delay(400);
  Serial.println("\n=== SmartRack IoT Firmware v" SMARTRACK_FIRMWARE_VERSION " ===");

  gConfigStore.load(gConfig);
  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    gDsp[i].reset(gConfig.cells[i].baselineMm);
    gLastSentDistanceMm[i] = gConfig.cells[i].baselineMm;
  }

  if (gRingBuffer.begin()) {
    Serial.printf("LittleFS RingBuffer ready (queued=%lu)\n", static_cast<unsigned long>(gRingBuffer.count()));
  } else {
    Serial.println("LittleFS RingBuffer mount FAILED");
  }

  if (gSensorHal.begin(gConfig)) {
    Serial.println("PCA9548A + VL53L0X HAL initialized");
  } else {
    Serial.println("PCA9548A NOT detected on I2C (21/22)");
  }

  gBleServer.begin(&gConfig);
  Serial.printf("BLE GATT server started (PIN=%06lu)\n", static_cast<unsigned long>(gConfig.blePin));

  gNetClient.begin(gConfig);
  if (gNetClient.isOnline()) {
    if (gNetClient.pullServerConfig(gConfig, gConfigStore)) {
      for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
        gDsp[i].reset(gConfig.cells[i].baselineMm);
      }
      gBleServer.syncCellParamsCharacteristic(gConfig.cells[gBleServer.getSelectedCellIndex()]);
      Serial.println("Synced configuration and UTC time from SmartRack server");
    } else {
      gNetClient.checkHealth(gConfig);
    }
    if (!gNetClient.isTimeSynced()) {
      gNetClient.syncTimeNtp();
    }
  } else {
    Serial.println("WiFi offline at boot; type 'help' or 'wifi <ssid> <pass>' in Serial");
  }

  gSerialCli.printHelp(Serial);
}

void loop() {
  uint32_t nowMs = millis();

  gSerialCli.poll(
      Serial,
      gConfig,
      gConfigStore,
      gSensorHal,
      gDsp,
      gRingBuffer,
      gNetClient,
      gBleServer,
      gLivePrintEnabled,
      runZeroCalibration
  );

  processPendingBleCommand();
  gNetClient.loopMaintain(gConfig, nowMs);

  if ((nowMs - gLastSampleMs) >= gConfig.sampleIntervalMs) {
    gLastSampleMs = nowMs;
    DspOutput latest[SMARTRACK_CELL_COUNT];

    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      SensorSample sample = gSensorHal.readCell(i, gConfig.cells[i].muxChannel);
      latest[i] = gDsp[i].process(sample, gConfig.cells[i], gConfig.emaAlpha, nowMs);
      gBleServer.updateLiveTelemetry(i, gConfig.cells[i], latest[i]);
      dispatchTelemetry(i, latest[i], nowMs);
    }

    if (gLivePrintEnabled && (nowMs - gLastPrintMs) >= 1000UL) {
      gLastPrintMs = nowMs;
      for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
        if (latest[i].valid) {
          Serial.printf("%s:%umm(H=%u,%s) ",
                        gConfig.cells[i].cellCode,
                        static_cast<unsigned>(latest[i].filteredMm),
                        static_cast<unsigned>(latest[i].estimatedHeightMm),
                        cellStateToString(latest[i].state));
        } else {
          Serial.printf("%s:ERR(%s) ",
                        gConfig.cells[i].cellCode,
                        cellStateToString(latest[i].state));
        }
      }
      if (gRingBuffer.count() > 0) {
        Serial.printf("| buf=%lu", static_cast<unsigned long>(gRingBuffer.count()));
      }
      Serial.println();
    }
  }

  if (gNetClient.isOnline() && gRingBuffer.count() > 0 && (nowMs - gLastFlushMs) >= 5000UL) {
    gLastFlushMs = nowMs;
    size_t sent = gNetClient.flushBatch(gConfig, gRingBuffer);
    if (sent > 0) {
      Serial.printf("Batch synced %u records (remaining=%lu)\n",
                    static_cast<unsigned>(sent),
                    static_cast<unsigned long>(gRingBuffer.count()));
    }
  }

  if (gNetClient.isOnline() && !gNetClient.isTimeSynced() && (nowMs - gLastTimeSyncMs) >= 15000UL) {
    gLastTimeSyncMs = nowMs;
    if (!gNetClient.pullServerConfig(gConfig, gConfigStore)) {
      gNetClient.checkHealth(gConfig);
    }
  }

  if (gNetClient.isOnline() && (nowMs - gLastCmdPollMs) >= 2000UL) {
    gLastCmdPollMs = nowMs;
    RemoteCommand remoteCmd{};
    if (gNetClient.pollRemoteCommand(gConfig, remoteCmd) && remoteCmd.hasCommand &&
        strcmp(remoteCmd.action, "CALIBRATE_ZERO") == 0) {
      for (uint8_t i = 0; i < remoteCmd.cellCount; i++) {
        int8_t idx = gConfigStore.findCellIndex(gConfig, remoteCmd.cells[i]);
        if (idx >= 0) {
          bool ok = runZeroCalibration(static_cast<uint8_t>(idx), "WEB_REMOTE", Serial);
          if (!ok) {
            gNetClient.reportCommandFailure(
                gConfig,
                remoteCmd.jobId,
                remoteCmd.cells[i],
                "CALIBRATION_FAILED"
            );
          }
        }
      }
    }
  }
}
