#include "learned.hpp"

#include <algorithm>
#include <cmath>
#include <string>

#include "features.hpp"

namespace {

struct Node {
  int f;       // feature index, -1 for a leaf
  double thr;  // split threshold (go left when x <= thr), or the leaf value
  int l, r;
};

#include "ml_trees.inc"

static_assert(kRotNumFeatures == kTypeFeatures, "ml_trees.inc is stale: retrain with ml/train.py");
static_assert(kCfgNumFeatures == kInstFeatures + kNumConfigs, "ml_trees.inc is stale: retrain with ml/train.py");

double eval_forest(const Node* nodes, const int* roots, int n_trees, const double* x) {
  double s = 0;
  for (int t = 0; t < n_trees; ++t) {
    int k = roots[t];
    while (nodes[k].f >= 0) k = x[nodes[k].f] <= nodes[k].thr ? nodes[k].l : nodes[k].r;
    s += nodes[k].thr;
  }
  return s;
}

// Single source of the configurations; ml/gen_data.py passes their names (harness cfg=NAME).
const char* const kNames[kNumConfigs] = {"base", "fine", "coarse", "local", "patient"};

}  // namespace

void apply_rotation_prior(Instance& inst) {
  for (PieceType& t : inst.types) {
    if (t.circle) continue;
    const TypeFeatures f = type_features(inst, t);
    const double raw = eval_forest(kRotNodes, kRotRoots, kRotTrees, f.data());
    // Clamped so that both orientations keep being explored.
    const double ph = std::clamp(1.0 / (1.0 + std::exp(-raw)), 0.1, 0.9);
    t.rot_w[0] = t.rot_w[2] = 0.5 * ph;
    t.rot_w[1] = t.rot_w[3] = 0.5 * (1.0 - ph);
  }
}

int choose_config(const Instance& inst, double* predicted_gain) {
  const InstFeatures f = instance_features(inst);
  double x[kInstFeatures + kNumConfigs];
  std::copy(f.begin(), f.end(), x);
  double gain[kNumConfigs] = {0.0};  // predicted density gain over base
  for (int c = 1; c < kNumConfigs; ++c) {
    std::fill(x + kInstFeatures, x + kInstFeatures + kNumConfigs, 0.0);
    x[kInstFeatures + c] = 1.0;
    gain[c] = eval_forest(kCfgNodes, kCfgRoots, kCfgTrees, x);
  }
  // Default: the best fixed config on the training files. The model may override it only when it
  // predicts a clear win, and only if that policy beat the default on the validation files.
  int best = kCfgDefault;
  if (kCfgUseModel)
    for (int c = 0; c < kNumConfigs; ++c)
      if (gain[c] > gain[best] + kCfgMargin && gain[c] > gain[kCfgDefault] + kCfgMargin) best = c;
  if (predicted_gain) *predicted_gain = gain[best];
  return best;
}

const char* config_name(int c) { return c >= 0 && c < kNumConfigs ? kNames[c] : "?"; }

int config_index(const std::string& name) {
  for (int c = 0; c < kNumConfigs; ++c)
    if (name == kNames[c]) return c;
  return -1;
}

void apply_config(int c, PrepParams& pp, SearchParams& sp) {
  switch (c) {
    case 1:  // fine (24 poles: +0.43 pp block density over 12 on 40 holdout files; 32 equal, 48 worse)
      pp.simplify_frac = 0.001;
      pp.max_poles = 24;
      break;
    case 2:  // coarse
      pp.simplify_frac = 0.008;
      break;
    case 3:  // local
      sp.container_samples = 25;
      sp.focused_samples = 50;
      break;
    case 4:  // patient
      sp.sep_no_improve = 200;
      sp.shrink_init = 0.005;
      break;
    default:
      break;
  }
}
