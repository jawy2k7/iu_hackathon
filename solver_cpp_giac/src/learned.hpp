// Learned priors: LightGBM models trained offline by ml/train.py, compiled in as plain tree arrays
// (src/ml_trees.inc), so the solver has no runtime dependency.
#pragma once
#include <string>

#include "search.hpp"

constexpr int kNumConfigs = 5;

// Sets rot_w of every non-circle type from the rotation model (long side along / across the sheet).
void apply_rotation_prior(Instance& inst);
// Config to use: the best fixed one on train, or the model's pick when it predicts a clear win.
int choose_config(const Instance& inst, double* predicted_gain);
const char* config_name(int c);
int config_index(const std::string& name);  // -1 if unknown
void apply_config(int c, PrepParams& pp, SearchParams& sp);
