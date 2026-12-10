#ifndef SMARTRACK_RING_BUFFER_H
#define SMARTRACK_RING_BUFFER_H

#include "app_types.h"

class OfflineRingBuffer {
 public:
  bool begin();
  bool pushReading(
      uint8_t cellIndex,
      uint32_t epochSec,
      uint16_t epochMs,
      uint16_t distanceMm,
      uint16_t baselineMm,
      bool isPresent,
      float signalQuality
  );
  bool pushTransition(
      uint8_t cellIndex,
      uint32_t epochSec,
      uint16_t epochMs,
      CellState fromState,
      CellState toState,
      uint16_t prevDistanceMm,
      uint16_t newDistanceMm,
      uint32_t stabilizationMs
  );
  size_t peekBatch(BufferedRecord* outRecords, size_t maxCount);
  bool consume(size_t consumedCount);
  bool clear();
  uint32_t count() const;
  uint32_t overflowCount() const;
  bool isMounted() const;

 private:
  struct __attribute__((packed)) RingMeta {
    uint32_t magic;
    uint16_t head;
    uint16_t count;
    uint32_t overflowCount;
    uint32_t crc32;
  };

  static uint32_t calcCrc32(const uint8_t* data, size_t len);
  bool ensureDataFile();
  bool loadMeta();
  bool saveMeta();
  bool pushRecord(BufferedRecord& rec);

  bool mounted_ = false;
  RingMeta meta_{};
};

#endif
