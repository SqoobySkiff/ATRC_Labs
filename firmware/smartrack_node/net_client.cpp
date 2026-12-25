#include "net_client.h"

#include <HTTPClient.h>
#include <WiFi.h>
#include <esp_sntp.h>
#include <stdio.h>
#include <string.h>
#include <sys/time.h>
#include <time.h>

#include "json_compat.h"

static const uint32_t HTTP_CONNECT_TIMEOUT_MS = 2500UL;
static const uint16_t HTTP_READ_TIMEOUT_MS = 3500U;
static const uint32_t VALID_EPOCH_THRESHOLD = 1700000000UL;

int64_t NetClient::daysFromCivil(int64_t y, unsigned m, unsigned d) {
  y -= (m <= 2);
  const int64_t era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = static_cast<unsigned>(y - era * 400);
  const unsigned doy = (153U * (m + (m > 2 ? -3U : 9U)) + 2U) / 5U + d - 1U;
  const unsigned doe = yoe * 365U + yoe / 4U - yoe / 100U + doy;
  return era * 146097LL + static_cast<int64_t>(doe) - 719468LL;
}

bool NetClient::setSystemEpochUtc(uint32_t epochSec, uint32_t usec) {
  if (esp_sntp_enabled()) {
    esp_sntp_stop();
  }
  struct timeval tv{};
  tv.tv_sec = static_cast<time_t>(epochSec);
  tv.tv_usec = static_cast<suseconds_t>(usec);
  if (settimeofday(&tv, nullptr) == 0) {
    timeSynced_ = true;
    return true;
  }
  return false;
}

bool NetClient::syncTimeFromIso(const char* isoUtc) {
  if (isoUtc == nullptr) {
    return false;
  }
  int year = 0;
  unsigned month = 0;
  unsigned day = 0;
  unsigned hour = 0;
  unsigned minute = 0;
  unsigned second = 0;
  if (sscanf(isoUtc, "%d-%u-%uT%u:%u:%u", &year, &month, &day, &hour, &minute, &second) < 6) {
    return false;
  }
  if (year < 2024 || month < 1 || month > 12 || day < 1 || day > 31) {
    return false;
  }
  int64_t days = daysFromCivil(year, month, day);
  int64_t epochSec = days * 86400LL +
                     static_cast<int64_t>(hour) * 3600LL +
                     static_cast<int64_t>(minute) * 60LL +
                     static_cast<int64_t>(second);
  if (epochSec < static_cast<int64_t>(VALID_EPOCH_THRESHOLD)) {
    return false;
  }
  return setSystemEpochUtc(static_cast<uint32_t>(epochSec), 0);
}

bool NetClient::syncTimeNtp() {
  if (!isWifiConnected()) {
    return false;
  }
  configTime(0, 0, "pool.ntp.org", "time.nist.gov", "time.google.com");
  struct tm tmNow{};
  if (getLocalTime(&tmNow, 1500)) {
    time_t now = time(nullptr);
    if (static_cast<uint32_t>(now) >= VALID_EPOCH_THRESHOLD) {
      timeSynced_ = true;
      return true;
    }
  }
  return false;
}

void NetClient::begin(const DeviceConfig& cfg) {
  fallbackBaseMillis_ = millis();
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  reconnectWifi(cfg);
}

bool NetClient::reconnectWifi(const DeviceConfig& cfg) {
  if (strlen(cfg.wifiSsid) == 0 || strcmp(cfg.wifiSsid, "YOUR_WIFI_SSID") == 0) {
    return false;
  }
  WiFi.disconnect(true, false);
  delay(100);
  WiFi.begin(cfg.wifiSsid, cfg.wifiPass);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - start) < 4000UL) {
    delay(50);
  }
  lastReconnectAttemptMs_ = millis();
  if (WiFi.status() == WL_CONNECTED) {
    reconnectBackoffMs_ = 5000UL;
    return true;
  }
  return false;
}

void NetClient::loopMaintain(const DeviceConfig& cfg, uint32_t nowMs) {
  if (simulatedOffline_) {
    return;
  }
  if (WiFi.status() == WL_CONNECTED) {
    reconnectBackoffMs_ = 5000UL;
    if (!timeSynced_) {
      time_t now = time(nullptr);
      if (static_cast<uint32_t>(now) >= VALID_EPOCH_THRESHOLD) {
        timeSynced_ = true;
      }
    }
    return;
  }
  if (strlen(cfg.wifiSsid) == 0 || strcmp(cfg.wifiSsid, "YOUR_WIFI_SSID") == 0) {
    return;
  }
  if ((nowMs - lastReconnectAttemptMs_) >= reconnectBackoffMs_) {
    lastReconnectAttemptMs_ = nowMs;
    WiFi.disconnect(true, false);
    delay(100);
    WiFi.begin(cfg.wifiSsid, cfg.wifiPass);
    reconnectBackoffMs_ = reconnectBackoffMs_ < 30000UL ? reconnectBackoffMs_ * 2UL : 30000UL;
  }
}

bool NetClient::isTimeSynced() const {
  return timeSynced_;
}

bool NetClient::getCurrentEpoch(uint32_t& outSec, uint16_t& outMs, uint8_t cellIndex) {
  struct timeval tv{};
  gettimeofday(&tv, nullptr);
  uint32_t sec = static_cast<uint32_t>(tv.tv_sec);
  uint16_t ms = static_cast<uint16_t>(tv.tv_usec / 1000L);

  if (sec < VALID_EPOCH_THRESHOLD) {
    uint32_t elapsed = millis() - fallbackBaseMillis_;
    sec = fallbackBaseEpochSec_ + (elapsed / 1000UL);
    ms = static_cast<uint16_t>(elapsed % 1000UL);
  } else {
    timeSynced_ = true;
  }

  if (cellIndex < SMARTRACK_CELL_COUNT) {
    if (sec < lastCellSec_[cellIndex] ||
        (sec == lastCellSec_[cellIndex] && ms <= lastCellMs_[cellIndex])) {
      sec = lastCellSec_[cellIndex];
      ms = static_cast<uint16_t>(lastCellMs_[cellIndex] + 1U);
      if (ms >= 1000U) {
        sec++;
        ms = 0;
      }
    }
    lastCellSec_[cellIndex] = sec;
    lastCellMs_[cellIndex] = ms;
  }

  outSec = sec;
  outMs = ms;
  return true;
}

void NetClient::formatIso8601Utc(uint32_t epochSec, uint16_t epochMs, char* outBuf, size_t outSize) {
  time_t t = static_cast<time_t>(epochSec);
  struct tm utc{};
  gmtime_r(&t, &utc);
  snprintf(
      outBuf,
      outSize,
      "%04d-%02d-%02dT%02d:%02d:%02d.%03uZ",
      utc.tm_year + 1900,
      utc.tm_mon + 1,
      utc.tm_mday,
      utc.tm_hour,
      utc.tm_min,
      utc.tm_sec,
      static_cast<unsigned>(epochMs % 1000U)
  );
}

void NetClient::setSimulatedOffline(bool offline) {
  simulatedOffline_ = offline;
}

bool NetClient::isSimulatedOffline() const {
  return simulatedOffline_;
}

bool NetClient::isWifiConnected() const {
  return WiFi.status() == WL_CONNECTED;
}

bool NetClient::isOnline() const {
  return !simulatedOffline_ && isWifiConnected();
}

void NetClient::getMacAddress(char* outBuf, size_t outSize) const {
  String mac = WiFi.macAddress();
  strlcpy(outBuf, mac.c_str(), outSize);
}

bool NetClient::checkHealth(const DeviceConfig& cfg) {
  if (!isOnline()) {
    return false;
  }
  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/health";
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  int code = http.GET();
  bool ok = false;
  if (code == 200) {
    String body = http.getString();
    SMARTRACK_JSON_DOC(doc, 512);
    if (deserializeJson(doc, body) == DeserializationError::Ok) {
      const char* ts = doc["timestamp_utc"] | "";
      if (strlen(ts) > 0) {
        syncTimeFromIso(ts);
      }
      ok = strcmp(doc["status"] | "", "ok") == 0;
    }
  }
  http.end();
  return ok;
}

bool NetClient::pullServerConfig(DeviceConfig& cfg, ConfigStore& store) {
  if (!isOnline()) {
    return false;
  }
  char macBuf[24];
  getMacAddress(macBuf, sizeof(macBuf));
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/config?firmware_version=" +
               SMARTRACK_FIRMWARE_VERSION + "&ble_mac_address=" + String(macBuf);

  HTTPClient http;
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.GET();
  if (code != 200) {
    http.end();
    return false;
  }

  String body = http.getString();
  http.end();

  SMARTRACK_JSON_DOC(doc, 2048);
  if (deserializeJson(doc, body) != DeserializationError::Ok) {
    return false;
  }

  const char* serverTs = doc["server_time_utc"] | "";
  if (strlen(serverTs) > 0) {
    syncTimeFromIso(serverTs);
  }

  JsonArray cells = doc["cells"].as<JsonArray>();
  for (JsonObject obj : cells) {
    const char* cellCode = obj["cell_code"] | "";
    int8_t idx = store.findCellIndex(cfg, cellCode);
    if (idx >= 0) {
      cfg.cells[idx].baselineMm = obj["baseline_mm"] | cfg.cells[idx].baselineMm;
      cfg.cells[idx].thresholdDeltaMm = obj["threshold_delta_mm"] | cfg.cells[idx].thresholdDeltaMm;
      cfg.cells[idx].hysteresisMm = obj["hysteresis_mm"] | cfg.cells[idx].hysteresisMm;
      cfg.cells[idx].debounceMs = obj["debounce_ms"] | cfg.cells[idx].debounceMs;
    }
  }
  return store.save(cfg);
}

bool NetClient::pushCalibration(const DeviceConfig& cfg, uint8_t cellIndex, const char* source) {
  if (!isOnline() || cellIndex >= SMARTRACK_CELL_COUNT) {
    return false;
  }
  char macBuf[24];
  getMacAddress(macBuf, sizeof(macBuf));

  SMARTRACK_JSON_DOC(doc, 512);
  doc["rack_id"] = cfg.rackCode;
  doc["cell_code"] = cfg.cells[cellIndex].cellCode;
  doc["baseline_mm"] = cfg.cells[cellIndex].baselineMm;
  doc["threshold_delta_mm"] = cfg.cells[cellIndex].thresholdDeltaMm;
  doc["hysteresis_mm"] = cfg.cells[cellIndex].hysteresisMm;
  doc["debounce_ms"] = cfg.cells[cellIndex].debounceMs;
  doc["sample_sigma_mm"] = cfg.cells[cellIndex].lastSigmaMm;
  doc["source"] = source != nullptr ? source : "DEVICE_CLI";
  doc["firmware_version"] = SMARTRACK_FIRMWARE_VERSION;
  doc["ble_mac_address"] = macBuf;

  String payload;
  serializeJson(doc, payload);

  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/calibration";
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.POST(payload);
  http.end();
  return code == 200;
}

bool NetClient::sendStream(
    const DeviceConfig& cfg,
    uint8_t cellIndex,
    const DspOutput& dsp,
    uint32_t epochSec,
    uint16_t epochMs
) {
  if (!isOnline() || cellIndex >= SMARTRACK_CELL_COUNT) {
    return false;
  }

  char isoBuf[32];
  formatIso8601Utc(epochSec, epochMs, isoBuf, sizeof(isoBuf));

  SMARTRACK_JSON_DOC(doc, 512);
  doc["rack_id"] = cfg.rackCode;
  doc["cell_code"] = cfg.cells[cellIndex].cellCode;
  doc["distance_mm"] = dsp.sensorError ? 0 : dsp.filteredMm;
  doc["is_present"] = (dsp.state == CellState::OCCUPIED);
  doc["sensor_error"] = dsp.sensorError;
  doc["sigma_mm"] = dsp.sigmaMm;
  doc["signal_quality"] = dsp.signalQuality;
  doc["recorded_at"] = isoBuf;

  String payload;
  serializeJson(doc, payload);

  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/stream";
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.POST(payload);
  http.end();
  return code == 200 || code == 201;
}

size_t NetClient::flushBatch(const DeviceConfig& cfg, OfflineRingBuffer& ringBuffer) {
  if (!isOnline() || ringBuffer.count() == 0) {
    return 0;
  }

  BufferedRecord records[SMARTRACK_BATCH_CHUNK];
  size_t count = ringBuffer.peekBatch(records, SMARTRACK_BATCH_CHUNK);
  if (count == 0) {
    return 0;
  }

  uint32_t sentSec = 0;
  uint16_t sentMs = 0;
  getCurrentEpoch(sentSec, sentMs, 0);
  char sentIso[32];
  formatIso8601Utc(sentSec, sentMs, sentIso, sizeof(sentIso));

  SMARTRACK_JSON_DOC(doc, 8192);
  doc["rack_id"] = cfg.rackCode;
  doc["firmware_version"] = SMARTRACK_FIRMWARE_VERSION;
  doc["sent_at"] = sentIso;

  JsonArray readingsArr = jsonCreateArray(doc, "readings");
  JsonArray transitionsArr = jsonCreateArray(doc, "transitions");

  for (size_t i = 0; i < count; i++) {
    const BufferedRecord& rec = records[i];
    if (rec.cellIndex >= SMARTRACK_CELL_COUNT) {
      continue;
    }
    char recIso[32];
    formatIso8601Utc(rec.epochSec, rec.epochMs, recIso, sizeof(recIso));
    const char* cellCode = cfg.cells[rec.cellIndex].cellCode;

    if (rec.type == static_cast<uint8_t>(RecordType::READING)) {
      JsonObject item = jsonAddObject(readingsArr);
      item["cell_code"] = cellCode;
      item["timestamp"] = recIso;
      item["distance_mm"] = rec.distanceMm;
      item["baseline_mm"] = rec.baselineMm > 0 ? rec.baselineMm : cfg.cells[rec.cellIndex].baselineMm;
      item["is_present"] = (rec.toState == static_cast<uint8_t>(CellState::OCCUPIED));
      item["signal_quality"] = static_cast<float>(rec.qualityScaled) / 1000.0f;
    } else if (rec.type == static_cast<uint8_t>(RecordType::TRANSITION)) {
      JsonObject tr = jsonAddObject(transitionsArr);
      tr["cell_code"] = cellCode;
      tr["occurred_at"] = recIso;
      tr["from_state"] = cellStateToString(static_cast<CellState>(rec.fromState));
      tr["to_state"] = cellStateToString(static_cast<CellState>(rec.toState));
      tr["prev_distance_mm"] = rec.secondaryMm;
      tr["new_distance_mm"] = rec.distanceMm;
      tr["stabilization_ms"] = rec.stabilizationMs;
    }
  }

  String payload;
  serializeJson(doc, payload);

  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/batch";
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return 0;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.POST(payload);
  http.end();
  if (code == 200) {
    ringBuffer.consume(count);
    return count;
  }
  return 0;
}

bool NetClient::pollRemoteCommand(const DeviceConfig& cfg, RemoteCommand& outCmd) {
  outCmd = RemoteCommand{};
  if (!isOnline()) {
    return false;
  }

  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/commands?firmware_version=" +
               SMARTRACK_FIRMWARE_VERSION;
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.GET();
  if (code != 200) {
    http.end();
    return false;
  }
  String body = http.getString();
  http.end();

  SMARTRACK_JSON_DOC(doc, 1024);
  if (deserializeJson(doc, body) != DeserializationError::Ok) {
    return false;
  }
  bool hasCmd = doc["has_command"] | false;
  if (!hasCmd) {
    return true;
  }
  outCmd.hasCommand = true;
  strlcpy(outCmd.jobId, doc["job_id"] | "", sizeof(outCmd.jobId));
  strlcpy(outCmd.action, doc["action"] | "", sizeof(outCmd.action));
  JsonArray arr = doc["cells"].as<JsonArray>();
  uint8_t idx = 0;
  for (JsonVariant v : arr) {
    if (idx >= SMARTRACK_CELL_COUNT) {
      break;
    }
    const char* c = v.as<const char*>();
    if (c != nullptr) {
      strlcpy(outCmd.cells[idx], c, sizeof(outCmd.cells[idx]));
      idx++;
    }
  }
  outCmd.cellCount = idx;
  return true;
}

bool NetClient::reportCommandFailure(
    const DeviceConfig& cfg,
    const char* jobId,
    const char* cellCode,
    const char* reason
) {
  if (!isOnline()) {
    return false;
  }
  SMARTRACK_JSON_DOC(doc, 256);
  doc["job_id"] = jobId != nullptr ? jobId : "";
  doc["cell_code"] = cellCode != nullptr ? cellCode : "";
  doc["status"] = "FAILED";
  doc["reason"] = reason != nullptr ? reason : "CALIBRATION_FAILED";

  String payload;
  serializeJson(doc, payload);

  HTTPClient http;
  String url = String(cfg.serverUrl) + "/api/v1/telemetry/commands/report";
  http.setConnectTimeout(HTTP_CONNECT_TIMEOUT_MS);
  http.setTimeout(HTTP_READ_TIMEOUT_MS);
  if (!http.begin(url)) {
    return false;
  }
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", cfg.deviceToken);
  http.addHeader("X-Rack-Code", cfg.rackCode);

  int code = http.POST(payload);
  http.end();
  return code == 200;
}
