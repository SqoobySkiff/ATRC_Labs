#ifndef SMARTRACK_CONFIG_STORE_H
#define SMARTRACK_CONFIG_STORE_H

#include "app_types.h"

class ConfigStore {
 public:
  void loadDefaults(DeviceConfig& cfg) const;
  bool load(DeviceConfig& cfg);
  bool save(const DeviceConfig& cfg);
  bool saveCell(uint8_t cellIndex, const CellConfig& cellCfg);
  bool factoryReset(DeviceConfig& cfg);
  int8_t findCellIndex(const DeviceConfig& cfg, const char* cellCode) const;
};

#endif
