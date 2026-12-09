// Problem instance and per-piece-type preprocessing (search outline, poles, feasible rotations).
#pragma once
#include <string>
#include <vector>

#include "geom.hpp"

// Outlines may overhang the sheet/container by 1e-7 mm (the checker accepts 1e-6).
constexpr double kEdge = -1e-7;

struct Pole {
  Vec c;
  double r;
};

struct PieceType {
  std::string id;
  int qty = 1;
  bool circle = false;
  double radius = 0;
  Poly orig;            // input vertices in input order (output must keep this order)
  Vec centroid;         // area centroid of the input polygon
  double theta0 = 0;    // local frame = Rot(theta0) * (input - centroid)
  double area = 0;      // exact area of the piece
  double perim = 0;
  double size = 0;      // diameter of the local search outline (step-size scale)
  Poly search;          // CCW outline in the local frame that contains the original piece
  std::vector<Pole> poles;          // inscribed circles in the local frame (overlap proxy)
  std::vector<double> fit_angles;   // local-frame rotations whose bounding box fits the sheet
  bool fit_axis[4] = {false, false, false, false};  // fits at 0, 90, 180, 270 degrees
};

struct Instance {
  double L = 0, W = 0;
  std::vector<PieceType> types;
  double set_area = 0;
  int pieces_per_set = 0;
};

struct PrepParams {
  double simplify_frac = 0.003;  // area each search outline may grow by, relative to the piece area
  int max_poles = 8;
};

Instance load_instance(const std::string& path);
void preprocess(Instance& inst, const PrepParams& pp);
Poly simplify_outer(const Poly& ccw, double area_budget);
