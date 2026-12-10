#include "ring_buffer.h"

#include <FS.h>
#include <LittleFS.h>
#include <math.h>
#include <stddef.h>
#include <string.h>

static const char* RING_DATA_PATH = "/ringbuf.bin";
static const char* RING_META_PATH = "/ringmeta.bin";
static const uint32_t RING_RECORD_MAGIC = 0x53524B34UL;
static const uint32_t RING_META_MAGIC = 0x4D455434UL;

uint32_t OfflineRingBuffer::calcCrc32(const uint8_t* data, size_t len) {
  uint32_t crc = 0xFFFFFFFFUL;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t b = 0; b < 8; b++) {
      crc = (crc & 1UL) ? ((crc >> 1) ^ 0xEDB88320UL) : (crc >> 1);
    }
  }
  return crc ^ 0xFFFFFFFFUL;
}

bool OfflineRingBuffer::begin() {
  if (!LittleFS.begin(true)) {
    mounted_ = false;
    return false;
  }
  mounted_ = true;
  if (!ensureDataFile()) {
    mounted_ = false;
    return false;
  }
  if (!loadMeta()) {
    meta_.magic = RING_META_MAGIC;
    meta_.head = 0;
    meta_.count = 0;
    meta_.overflowCount = 0;
    return saveMeta();
  }
  return true;
}

bool OfflineRingBuffer::ensureDataFile() {
  const size_t expectedSize = static_cast<size_t>(SMARTRACK_RING_CAPACITY) * sizeof(BufferedRecord);
  if (LittleFS.exists(RING_DATA_PATH)) {
    File f = LittleFS.open(RING_DATA_PATH, "r");
    if (f) {
      size_t sz = f.size();
      f.close();
      if (sz == expectedSize) {
        return true;
      }
    }
  }

  File f = LittleFS.open(RING_DATA_PATH, "w");
  if (!f) {
    return false;
  }
  uint8_t zeros[128];
  memset(zeros, 0, sizeof(zeros));
  size_t remaining = expectedSize;
  while (remaining > 0) {
    size_t chunk = remaining < sizeof(zeros) ? remaining : sizeof(zeros);
    if (f.write(zeros, chunk) != chunk) {
      f.close();
      return false;
    }
    remaining -= chunk;
  }
  f.close();
  return true;
}

bool OfflineRingBuffer::loadMeta() {
  if (!LittleFS.exists(RING_META_PATH)) {
    return false;
  }
  File f = LittleFS.open(RING_META_PATH, "r");
  if (!f) {
    return false;
  }
  RingMeta loaded{};
  size_t n = f.read(reinterpret_cast<uint8_t*>(&loaded), sizeof(RingMeta));
  f.close();
  if (n != sizeof(RingMeta) || loaded.magic != RING_META_MAGIC) {
    return false;
  }
  uint32_t expectedCrc = calcCrc32(
      reinterpret_cast<const uint8_t*>(&loaded),
      offsetof(RingMeta, crc32)
  );
  if (loaded.crc32 != expectedCrc) {
    return false;
  }
  if (loaded.head >= SMARTRACK_RING_CAPACITY || loaded.count > SMARTRACK_RING_CAPACITY) {
    return false;
  }
  meta_ = loaded;
  return true;
}

bool OfflineRingBuffer::saveMeta() {
  if (!mounted_) {
    return false;
  }
  meta_.magic = RING_META_MAGIC;
  meta_.crc32 = calcCrc32(
      reinterpret_cast<const uint8_t*>(&meta_),
      offsetof(RingMeta, crc32)
  );
  File f = LittleFS.open(RING_META_PATH, "w");
  if (!f) {
    return false;
  }
  size_t written = f.write(reinterpret_cast<const uint8_t*>(&meta_), sizeof(RingMeta));
  f.close();
  return written == sizeof(RingMeta);
}

bool OfflineRingBuffer::pushRecord(BufferedRecord& rec) {
  if (!mounted_) {
    return false;
  }
  rec.magic = RING_RECORD_MAGIC;
  rec.reserved = 0;
  rec.crc32 = calcCrc32(
      reinterpret_cast<const uint8_t*>(&rec),
      offsetof(BufferedRecord, crc32)
  );

  uint16_t writeIdx = 0;
  if (meta_.count == SMARTRACK_RING_CAPACITY) {
    writeIdx = meta_.head;
    meta_.head = static_cast<uint16_t>((meta_.head + 1) % SMARTRACK_RING_CAPACITY);
    meta_.overflowCount++;
  } else {
    writeIdx = static_cast<uint16_t>((meta_.head + meta_.count) % SMARTRACK_RING_CAPACITY);
    meta_.count++;
  }

  File f = LittleFS.open(RING_DATA_PATH, "r+");
  if (!f) {
    return false;
  }
  size_t offset = static_cast<size_t>(writeIdx) * sizeof(BufferedRecord);
  if (!f.seek(offset, SeekSet)) {
    f.close();
    return false;
  }
  size_t written = f.write(reinterpret_cast<const uint8_t*>(&rec), sizeof(BufferedRecord));
  f.close();
  if (written != sizeof(BufferedRecord)) {
    return false;
  }
  return saveMeta();
}

bool OfflineRingBuffer::pushReading(
    uint8_t cellIndex,
    uint32_t epochSec,
    uint16_t epochMs,
    uint16_t distanceMm,
    uint16_t baselineMm,
    bool isPresent,
    float signalQuality
) {
  BufferedRecord rec{};
  rec.type = static_cast<uint8_t>(RecordType::READING);
  rec.cellIndex = cellIndex;
  rec.fromState = static_cast<uint8_t>(CellState::EMPTY);
  rec.toState = static_cast<uint8_t>(isPresent ? CellState::OCCUPIED : CellState::EMPTY);
  rec.epochSec = epochSec;
  rec.epochMs = epochMs;
  rec.distanceMm = distanceMm;
  rec.secondaryMm = 0;
  rec.baselineMm = baselineMm;
  rec.stabilizationMs = 0;
  float clamped = signalQuality < 0.0f ? 0.0f : (signalQuality > 1.0f ? 1.0f : signalQuality);
  rec.qualityScaled = static_cast<uint16_t>(lroundf(clamped * 1000.0f));
  return pushRecord(rec);
}

bool OfflineRingBuffer::pushTransition(
    uint8_t cellIndex,
    uint32_t epochSec,
    uint16_t epochMs,
    CellState fromState,
    CellState toState,
    uint16_t prevDistanceMm,
    uint16_t newDistanceMm,
    uint32_t stabilizationMs
) {
  BufferedRecord rec{};
  rec.type = static_cast<uint8_t>(RecordType::TRANSITION);
  rec.cellIndex = cellIndex;
  rec.fromState = static_cast<uint8_t>(fromState);
  rec.toState = static_cast<uint8_t>(toState);
  rec.epochSec = epochSec;
  rec.epochMs = epochMs;
  rec.distanceMm = newDistanceMm;
  rec.secondaryMm = prevDistanceMm;
  rec.baselineMm = 0;
  rec.stabilizationMs = stabilizationMs;
  rec.qualityScaled = 1000;
  return pushRecord(rec);
}

size_t OfflineRingBuffer::peekBatch(BufferedRecord* outRecords, size_t maxCount) {
  if (!mounted_ || outRecords == nullptr || maxCount == 0 || meta_.count == 0) {
    return 0;
  }
  File f = LittleFS.open(RING_DATA_PATH, "r");
  if (!f) {
    return 0;
  }
  size_t limit = meta_.count < maxCount ? meta_.count : maxCount;
  size_t validCount = 0;
  for (size_t i = 0; i < limit; i++) {
    uint16_t slot = static_cast<uint16_t>((meta_.head + i) % SMARTRACK_RING_CAPACITY);
    size_t offset = static_cast<size_t>(slot) * sizeof(BufferedRecord);
    if (!f.seek(offset, SeekSet)) {
      break;
    }
    BufferedRecord rec{};
    if (f.read(reinterpret_cast<uint8_t*>(&rec), sizeof(BufferedRecord)) != sizeof(BufferedRecord)) {
      break;
    }
    uint32_t expectedCrc = calcCrc32(
        reinterpret_cast<const uint8_t*>(&rec),
        offsetof(BufferedRecord, crc32)
    );
    if (rec.magic == RING_RECORD_MAGIC && rec.crc32 == expectedCrc) {
      outRecords[validCount++] = rec;
    } else if (validCount == 0) {
      meta_.head = static_cast<uint16_t>((meta_.head + 1) % SMARTRACK_RING_CAPACITY);
      if (meta_.count > 0) {
        meta_.count--;
      }
      saveMeta();
    }
  }
  f.close();
  return validCount;
}

bool OfflineRingBuffer::consume(size_t consumedCount) {
  if (!mounted_) {
    return false;
  }
  size_t n = consumedCount < meta_.count ? consumedCount : meta_.count;
  meta_.head = static_cast<uint16_t>((meta_.head + n) % SMARTRACK_RING_CAPACITY);
  meta_.count = static_cast<uint16_t>(meta_.count - n);
  return saveMeta();
}

bool OfflineRingBuffer::clear() {
  if (!mounted_) {
    return false;
  }
  meta_.head = 0;
  meta_.count = 0;
  meta_.overflowCount = 0;
  return saveMeta();
}

uint32_t OfflineRingBuffer::count() const {
  return meta_.count;
}

uint32_t OfflineRingBuffer::overflowCount() const {
  return meta_.overflowCount;
}

bool OfflineRingBuffer::isMounted() const {
  return mounted_;
}
