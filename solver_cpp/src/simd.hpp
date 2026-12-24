// Thử một hộp bao với 8 hộp liền nhau bằng một lệnh so sánh. Viết tay vì g++ 13 không tự véc-tơ hóa được vòng này
// (từng tốn 130 lệnh cho 8 hộp, gần nửa thời gian của một phép thử vị trí).
#pragma once
#if defined(__AVX__) || defined(__SSE2__)
#include <immintrin.h>
#endif
// Trên Windows g++ cất thanh ghi 32 byte vào ngăn xếp chỉ căn 16 byte rồi sập (lỗi GCC 54412), nên ở đó dùng hai lệnh 16 byte.
#if defined(__AVX__) && !defined(_WIN32)
#define QUET_AVX 1
#endif

constexpr int kLane = 8;

struct FlatQuery {
  float x0, y0, x1, y1;
};

// Bit k bật nếu hộp thứ k (x0[k], y0[k], x1[k], y1[k]) chạm hộp q.
inline unsigned touch_mask(const FlatQuery& q, const float* x0, const float* y0, const float* x1, const float* y1) {
#if defined(QUET_AVX)
  const __m256 h = _mm256_and_ps(_mm256_cmp_ps(_mm256_loadu_ps(x1), _mm256_set1_ps(q.x0), _CMP_GE_OQ),
                                 _mm256_cmp_ps(_mm256_loadu_ps(x0), _mm256_set1_ps(q.x1), _CMP_LE_OQ));
  const __m256 v = _mm256_and_ps(_mm256_cmp_ps(_mm256_loadu_ps(y1), _mm256_set1_ps(q.y0), _CMP_GE_OQ),
                                 _mm256_cmp_ps(_mm256_loadu_ps(y0), _mm256_set1_ps(q.y1), _CMP_LE_OQ));
  return static_cast<unsigned>(_mm256_movemask_ps(_mm256_and_ps(h, v)));
#elif defined(__SSE2__)
  unsigned m = 0;
  for (int k = 0; k < kLane; k += 4) {
    const __m128 h = _mm_and_ps(_mm_cmpge_ps(_mm_loadu_ps(x1 + k), _mm_set1_ps(q.x0)), _mm_cmple_ps(_mm_loadu_ps(x0 + k), _mm_set1_ps(q.x1)));
    const __m128 v = _mm_and_ps(_mm_cmpge_ps(_mm_loadu_ps(y1 + k), _mm_set1_ps(q.y0)), _mm_cmple_ps(_mm_loadu_ps(y0 + k), _mm_set1_ps(q.y1)));
    m |= static_cast<unsigned>(_mm_movemask_ps(_mm_and_ps(h, v))) << k;
  }
  return m;
#else
  unsigned m = 0;
  for (int k = 0; k < kLane; ++k) m |= static_cast<unsigned>((x1[k] >= q.x0) & (x0[k] <= q.x1) & (y1[k] >= q.y0) & (y0[k] <= q.y1)) << k;
  return m;
#endif
}

// Như trên nhưng chỉ một trục: đoạn [b0[k], b1[k]] chạm [c0, c1].
inline unsigned touch_mask(float c0, float c1, const float* b0, const float* b1) {
#if defined(QUET_AVX)
  return static_cast<unsigned>(_mm256_movemask_ps(_mm256_and_ps(_mm256_cmp_ps(_mm256_loadu_ps(b1), _mm256_set1_ps(c0), _CMP_GE_OQ),
                                                                _mm256_cmp_ps(_mm256_loadu_ps(b0), _mm256_set1_ps(c1), _CMP_LE_OQ))));
#elif defined(__SSE2__)
  unsigned m = 0;
  for (int k = 0; k < kLane; k += 4)
    m |= static_cast<unsigned>(_mm_movemask_ps(_mm_and_ps(_mm_cmpge_ps(_mm_loadu_ps(b1 + k), _mm_set1_ps(c0)), _mm_cmple_ps(_mm_loadu_ps(b0 + k), _mm_set1_ps(c1))))) << k;
  return m;
#else
  unsigned m = 0;
  for (int k = 0; k < kLane; ++k) m |= static_cast<unsigned>((b1[k] >= c0) & (b0[k] <= c1)) << k;
  return m;
#endif
}
