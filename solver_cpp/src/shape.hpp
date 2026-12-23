// Problem instance and per-piece-type preprocessing (search outline, poles, feasible rotations).
#pragma once
#include <algorithm>
#include <string>
#include <vector>

#include "geom.hpp"

// Outlines may overhang the sheet/container by 1e-7 mm (the checker accepts 1e-6).
constexpr double kEdge = -1e-7;

// Pole lists up to this length take the fast path of overlap_proxy().
constexpr int kMaxPoles = 32;

struct Pole {
  Vec c;
  double r;
};

struct PieceType {
  std::string id;
  int orig_index = 0;   // 0-based index in input JSON pieces array (for web piece_ref A,B,...)
  int qty = 1;
  bool circle = false;
  double radius = 0;
  double max_radius = 0;  // max distance from centroid to orig vertices (or radius for circle)
  Poly orig;            // input vertices in input order (output must keep this order)
  Vec centroid;         // area centroid of the input polygon
  double theta0 = 0;    // local frame = Rot(theta0) * (input - centroid)
  double area = 0;      // exact area of the piece
  double perim = 0;
  double size = 0;      // diameter of the local search outline (step-size scale)
  Poly search;          // CCW outline in the local frame that contains the original piece
  std::vector<Pole> poles;          // circles in the local frame (overlap proxy), largest first
  bool poles_inside = false;        // every pole lies inside `search` (overlapping poles imply a collision)
  std::vector<double> fit_angles;   // local-frame rotations whose bounding box fits the sheet
  bool fit_axis[4] = {false, false, false, false};  // fits at 0, 90, 180, 270 degrees
  double rot_w[4] = {0.35, 0.15, 0.35, 0.15};       // sampling weights of the axis rotations
  // World rotations (degrees CCW, [0,360), sorted, distinct) this piece may take; empty = the global
  // rotation mode. Angles are those of "rotation" in the output. Never set for circles.
  std::vector<double> allowed_angles;
  int match_group = -1;  // pieces of one group keep the same phase on the fabric pattern; -1 = free
};

struct Placed {  // world-frame geometry of one item; new fields: update transform_shape, translated, world_original
  bool circle = false;
  bool poles_inside = false;
  double r = 0;
  Vec o{0, 0};             // centre and radius of a circle that contains the outline;
  double bound_r = 1e100;  // the default (never rejects, avoids overflow in reach^2) serves untyped outlines
  Poly pts;
  std::vector<Pole> poles;
  Box box{};
};

struct Instance {
  double L = 0, W = 0;
  std::string source_name;    // basename of input JSON file (for web piece_ref)
  std::vector<PieceType> types;
  double set_area = 0;
  int pieces_per_set = 0;
  int demand_sets = 0;        // MR2: "demands": {"sets": N} or N
  bool min_length = false;    // MR2: "objective": "min_length"
  bool has_piece_angles = false;  // some piece has its own allowed_angles
  // Forbidden zones of the fabric, world frame. Outlines come from the input; preprocess() adds the poles.
  std::vector<Placed> defects;
  double defect_gap = 0;          // requested distance to the zones (mm)
  // Fabric pattern (stripes/plaid): pieces of one match_group must have equal tx mod repeat_x and
  // ty mod repeat_y, within repeat_tol. A period of 0 leaves that axis free.
  double repeat_x = 0, repeat_y = 0, repeat_tol = 0;
  int num_match_groups = 0;

  bool has_pattern_repeat() const {
    return num_match_groups > 0 && (repeat_x > 0 || repeat_y > 0);
  }
  double search_defect_gap() const { return std::max(defect_gap, 1e-2); }
  double verify_defect_gap() const { return std::max(defect_gap - 1e-7, 1e-4); }
};

struct PrepParams {
  double simplify_frac = 0.003;  // area each search outline may grow by, relative to the piece area
  int max_poles = 8;
  double pole_stop_frac = 0.20;  // stop adding poles below pole_stop_frac * poles[0].r
  int tip_poles = 0;             // extra poles (after the greedy ones) on the farthest uncovered points
};

Instance load_instance(const std::string& path);
// Overrides allowed_angles by piece id: {"ID": [deg, ...]} or {"pieces": {"ID": {"allowed_angles": [...]}}}.
// Returns the ids in the file that match no piece of the instance.
std::vector<std::string> load_piece_rules(Instance& inst, const std::string& path);
// Replaces the defects by those of a file: [zone, ...] or {"defects": [zone, ...], "defect_gap": g}.
void load_defects(Instance& inst, const std::string& path);
// Degrees reduced to [0,360), sorted, duplicates within 1e-6 degree dropped.
std::vector<double> normalize_angles(std::vector<double> deg);
void preprocess(Instance& inst, const PrepParams& pp);
Poly simplify_outer(const Poly& ccw, double area_budget);
// Search-only type from a ready outline (e.g. a pair of pieces): t.centroid and t.theta0 receive the
// frame change local = Rot(theta0) * (p - centroid); poles and feasible rotations are computed.
void prep_outline(PieceType& t, Poly outline, const Instance& inst, const PrepParams& pp);
