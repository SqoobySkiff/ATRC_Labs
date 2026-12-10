#include "config_store.h"

#include <Preferences.h>
#include <stdio.h>
#include <string.h>

#if __has_include("local_secrets.h")
#include "local_secrets.h"
#endif

#ifndef DEFAULT_WIFI_SSID
#define DEFAULT_WIFI_SSID ""
#endif

#ifndef DEFAULT_WIFI_PASS
#define DEFAULT_WIFI_PASS ""
#endif

#ifndef DEFAULT_SERVER_URL
#define DEFAULT_SERVER_URL "http://192.168.0.190:8000"
#endif

#ifndef DEFAULT_RACK_CODE
#define DEFAULT_RACK_CODE "rack-lab-01"
#endif

#ifndef DEFAULT_DEVICE_TOKEN
#define DEFAULT_DEVICE_TOKEN "srk_dev_nure_lab01_demo_token"
#endif

#ifndef DEFAULT_BLE_PIN
#define DEFAULT_BLE_PIN 240201UL
#endif

static const char* NVS_NAMESPACE = "smartrack";
static const uint32_t CONFIG_SCHEMA_VERSION = 1UL;

void ConfigStore::loadDefaults(DeviceConfig& cfg) const {
  memset(&cfg, 0, sizeof(DeviceConfig));
  cfg.version = CONFIG_SCHEMA_VERSION;
  strlcpy(cfg.wifiSsid, DEFAULT_WIFI_SSID, sizeof(cfg.wifiSsid));
  strlcpy(cfg.wifiPass, DEFAULT_WIFI_PASS, sizeof(cfg.wifiPass));
  strlcpy(cfg.serverUrl, DEFAULT_SERVER_URL, sizeof(cfg.serverUrl));
  strlcpy(cfg.rackCode, DEFAULT_RACK_CODE, sizeof(cfg.rackCode));
  strlcpy(cfg.deviceToken, DEFAULT_DEVICE_TOKEN, sizeof(cfg.deviceToken));
  cfg.blePin = DEFAULT_BLE_PIN;
  cfg.sampleIntervalMs = 100UL;
  cfg.heartbeatIntervalMs = 15000UL;
  cfg.emaAlpha = 0.30f;

  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    snprintf(cfg.cells[i].cellCode, sizeof(cfg.cells[i].cellCode), "A%u", static_cast<unsigned>(i + 1));
    cfg.cells[i].muxChannel = i;
    cfg.cells[i].baselineMm = 300;
    cfg.cells[i].thresholdDeltaMm = 25;
    cfg.cells[i].hysteresisMm = 10;
    cfg.cells[i].debounceMs = 3000UL;
    cfg.cells[i].lastSigmaMm = 0.0f;
  }
}

bool ConfigStore::load(DeviceConfig& cfg) {
  loadDefaults(cfg);
  Preferences prefs;
  if (!prefs.begin(NVS_NAMESPACE, true)) {
    return false;
  }

  uint32_t ver = prefs.getUInt("cfg_ver", 0);
  if (ver != CONFIG_SCHEMA_VERSION) {
    prefs.end();
    return save(cfg);
  }

  cfg.version = ver;
  prefs.getString("wifi_ssid", cfg.wifiSsid, sizeof(cfg.wifiSsid));
  prefs.getString("wifi_pass", cfg.wifiPass, sizeof(cfg.wifiPass));
  prefs.getString("srv_url", cfg.serverUrl, sizeof(cfg.serverUrl));
  prefs.getString("rack_code", cfg.rackCode, sizeof(cfg.rackCode));
  prefs.getString("dev_tok", cfg.deviceToken, sizeof(cfg.deviceToken));
  cfg.blePin = prefs.getUInt("ble_pin", cfg.blePin);
  cfg.sampleIntervalMs = prefs.getUInt("smp_ms", cfg.sampleIntervalMs);
  cfg.heartbeatIntervalMs = prefs.getUInt("hb_ms", cfg.heartbeatIntervalMs);
  cfg.emaAlpha = prefs.getFloat("ema_alpha", cfg.emaAlpha);
  if (cfg.emaAlpha < 0.05f || cfg.emaAlpha > 0.95f) {
    cfg.emaAlpha = 0.30f;
  }

  char key[16];
  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    snprintf(key, sizeof(key), "c%u_code", i);
    prefs.getString(key, cfg.cells[i].cellCode, sizeof(cfg.cells[i].cellCode));
    snprintf(key, sizeof(key), "c%u_ch", i);
    cfg.cells[i].muxChannel = prefs.getUChar(key, cfg.cells[i].muxChannel);
    snprintf(key, sizeof(key), "c%u_base", i);
    cfg.cells[i].baselineMm = prefs.getUShort(key, cfg.cells[i].baselineMm);
    snprintf(key, sizeof(key), "c%u_delta", i);
    cfg.cells[i].thresholdDeltaMm = prefs.getUShort(key, cfg.cells[i].thresholdDeltaMm);
    snprintf(key, sizeof(key), "c%u_hyst", i);
    cfg.cells[i].hysteresisMm = prefs.getUShort(key, cfg.cells[i].hysteresisMm);
    snprintf(key, sizeof(key), "c%u_deb", i);
    cfg.cells[i].debounceMs = prefs.getUInt(key, cfg.cells[i].debounceMs);
    snprintf(key, sizeof(key), "c%u_sig", i);
    cfg.cells[i].lastSigmaMm = prefs.getFloat(key, cfg.cells[i].lastSigmaMm);
  }

  prefs.end();
  return true;
}

bool ConfigStore::save(const DeviceConfig& cfg) {
  Preferences prefs;
  if (!prefs.begin(NVS_NAMESPACE, false)) {
    return false;
  }

  prefs.putUInt("cfg_ver", CONFIG_SCHEMA_VERSION);
  prefs.putString("wifi_ssid", cfg.wifiSsid);
  prefs.putString("wifi_pass", cfg.wifiPass);
  prefs.putString("srv_url", cfg.serverUrl);
  prefs.putString("rack_code", cfg.rackCode);
  prefs.putString("dev_tok", cfg.deviceToken);
  prefs.putUInt("ble_pin", cfg.blePin);
  prefs.putUInt("smp_ms", cfg.sampleIntervalMs);
  prefs.putUInt("hb_ms", cfg.heartbeatIntervalMs);
  prefs.putFloat("ema_alpha", cfg.emaAlpha);
  prefs.end();

  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    if (!saveCell(i, cfg.cells[i])) {
      return false;
    }
  }
  return true;
}

bool ConfigStore::saveCell(uint8_t cellIndex, const CellConfig& cellCfg) {
  if (cellIndex >= SMARTRACK_CELL_COUNT) {
    return false;
  }
  Preferences prefs;
  if (!prefs.begin(NVS_NAMESPACE, false)) {
    return false;
  }

  char key[16];
  snprintf(key, sizeof(key), "c%u_code", cellIndex);
  prefs.putString(key, cellCfg.cellCode);
  snprintf(key, sizeof(key), "c%u_ch", cellIndex);
  prefs.putUChar(key, cellCfg.muxChannel);
  snprintf(key, sizeof(key), "c%u_base", cellIndex);
  prefs.putUShort(key, cellCfg.baselineMm);
  snprintf(key, sizeof(key), "c%u_delta", cellIndex);
  prefs.putUShort(key, cellCfg.thresholdDeltaMm);
  snprintf(key, sizeof(key), "c%u_hyst", cellIndex);
  prefs.putUShort(key, cellCfg.hysteresisMm);
  snprintf(key, sizeof(key), "c%u_deb", cellIndex);
  prefs.putUInt(key, cellCfg.debounceMs);
  snprintf(key, sizeof(key), "c%u_sig", cellIndex);
  prefs.putFloat(key, cellCfg.lastSigmaMm);

  prefs.end();
  return true;
}

bool ConfigStore::factoryReset(DeviceConfig& cfg) {
  Preferences prefs;
  if (prefs.begin(NVS_NAMESPACE, false)) {
    prefs.clear();
    prefs.end();
  }
  loadDefaults(cfg);
  return save(cfg);
}

int8_t ConfigStore::findCellIndex(const DeviceConfig& cfg, const char* cellCode) const {
  if (cellCode == nullptr) {
    return -1;
  }
  for (uint8_t i = 0; i < SMARTRACK_CELL_COUNT; i++) {
    if (strcasecmp(cfg.cells[i].cellCode, cellCode) == 0) {
      return static_cast<int8_t>(i);
    }
  }
  return -1;
}
