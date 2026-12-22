// Windows 11 có thể tự bóp tốc độ (EcoQoS) một tiến trình chạy nền và dồn nó vào nhân tiết kiệm điện.
// Hàm này xin chạy hết tốc độ cho riêng tiến trình nest; không đổi cài đặt hệ thống, hệ điều hành khác thì bỏ qua.
#include "win_qos.hpp"

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>

bool full_speed() {
  struct {
    ULONG version, control_mask, state_mask;
  } st = {1, 0x1, 0};  // PROCESS_POWER_THROTTLING_STATE: điều khiển EXECUTION_SPEED, trạng thái 0 = tắt bóp
  using Fn = BOOL(WINAPI*)(HANDLE, int, LPVOID, DWORD);
  // tìm hàm lúc chạy để vẫn dịch và chạy được trên Windows cũ
  const FARPROC p = GetProcAddress(GetModuleHandleA("kernel32.dll"), "SetProcessInformation");
  if (!p) return false;
  constexpr int kProcessPowerThrottling = 4;
  return reinterpret_cast<Fn>(reinterpret_cast<void*>(p))(GetCurrentProcess(), kProcessPowerThrottling, &st, sizeof st) != 0;
}
#else
bool full_speed() { return true; }
#endif
