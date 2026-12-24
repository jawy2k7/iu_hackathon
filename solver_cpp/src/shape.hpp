// Problem instance and per-piece-type preprocessing (search outline, poles, feasible rotations).
#pragma once
#include <memory>
#include <string>
#include <vector>

#include "geom.hpp"
#include "nfp.hpp"

// Outlines may overhang the sheet/container by 1e-7 mm (the checker accepts 1e-6).
constexpr double kEdge = -1e-7;

struct Pole {
  Vec c;
  double r;
};

struct AxisTemplate {
  static constexpr size_t kFastPoles = 32;
  Poly pts;
  std::vector<Box> edge_boxes;
  std::vector<Pole> poles;
  int n_poles = 0;
  alignas(32) float px[kFastPoles]{};
  alignas(32) float py[kFastPoles]{};
  alignas(32) float pr[kFastPoles]{};
  Box box{};
  std::shared_ptr<const NfpTable> nfp;  // vùng va chạm tính sẵn với các khuôn cùng bảng (không có: thử trực tiếp)
  int nfp_id = -1;
  double hull = 0;  // diện tích bao lồi (attach_nfp điền)
};

struct PieceType {
  std::string id;
  int qty = 1;
  bool circle = false;
  double radius = 0;
  Poly orig;            // input vertices in input order (output must keep this order)
  Vec centroid;         // area centroid of the input polygon
  double theta0 = 0;    // local frame = Rot(theta0) * (input - centroid)
  double base_angle = 1e30;  // góc gốc chọn sẵn (vô hạn: theo khung bao nhỏ nhất)
  bool locked_tilt = false;  // true when grainline cap locked this piece to exact 0/90/180/270°
  double area = 0;      // exact area of the piece
  int rots = 0;         // góc được phép: 0 = như cũ, 1 = chỉ 0 độ, 2 = chỉ 0/180 độ (so với tọa độ đầu vào)
  double kerf_area = 0; // proven lower bound on Minkowski dilation by g/2 = 0.5 mm
  double perim = 0;
  double size = 0;      // diameter of the local search outline (step-size scale)
  Poly search;          // CCW outline in the local frame that contains the original piece
  std::vector<Pole> poles;          // circles in the local frame (overlap proxy), largest first
  bool poles_inside = false;        // every pole lies inside `search` (overlapping poles imply a collision)
  std::vector<double> fit_angles;   // local-frame rotations whose bounding box fits the sheet
  bool fit_axis[4] = {false, false, false, false};  // fits at 0, 90, 180, 270 degrees
  double rot_w[4] = {0.35, 0.15, 0.35, 0.15};       // sampling weights of the axis rotations
  AxisTemplate axis[4];             // pre-rotated search outline + poles + edge boxes at 0, 90, 180, 270 deg
};

// Khuôn hình (đỉnh, hộp cạnh, cực) của mảnh đã xoay với cos = c, sin = s.
void fill_template(const PieceType& t, double c, double s, AxisTemplate& a);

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
  double max_tilt_deg = 90.0;    // MBR grainline tilt limit in degrees (>= 45 = unrestricted)
  bool strict_tilt = false;      // true: tilt < max_tilt_deg (duoi5); false: tilt <= max_tilt_deg (duoi8)
  double clamp_tilt_deg = 16.0;  // pieces in (max_tilt_deg, clamp_tilt_deg] clamp toward MBR at max_tilt_deg
};

// Signed offset (rad) from the nearest multiple of pi/2, in (-pi/4, +pi/4].
double signed_axis_offset(double phi);
// Unsigned angular deviation (rad) from the nearest multiple of pi/2, in [0, pi/4].
double axis_deviation(double phi);

Instance load_instance(const std::string& path);
void preprocess(Instance& inst, const PrepParams& pp);
// Bỏ mọi góc không được phép theo t.rots (không làm gì khi rots = 0 hoặc hình tròn).
void limit_rotations(PieceType& t);
Poly simplify_outer(const Poly& ccw, double area_budget);
// Search-only type from a ready outline (e.g. a pair or spoon stack): t.centroid and t.theta0 receive
// the frame change local = Rot(theta0) * (p - centroid); poles and feasible rotations are computed.
// When forced_theta0 is finite, it overrides the automatic orientation; otherwise keep_orientation=true
// restricts t.theta0 to {0, pi/2} so constituent pieces keep their exact axial deviation.
void prep_outline(PieceType& t, Poly outline, const Instance& inst, const PrepParams& pp,
                  double forced_theta0 = 1e30, bool keep_orientation = false);
double outline_mbr_angle(const Poly& outline);
// Diện tích vải một mảnh chiếm khi xếp thành hàng dài, hình xoay góc th: hàng xuôi xen hàng ngược (quay 180 độ) hoặc cùng chiều, lấy cách khít hơn.
double row_cell(const Poly& p, double th);
void outline_box(const Poly& p, double th, double& w, double& h);  // khung bao của hình xoay góc th
