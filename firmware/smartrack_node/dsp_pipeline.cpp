#include "dsp_pipeline.h"

#include <math.h>
#include <stdlib.h>

void CellDspPipeline::reset(uint16_t baselineMm) {
  medianCount_ = 0;
  medianWriteIdx_ = 0;
  emaInitialized_ = false;
  emaValue_ = static_cast<float>(baselineMm);
  sigmaCount_ = 0;
  sigmaWriteIdx_ = 0;
  stableState_ = CellState::EMPTY;
  pendingState_ = CellState::EMPTY;
  hasPending_ = false;
  pendingSinceMs_ = 0;
  lastStableDistanceMm_ = baselineMm;
  faultStreak_ = 0;
  calibrating_ = false;
}

void CellDspPipeline::setCalibrating(bool active) {
  calibrating_ = active;
  if (active) {
    hasPending_ = false;
  }
}

uint16_t CellDspPipeline::computeMedian() {
  uint16_t sorted[SMARTRACK_MEDIAN_WINDOW];
  uint8_t n = medianCount_;
  for (uint8_t i = 0; i < n; i++) {
    sorted[i] = medianBuf_[i];
  }
  for (uint8_t i = 1; i < n; i++) {
    uint16_t key = sorted[i];
    int8_t j = static_cast<int8_t>(i) - 1;
    while (j >= 0 && sorted[j] > key) {
      sorted[j + 1] = sorted[j];
      j--;
    }
    sorted[j + 1] = key;
  }
  return sorted[n / 2];
}

float CellDspPipeline::computeRollingSigma() const {
  if (sigmaCount_ < 2) {
    return 0.0f;
  }
  double sum = 0.0;
  for (uint8_t i = 0; i < sigmaCount_; i++) {
    sum += static_cast<double>(sigmaBuf_[i]);
  }
  double mean = sum / static_cast<double>(sigmaCount_);
  double sqSum = 0.0;
  for (uint8_t i = 0; i < sigmaCount_; i++) {
    double diff = static_cast<double>(sigmaBuf_[i]) - mean;
    sqSum += diff * diff;
  }
  return static_cast<float>(sqrt(sqSum / static_cast<double>(sigmaCount_ - 1)));
}

DspOutput CellDspPipeline::process(
    const SensorSample& sample,
    const CellConfig& cfg,
    float emaAlpha,
    uint32_t nowMs
) {
  DspOutput out{};
  out.prevState = stableState_;
  out.prevDistanceMm = lastStableDistanceMm_;
  out.signalQuality = sample.signalQuality;

  if (!sample.valid) {
    if (faultStreak_ < 255) {
      faultStreak_++;
    }
    out.valid = false;
    out.sensorError = (faultStreak_ >= 5);
    out.state = out.sensorError ? CellState::SENSOR_ERROR : stableState_;
    out.sigmaMm = computeRollingSigma();
    return out;
  }

  faultStreak_ = 0;
  out.valid = true;
  out.rawMm = sample.rawMm;

  medianBuf_[medianWriteIdx_] = sample.rawMm;
  medianWriteIdx_ = static_cast<uint8_t>((medianWriteIdx_ + 1) % SMARTRACK_MEDIAN_WINDOW);
  if (medianCount_ < SMARTRACK_MEDIAN_WINDOW) {
    medianCount_++;
  }

  uint16_t medianMm = computeMedian();
  out.medianMm = medianMm;

  if (!emaInitialized_) {
    emaValue_ = static_cast<float>(medianMm);
    emaInitialized_ = true;
  } else if (fabsf(static_cast<float>(medianMm) - emaValue_) >= static_cast<float>(cfg.thresholdDeltaMm)) {
    emaValue_ = static_cast<float>(medianMm);
  } else {
    emaValue_ = emaAlpha * static_cast<float>(medianMm) + (1.0f - emaAlpha) * emaValue_;
  }
  uint16_t filteredMm = static_cast<uint16_t>(lroundf(emaValue_));
  out.filteredMm = filteredMm;

  sigmaBuf_[sigmaWriteIdx_] = sample.rawMm;
  sigmaWriteIdx_ = static_cast<uint8_t>((sigmaWriteIdx_ + 1) % SMARTRACK_SIGMA_WINDOW);
  if (sigmaCount_ < SMARTRACK_SIGMA_WINDOW) {
    sigmaCount_++;
  }
  out.sigmaMm = computeRollingSigma();

  out.estimatedHeightMm = cfg.baselineMm > filteredMm ? (cfg.baselineMm - filteredMm) : 0;

  if (calibrating_) {
    out.state = CellState::CALIBRATING;
    return out;
  }

  uint16_t enterThresh = cfg.baselineMm > cfg.thresholdDeltaMm ? (cfg.baselineMm - cfg.thresholdDeltaMm) : 0;
  uint16_t exitThresh = enterThresh + cfg.hysteresisMm;
  if (exitThresh > cfg.baselineMm) {
    exitThresh = cfg.baselineMm;
  }

  CellState candidate = stableState_;
  if (stableState_ == CellState::EMPTY && filteredMm <= enterThresh) {
    candidate = CellState::OCCUPIED;
  } else if (stableState_ == CellState::OCCUPIED && filteredMm >= exitThresh) {
    candidate = CellState::EMPTY;
  }

  if (candidate != stableState_) {
    if (!hasPending_ || pendingState_ != candidate) {
      hasPending_ = true;
      pendingState_ = candidate;
      pendingSinceMs_ = nowMs;
    } else if ((nowMs - pendingSinceMs_) >= cfg.debounceMs) {
      uint32_t heldMs = nowMs - pendingSinceMs_;
      CellState oldState = stableState_;
      uint16_t oldDistance = lastStableDistanceMm_;
      stableState_ = candidate;
      lastStableDistanceMm_ = filteredMm;
      hasPending_ = false;
      out.stateChanged = true;
      out.prevState = oldState;
      out.prevDistanceMm = oldDistance;
      out.stabilizationMs = heldMs;
    }
  } else {
    hasPending_ = false;
    lastStableDistanceMm_ = filteredMm;
  }

  out.isSettling = hasPending_;
  out.state = stableState_;
  return out;
}

CellState CellDspPipeline::getStableState() const {
  return stableState_;
}

uint16_t CellDspPipeline::getLastStableDistanceMm() const {
  return lastStableDistanceMm_;
}

bool CellDspPipeline::computeCalibrationStats(
    const uint16_t* samples,
    size_t count,
    uint16_t& outMeanMm,
    float& outSigmaMm
) {
  if (samples == nullptr || count < SMARTRACK_CALIB_MIN_VALID) {
    return false;
  }
  double sum = 0.0;
  for (size_t i = 0; i < count; i++) {
    sum += static_cast<double>(samples[i]);
  }
  double mean = sum / static_cast<double>(count);
  double sqSum = 0.0;
  for (size_t i = 0; i < count; i++) {
    double diff = static_cast<double>(samples[i]) - mean;
    sqSum += diff * diff;
  }
  double sigma = sqrt(sqSum / static_cast<double>(count - 1));
  long roundedMean = lround(mean);
  if (roundedMean < 50 || roundedMean > 2000 || sigma > SMARTRACK_CALIB_MAX_SIGMA_MM) {
    return false;
  }
  outMeanMm = static_cast<uint16_t>(roundedMean);
  outSigmaMm = static_cast<float>(sigma);
  return true;
}
