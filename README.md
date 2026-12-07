# 🍅 Hệ thống Phân loại Cà chua Tự động (AI Computer Vision & ESP32)

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![TensorFlow](https://img.shields.io/badge/TensorFlow%20%2F%20Keras-AI%20Model-FF6F00?logo=tensorflow&logoColor=white)](https://www.tensorflow.org/)
[![OpenCV](https://img.shields.io/badge/OpenCV-Computer%20Vision-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)
[![PlatformIO](https://img.shields.io/badge/PlatformIO-ESP32%20Arduino-F5822A?logo=platformio&logoColor=white)](https://platformio.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Hệ thống băng chuyền phân loại cà chua tự động thời gian thực kết hợp **Deep Learning (TensorFlow/Keras)** trên máy tính và **Firmware ESP32 (PlatformIO / Arduino)** điều khiển động cơ băng chuyền **BTS7960** cùng 3 cánh tay gạt **Servo**.

---

## 📋 Mục lục

- [Tính năng chính](#-tính-năng-chính)
- [Kiến trúc & Quy trình hoạt động](#-kiến-trúc--quy-trình-hoạt-động)
- [Phân loại & Cơ cấu chấp hành](#-phân-loại--cơ-cấu-chấp-hành)
- [Phần cứng & Sơ đồ đấu nối](#-phần-cứng--sơ-đồ-đấu-nối)
- [Giao thức truyền thông UART](#-giao-thức-truyền-thông-uart)
- [Cài đặt & Chạy chương trình](#-cài-đặt--chạy-chương-trình)
- [Phím tắt điều khiển trên Dashboard](#-phím-tắt-điều-khiển-trên-dashboard)
- [Cấu trúc thư mục](#-cấu-trúc-thư-mục)

---

## ✨ Tính năng chính

### 1. Phần mềm AI Dashboard (Python + OpenCV + TensorFlow)
- **Nhận diện AI đa khung hình (Multi-frame Averaging):** Khi cảm biến hồng ngoại phát hiện quả cà chua, băng chuyền dừng **2.0 giây** để camera lấy mẫu liên tục mỗi `0.15s` (~12 mẫu/quả) và tính trung bình xác suất nhằm đạt độ ổn định cao.
- **Phân loại 4 trạng thái cà chua:** `Ripe` (Chín), `Unripe` (Xanh), `Old` (Già / Héo), `Damaged` (Hỏng).
- **Dashboard trực quan:** Hiển thị khung quét ROI, thanh tiến trình soi 2s, độ tin cậy (`%`), trạng thái kết nối ESP32, nhật ký sự kiện và thống kê sản lượng từng khay theo thời gian thực.
- **Hỗ trợ chế độ OFFLINE:** Tự động chuyển sang chế độ xem trước AI qua webcam nếu chưa kết nối phần cứng ESP32 qua cổng COM.

### 2. Firmware Vi điều khiển (`esp32-firmware/` - PlatformIO)
- **Điều khiển bất đồng bộ 100% không dùng `delay()`:** Dùng `conveyorRunMillis` tích lũy theo thời gian băng tải **thực tế chạy**, đảm bảo độ chính xác mốc gạt `3s / 4s / 5s` ngay cả khi băng chuyền dừng giữa chừng.
- **Hàng đợi đa tác vụ (`MAX_TASKS = 20`):** Cho phép nhiều quả cà chua nối tiếp nhau trên băng chuyền mà không bị mất lượt gạt.
- **Kickstart động cơ BTS7960:** Tạo xung khởi động `PWM = 230` trong `200ms` giúp thắng ma sát băng tải trước khi ổn định về tốc độ `CONVEYOR_SPEED = 115` (tinh chỉnh `60–255` trực tiếp từ bàn phím `+`/`-`).
- **Tách biệt Timer PWM:** Timer `0, 1` (`50Hz`, `500–2400 µs`) dành riêng cho `ESP32Servo`; kênh LEDC `6, 7` (`1000Hz`, 8-bit) dành riêng cho cầu H BTS7960.
- **Cơ chế an toàn & chống nhiễu:** Chống dội cảm biến `50ms`, cooldown `1200ms` và tự động chạy lại băng chuyền nếu mất phản hồi Python quá `6000ms` (`WARN:AI_TIMEOUT_RESUME`).

---

## 🔄 Kiến trúc & Quy trình hoạt động

```mermaid
flowchart LR
    A[Cảm biến E18-D80NK phát hiện quả] --> B[ESP32 dừng băng chuyền & gửi 'DETECT']
    B --> C[Laptop Python dừng soi 2.0s & lấy ~12 mẫu ROI 224x224]
    C --> D[Model Keras tomato_model.keras dự đoán trung bình]
    D --> E[Gửi mã nhãn '1' / '2' / '3' / '4' qua UART 115200 baud]
    E --> F[ESP32 Kickstart chạy lại & xếp lịch theo conveyorRunMillis]
    F --> G[Kích hoạt Servo 1/2/3 hoặc cho đi thẳng]
```

---

## 🎯 Phân loại & Cơ cấu chấp hành

| Nhãn (Label) | Mô tả | Mã UART gửi ESP32 | Hành động Servo / Băng chuyền | Phản hồi ESP32 |
| :--- | :--- | :---: | :--- | :--- |
| **Ripe** | Cà chua Chín | `1` | **Servo 1** gạt vào khay 1 (sau **3s**) | `ACK:1_RIPE_3S` |
| **Unripe** | Cà chua Xanh | `2` | **Servo 2** gạt vào khay 2 (sau **4s**) | `ACK:2_UNRIPE_4S` |
| **Old** | Cà chua Già / Héo | `3` | **Servo 3** gạt vào khay 3 (sau **5s**) | `ACK:3_OLD_5S` |
| **Damaged** | Cà chua Hỏng | `4` | Không gạt — **Đi thẳng** cuối băng chuyền | `ACK:4_DAMAGED_PASS` |

---

## 🛠 Phần cứng & Sơ đồ đấu nối

### 1. Danh sách linh kiện chính
- **Vi điều khiển:** ESP32 DevKit (`esp32dev`), giao tiếp Laptop qua cáp USB UART (`115200 baud`).
- **Camera:** USB Webcam có đèn trợ sáng, lắp thẳng góc từ trên xuống tại vị trí mắt đọc cảm biến.
- **Nguồn chính:** Nguồn tổ ong **24V 5A**.
- **Mạch hạ áp:** 2x Module giảm áp DC **XL4015** (chỉnh đầu ra chuẩn **5V** bằng VOM trước khi cấp tải).
- **Driver động cơ:** Module **BTS7960** điều khiển động cơ giảm tốc DC **24V** cho băng tải PVC.
- **Cơ cấu gạt:** 3x Động cơ **Servo 360° / MG996R** (trong firmware cấu hình đẩy `180`, thu `0`, dừng `90`).
- **Cảm biến:** Cảm biến vật cản hồng ngoại **E18-D80NK**.

### 2. Bảng phân bố chân kết nối (Pinout)

| Thiết bị | Chân tín hiệu / Nguồn | Kết nối tới ESP32 | Ghi chú an toàn |
| :--- | :--- | :--- | :--- |
| **LED báo trạng thái** | On-board LED | `GPIO2` | Sáng khi cảm biến phát hiện vật |
| **E18-D80NK** | `OUT` (Dây đen) | `GPIO13` (`INPUT_PULLUP`) | **Bắt buộc** hạ áp 5V → 3.3V (cầu phân áp / Logic Level Converter) |
| **Servo 1 (Chín)** | Signal (Cam/Vàng) | `GPIO18` | Nguồn 5V từ XL4015 #1 |
| **Servo 2 (Xanh)** | Signal (Cam/Vàng) | `GPIO19` | Nguồn 5V từ XL4015 #1 |
| **Servo 3 (Già/Héo)** | Signal (Cam/Vàng) | `GPIO21` | Nguồn 5V từ XL4015 #2 |
| **BTS7960** | `R_PWM`, `L_PWM` | `GPIO25`, `GPIO26` | Điều khiển tốc độ PWM (`LEDC` 1kHz) |
| **BTS7960** | `R_EN`, `L_EN` | Chân `3.3V` ESP32 | Kích hoạt cầu H |
| **BTS7960** | `VCC` (Logic) | `OUT+ (5V)` XL4015 #2 | IC đệm cần 5V để đóng cắt ổn định |
| **BTS7960** | `B+`, `B-` / `M+`, `M-` | Nguồn 24V / Động cơ 24V | Cấp nguồn động lực 24V |

> [!CAUTION]
> - Luôn dùng đồng hồ VOM đo chỉnh đầu ra `OUT+` của cả 2 mạch **XL4015** đúng **5V** trước khi cắm Servo và cảm biến.
> - Tuyệt đối không cấp `5V` từ XL4015 vào chân nguồn ESP32; chỉ nối **chung mass (GND)** toàn hệ thống và cấp nguồn ESP32 qua cáp USB từ Laptop.
> - Tín hiệu `OUT` của cảm biến E18-D80NK (nuôi 5V) phải qua mạch hạ áp xuống **3.3V** trước khi đưa vào `GPIO13` để tránh cháy chip ESP32.

---

## 📡 Giao thức truyền thông UART

Cấu hình mặc định: `COM6`, `115200 baud`.

| Hướng truyền | Ký tự / Chuỗi | Ý nghĩa |
| :--- | :---: | :--- |
| ESP32 → Laptop | `READY\|SPEED:115\|E18:...` | Thông báo khởi động thành công |
| ESP32 → Laptop | `DETECT` | Cảm biến E18 phát hiện cà chua, băng chuyền đã dừng để soi 2s |
| ESP32 → Laptop | `PUSHING:SERVO_x` / `DONE:SERVO_x` | Trạng thái thanh đẩy đang gạt và hoàn tất thu về |
| Laptop → ESP32 | `1`, `2`, `3`, `4` | Kết quả phân loại (`Ripe`, `Unripe`, `Old`, `Damaged`) |
| Laptop → ESP32 | `M` | Giả lập dừng băng chuyền thủ công để soi 2s (`SPACE`) |
| Laptop → ESP32 | `X`, `Y`, `Z` | Test gạt ngay Servo 1, Servo 2, Servo 3 |
| Laptop → ESP32 | `+` / `-` | Tăng / Giảm tốc độ băng chuyền (`±15`, giới hạn `60–255`) |
| Laptop → ESP32 | `P` / `C` | Tạm dừng hoặc chạy băng chuyền / Kiểm tra cảm biến E18 |

---

## 🚀 Cài đặt & Chạy chương trình

### Phần 1: Nạp Firmware lên ESP32 (PlatformIO)

1. Mở thư mục `esp32-firmware/` bằng **VS Code + PlatformIO IDE** (hoặc dùng PlatformIO CLI).
2. Kiểm tra lại cổng COM trong `esp32-firmware/platformio.ini` (mặc định `COM6`).
3. Build và Upload firmware lên ESP32:
   ```bash
   cd esp32-firmware
   pio run --target upload
   ```
   *(Lưu ý: Đóng Serial Monitor trước khi chạy Python Dashboard để tránh xung đột cổng COM).*

### Phần 2: Chạy AI Dashboard trên Laptop (Python)

1. Tạo môi trường ảo và cài đặt thư viện:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Kiểm tra cấu hình `SERIAL_PORT` (`'COM6'`) và `CAM_INDEX` (`0`) trong `dashboard_chinh_thuc.py`.
3. Khởi chạy Dashboard:
   ```bash
   python dashboard_chinh_thuc.py
   ```

---

## ⌨ Phím tắt điều khiển trên Dashboard

| Phím | Chức năng |
| :---: | :--- |
| `SPACE` | Giả lập cảm biến dừng băng chuyền & soi AI trong 2 giây |
| `1` / `2` / `3` | Test đẩy ngay **Servo 1 / Servo 2 / Servo 3** |
| `+` / `-` | Tăng / Giảm tốc độ băng chuyền |
| `P` | Tạm dừng / Chạy tiếp băng chuyền |
| `C` | Kiểm tra trạng thái cảm biến E18-D80NK |
| `R` | Reset bộ đếm sản lượng về 0 |
| `Q` | Thoát chương trình |

---

## 📂 Cấu trúc thư mục

```text
tomato-sorting-ai-esp32/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   └── bug_report.md
│   └── PULL_REQUEST_TEMPLATE.md
├── esp32-firmware/                # Dự án PlatformIO điều khiển ESP32
│   ├── include/
│   ├── lib/
│   ├── src/
│   │   └── main.cpp               # Firmware: State machine, BTS7960, Servo, E18, UART
│   ├── test/
│   └── platformio.ini             # Cấu hình board esp32dev & thư viện ESP32Servo
├── dashboard_chinh_thuc.py        # Chương trình chính: AI Dashboard & giao tiếp UART
├── tomato_model.keras             # Mô hình Deep Learning phân loại 4 loại cà chua (224x224)
├── tomato_labels.json             # Ánh xạ chỉ số lớp (Damaged, Old, Ripe, Unripe)
├── Linh kiện dự kiến.docx         # Tài liệu chi tiết linh kiện & sơ đồ đấu nối phần cứng
├── requirements.txt               # Danh sách thư viện Python cần thiết
├── .gitignore                     # Loại trừ .venv, .pio, cache và file tạm
└── LICENSE                        # Giấy phép MIT
```
