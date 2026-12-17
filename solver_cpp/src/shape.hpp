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

struct AxisPose {
  Poly pts;
  std::vector<Pole> poles;
  Box box{};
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
  double kerf_area = 0; // proven lower bound on Minkowski dilation by g/2 = 0.5 mm
  double perim = 0;
  double size = 0;      // diameter of the local search outline (step-size scale)
  Poly search;          // CCW outline in the local frame that contains the original piece
  std::vector<Pole> poles;          // circles in the local frame (overlap proxy), largest first
  bool poles_inside = false;        // every pole lies inside `search` (overlapping poles imply a collision)
  AxisPose axis[4];                 // precomputed local geometry at 0, 90, 180, 270 deg
  std::vector<double> fit_angles;   // local-frame rotations whose bounding box fits the sheet
  bool fit_axis[4] = {false, false, false, false};  // fits at 0, 90, 180, 270 degrees
  double rot_w[4] = {0.35, 0.15, 0.35, 0.15};       // sampling weights of the axis rotations
};

struct Instance {
  double L = 0, W = 0;
  std::vector<PieceType> types;
  double set_area = 0;
  double set_kerf_area = 0;
  int pieces_per_set = 0;
};

struct PrepParams {
  double simplify_frac = 0.003;  // area each search outline may grow by, relative to the piece area
  int max_poles = 8;
  double max_tilt_deg = 8.0;     // max deviation from 0/90/180/270 deg (<0 or >=45: unrestricted)
};

// Signed offset (rad) from the nearest multiple of pi/2, in (-pi/4, +pi/4].
double signed_axis_offset(double phi);
// Unsigned angular deviation (rad) from the nearest multiple of pi/2, in [0, pi/4].
double axis_deviation(double phi);

Instance load_instance(const std::string& path);
void preprocess(Instance& inst, const PrepParams& pp);
Poly simplify_outer(const Poly& ccw, double area_budget);
// Search-only type from a ready outline (e.g. a pair of pieces): t.centroid and t.theta0 receive the
// frame change local = Rot(theta0) * (p - centroid); poles and feasible rotations are computed.
// When keep_orientation is true, t.theta0 is restricted to {0, pi/2} so constituent pieces keep
// their exact axial deviation (needed for the max_tilt_deg constraint).
void prep_outline(PieceType& t, Poly outline, const Instance& inst, const PrepParams& pp,
                  bool keep_orientation = false);
