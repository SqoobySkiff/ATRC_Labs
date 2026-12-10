#ifndef SMARTRACK_DSP_PIPELINE_H
#define SMARTRACK_DSP_PIPELINE_H

#include "app_types.h"

class CellDspPipeline {
 public:
  void reset(uint16_t baselineMm);
  void setCalibrating(bool active);
  DspOutput process(
      const SensorSample& sample,
      const CellConfig& cfg,
      float emaAlpha,
      uint32_t nowMs
  );
  CellState getStableState() const;
  uint16_t getLastStableDistanceMm() const;
  static bool computeCalibrationStats(
      const uint16_t* samples,
      size_t count,
      uint16_t& outMeanMm,
      float& outSigmaMm
  );

 private:
  uint16_t computeMedian();
  float computeRollingSigma() const;

  uint16_t medianBuf_[SMARTRACK_MEDIAN_WINDOW] = {0};
  uint8_t medianCount_ = 0;
  uint8_t medianWriteIdx_ = 0;

  bool emaInitialized_ = false;
  float emaValue_ = 0.0f;

  uint16_t sigmaBuf_[SMARTRACK_SIGMA_WINDOW] = {0};
  uint8_t sigmaCount_ = 0;
  uint8_t sigmaWriteIdx_ = 0;

  CellState stableState_ = CellState::EMPTY;
  CellState pendingState_ = CellState::EMPTY;
  bool hasPending_ = false;
  uint32_t pendingSinceMs_ = 0;
  uint16_t lastStableDistanceMm_ = 300;
  uint8_t faultStreak_ = 0;
  bool calibrating_ = false;
};

#endif
