#include "serial_cli.h"

#include <ESP.h>
#include <stdlib.h>
#include <string.h>

static char* nextToken(char** savePtr) {
  if (*savePtr == nullptr) {
    return nullptr;
  }
  while (**savePtr == ' ' || **savePtr == '\t') {
    (*savePtr)++;
  }
  if (**savePtr == '\0') {
    return nullptr;
  }
  char* start = *savePtr;
  while (**savePtr != '\0' && **savePtr != ' ' && **savePtr != '\t') {
    (*savePtr)++;
  }
  if (**savePtr != '\0') {
    **savePtr = '\0';
    (*savePtr)++;
  }
  return start;
}

void SerialCli::printHelp(Stream& out) const {
  out.println("=== SmartRack ESP32 CLI Commands ===");
  out.println("  help");
  out.println("  status");
  out.println("  scan");
  out.println("  wifi <ssid> <password>");
  out.println("  server <url>");
  out.println("  rack <rack_code> <device_token>");
  out.println("  pin <6_digits>");
  out.println("  map <cell A1..A4> <mux_ch 0..7>");
  out.println("  set <cell A1..A4> <baseline_mm> <delta_mm> <hyst_mm> <debounce_ms>");
  out.println("  calibrate <A1..A4|all>");
  out.println("  sync");
  out.println("  flush");
  out.println("  offline <on|off>");
  out.println("  stream <on|off>");
  out.println("  factory-reset");
  out.println("  reboot");
}

void SerialCli::printStatus(
    Stream& out,
    const DeviceConfig& cfg,
    const SensorHal& hal,
    const CellDspPipeline dsp[SMARTRACK_CELL_COUNT],
    const OfflineRingBuffer& ringBuf,
    const NetClient& net,
    const BleCalibrationServer& ble
) const {
  char macBuf[24];
  net.getMacAddress(macBuf, sizeof(macBuf));
  out.println("=== SmartRack Node Status ===");
  out.printf("Firmware: %s | Rack: %s | MAC: %s\n", SMARTRACK_FIRMWARE_VERSION, cfg.rackCode, macBuf);
  out.printf("Server: %s\n", cfg.serverUrl);
  out.printf(
      "WiFi SSID: %s | Connected: %s | OfflineSim: %s | UTC Sync: %s\n",
      cfg.wifiSsid,
      net.isWifiConnected() ? "YES" : "NO",
      net.isSimulatedOffline() ? "ON" : "OFF",
      net.isTimeSynced() ? "YES" : "NO"
  );
  out.printf(
      "BLE Connected: %s | BLE Authorized: %s | PCA9548A: %s\n",
      ble.isClientConnected() ? "YES" : "NO",
      ble.isAuthorized() ? "YES" : "NO",
      hal.isMuxPresent() ? "OK" : "ERR"
  );
  out.printf(
      "RingBuffer LittleFS: mounted=%s count=%lu/%u overflow=%lu\n",
      ringBuf.isMounted() ? "YES" : "NO",
      static_cast<unsigned long>(ringBuf.count()),
      SMARTRACK_RING_CAPACITY,
      static_cast<unsigned long>(ringBuf.overflowCount())
  );
  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    const CellConfig& c = cfg.cells[i];
    out.printf(
        "  %s [CH%u]: sensor=%s state=%s base=%umm delta=%umm hyst=%umm deb=%lums sigma=%.2f\n",
        c.cellCode,
        static_cast<unsigned>(c.muxChannel),
        hal.isOnline(i) ? "OK" : "ERR",
        cellStateToString(dsp[i].getStableState()),
        static_cast<unsigned>(c.baselineMm),
        static_cast<unsigned>(c.thresholdDeltaMm),
        static_cast<unsigned>(c.hysteresisMm),
        static_cast<unsigned long>(c.debounceMs),
        static_cast<double>(c.lastSigmaMm)
    );
  }
}

void SerialCli::poll(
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
) {
  while (io.available() > 0) {
    char ch = static_cast<char>(io.read());
    if (ch == '\r') {
      continue;
    }
    if (ch == '\n') {
      lineBuf_[lineLen_] = '\0';
      if (lineLen_ > 0) {
        executeLine(lineBuf_, io, cfg, store, hal, dsp, ringBuf, net, ble, livePrintEnabled, calibrateCb);
      }
      lineLen_ = 0;
      continue;
    }
    if (lineLen_ < (sizeof(lineBuf_) - 1)) {
      lineBuf_[lineLen_++] = ch;
    }
  }
}

void SerialCli::executeLine(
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
) {
  char* cursor = line;
  char* cmd = nextToken(&cursor);
  if (cmd == nullptr) {
    return;
  }

  if (strcasecmp(cmd, "help") == 0) {
    printHelp(out);
    return;
  }

  if (strcasecmp(cmd, "status") == 0) {
    printStatus(out, cfg, hal, dsp, ringBuf, net, ble);
    return;
  }

  if (strcasecmp(cmd, "scan") == 0) {
    hal.scanMuxBus(out);
    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      hal.reinitCell(i, cfg.cells[i].muxChannel);
    }
    return;
  }

  if (strcasecmp(cmd, "wifi") == 0) {
    char* ssid = nextToken(&cursor);
    char* pass = nextToken(&cursor);
    if (ssid == nullptr) {
      out.println("Usage: wifi <ssid> <password>");
      return;
    }
    strlcpy(cfg.wifiSsid, ssid, sizeof(cfg.wifiSsid));
    strlcpy(cfg.wifiPass, pass != nullptr ? pass : "", sizeof(cfg.wifiPass));
    store.save(cfg);
    ble.syncNetConfigCharacteristic();
    out.printf("Saved WiFi SSID=%s, connecting...\n", cfg.wifiSsid);
    if (net.reconnectWifi(cfg)) {
      net.syncTimeNtp();
      out.println("WiFi connected.");
      net.pullServerConfig(cfg, store);
    } else {
      out.println("WiFi connection failed (will retry in background).");
    }
    return;
  }

  if (strcasecmp(cmd, "server") == 0) {
    char* url = nextToken(&cursor);
    if (url == nullptr) {
      out.println("Usage: server <url>");
      return;
    }
    strlcpy(cfg.serverUrl, url, sizeof(cfg.serverUrl));
    store.save(cfg);
    ble.syncNetConfigCharacteristic();
    out.printf("Server URL set to %s (health=%s)\n", cfg.serverUrl, net.checkHealth(cfg) ? "OK" : "UNREACHABLE");
    return;
  }

  if (strcasecmp(cmd, "rack") == 0) {
    char* code = nextToken(&cursor);
    char* tok = nextToken(&cursor);
    if (code == nullptr || tok == nullptr) {
      out.println("Usage: rack <rack_code> <device_token>");
      return;
    }
    strlcpy(cfg.rackCode, code, sizeof(cfg.rackCode));
    strlcpy(cfg.deviceToken, tok, sizeof(cfg.deviceToken));
    store.save(cfg);
    ble.syncNetConfigCharacteristic();
    out.printf("Updated rack=%s\n", cfg.rackCode);
    return;
  }

  if (strcasecmp(cmd, "pin") == 0) {
    char* pinStr = nextToken(&cursor);
    if (pinStr == nullptr || strlen(pinStr) != 6) {
      out.println("Usage: pin <6_digits>");
      return;
    }
    uint32_t newPin = strtoul(pinStr, nullptr, 10);
    if (newPin < 100000UL || newPin > 999999UL) {
      out.println("PIN must be between 100000 and 999999");
      return;
    }
    cfg.blePin = newPin;
    store.save(cfg);
    out.println("BLE PIN updated in NVS.");
    return;
  }

  if (strcasecmp(cmd, "map") == 0) {
    char* cellCode = nextToken(&cursor);
    char* chStr = nextToken(&cursor);
    int8_t idx = store.findCellIndex(cfg, cellCode);
    if (idx < 0 || chStr == nullptr) {
      out.println("Usage: map <A1..A4> <0..7>");
      return;
    }
    int ch = atoi(chStr);
    if (ch < 0 || ch > 7) {
      out.println("MUX channel must be 0..7");
      return;
    }
    cfg.cells[idx].muxChannel = static_cast<uint8_t>(ch);
    store.saveCell(static_cast<uint8_t>(idx), cfg.cells[idx]);
    bool ok = hal.reinitCell(static_cast<uint8_t>(idx), static_cast<uint8_t>(ch));
    out.printf("Mapped %s -> CH%d (sensor=%s)\n", cfg.cells[idx].cellCode, ch, ok ? "OK" : "NOT FOUND");
    return;
  }

  if (strcasecmp(cmd, "set") == 0) {
    char* cellCode = nextToken(&cursor);
    char* baseStr = nextToken(&cursor);
    char* deltaStr = nextToken(&cursor);
    char* hystStr = nextToken(&cursor);
    char* debStr = nextToken(&cursor);
    int8_t idx = store.findCellIndex(cfg, cellCode);
    if (idx < 0 || !baseStr || !deltaStr || !hystStr || !debStr) {
      out.println("Usage: set <A1..A4> <baseline_mm> <delta_mm> <hyst_mm> <debounce_ms>");
      return;
    }
    long base = atol(baseStr);
    long delta = atol(deltaStr);
    long hyst = atol(hystStr);
    long deb = atol(debStr);
    if (base < 50 || base > 2000 || delta < 10 || delta > 200 || hyst < 2 || hyst > 50 || deb < 500 || deb > 60000) {
      out.println("Out-of-range parameters.");
      return;
    }
    cfg.cells[idx].baselineMm = static_cast<uint16_t>(base);
    cfg.cells[idx].thresholdDeltaMm = static_cast<uint16_t>(delta);
    cfg.cells[idx].hysteresisMm = static_cast<uint16_t>(hyst);
    cfg.cells[idx].debounceMs = static_cast<uint32_t>(deb);
    store.saveCell(static_cast<uint8_t>(idx), cfg.cells[idx]);
    dsp[idx].reset(cfg.cells[idx].baselineMm);
    if (idx == ble.getSelectedCellIndex()) {
      ble.syncCellParamsCharacteristic(cfg.cells[idx]);
    }
    bool pushed = net.pushCalibration(cfg, static_cast<uint8_t>(idx), "DEVICE_CLI");
    out.printf("Updated %s params (server_sync=%s)\n", cfg.cells[idx].cellCode, pushed ? "OK" : "OFFLINE");
    return;
  }

  if (strcasecmp(cmd, "calibrate") == 0) {
    char* target = nextToken(&cursor);
    if (target == nullptr || calibrateCb == nullptr) {
      out.println("Usage: calibrate <A1..A4|all>");
      return;
    }
    if (strcasecmp(target, "all") == 0) {
      for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
        calibrateCb(i, "DEVICE_CLI", out);
      }
      return;
    }
    int8_t idx = store.findCellIndex(cfg, target);
    if (idx < 0) {
      out.println("Unknown cell code. Use A1, A2, A3, A4 or all.");
      return;
    }
    calibrateCb(static_cast<uint8_t>(idx), "DEVICE_CLI", out);
    return;
  }

  if (strcasecmp(cmd, "sync") == 0) {
    bool ok = net.pullServerConfig(cfg, store);
    if (ok) {
      for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
        dsp[i].reset(cfg.cells[i].baselineMm);
      }
      ble.syncCellParamsCharacteristic(cfg.cells[ble.getSelectedCellIndex()]);
      out.println("Server configuration pulled and saved to NVS.");
    } else {
      out.println("Config sync failed (offline or invalid server/token).");
    }
    return;
  }

  if (strcasecmp(cmd, "flush") == 0) {
    size_t sent = net.flushBatch(cfg, ringBuf);
    out.printf("Flushed %u buffered records (remaining=%lu)\n",
               static_cast<unsigned>(sent),
               static_cast<unsigned long>(ringBuf.count()));
    return;
  }

  if (strcasecmp(cmd, "offline") == 0) {
    char* mode = nextToken(&cursor);
    if (mode != nullptr && strcasecmp(mode, "on") == 0) {
      net.setSimulatedOffline(true);
      out.println("Simulated offline mode ENABLED (Buffering to LittleFS CRC32 ring).");
    } else if (mode != nullptr && strcasecmp(mode, "off") == 0) {
      net.setSimulatedOffline(false);
      out.println("Simulated offline mode DISABLED (Will flush ring buffer).");
    } else {
      out.println("Usage: offline <on|off>");
    }
    return;
  }

  if (strcasecmp(cmd, "stream") == 0) {
    char* mode = nextToken(&cursor);
    if (mode != nullptr && strcasecmp(mode, "on") == 0) {
      livePrintEnabled = true;
      out.println("Serial live output ON.");
    } else if (mode != nullptr && strcasecmp(mode, "off") == 0) {
      livePrintEnabled = false;
      out.println("Serial live output OFF.");
    } else {
      out.println("Usage: stream <on|off>");
    }
    return;
  }

  if (strcasecmp(cmd, "factory-reset") == 0) {
    store.factoryReset(cfg);
    ringBuf.clear();
    for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
      dsp[i].reset(cfg.cells[i].baselineMm);
    }
    ble.syncCellParamsCharacteristic(cfg.cells[ble.getSelectedCellIndex()]);
    ble.syncNetConfigCharacteristic();
    out.println("Factory defaults restored and LittleFS buffer cleared.");
    return;
  }

  if (strcasecmp(cmd, "reboot") == 0) {
    out.println("Rebooting ESP32...");
    delay(150);
    ESP.restart();
    return;
  }

  out.printf("Unknown command '%s'. Type 'help'.\n", cmd);
}
