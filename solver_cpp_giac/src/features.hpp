// Geometric features shared by offline training (ml/) and the solver's learned priors:
// one vector per piece type (rotation prior) and one per instance (configuration choice).
#pragma once
#include <array>

#include "shape.hpp"

constexpr int kTypeFeatures = 14;
constexpr int kInstFeatures = 14;

using TypeFeatures = std::array<double, kTypeFeatures>;
using InstFeatures = std::array<double, kInstFeatures>;

// Requires preprocess(): uses the search outline in the local frame (long side along x).
TypeFeatures type_features(const Instance& inst, const PieceType& t);
InstFeatures instance_features(const Instance& inst);
