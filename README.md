# 🍅 Hệ thống Phân loại Cà chua Tự động (AI Computer Vision & ESP32-S3)

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white)](https://www.python.org/)
[![TensorFlow](https://img.shields.io/badge/TensorFlow%20%2F%20Keras-AI%20Model-FF6F00?logo=tensorflow&logoColor=white)](https://www.tensorflow.org/)
[![OpenCV](https://img.shields.io/badge/OpenCV-Computer%20Vision-5C3EE8?logo=opencv&logoColor=white)](https://opencv.org/)
[![ESP32-S3](https://img.shields.io/badge/ESP32--S3-UART%20Control-E7352C?logo=espressif&logoColor=white)](https://www.espressif.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Hệ thống băng chuyền phân loại cà chua tự động thời gian thực kết hợp **Deep Learning (TensorFlow/Keras)** trên máy tính và **vi điều khiển ESP32-S3** điều khiển động cơ băng chuyền cùng 3 cánh tay gạt Servo.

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

- **Nhận diện AI đa khung hình (Multi-frame Averaging):** Khi cảm biến hồng ngoại phát hiện quả cà chua, băng chuyền dừng **2.0 giây** để camera lấy mẫu liên tục mỗi `0.15s` (~12 mẫu/quả) và tính trung bình xác suất nhằm đạt độ ổn định cao.
- **Phân loại 4 trạng thái cà chua:**
  - `Ripe` (Chín)
  - `Unripe` (Xanh)
  - `Old` (Già / Héo)
  - `Damaged` (Hỏng)
- **Dashboard trực quan bằng OpenCV:** Hiển thị khung quét ROI, thanh tiến trình soi 2s, độ tin cậy (`%`), trạng thái kết nối ESP32, nhật ký sự kiện và thống kê sản lượng từng khay theo thời gian thực.
- **Hỗ trợ chế độ OFFLINE:** Tự động chuyển sang chế độ xem trước AI qua webcam nếu chưa kết nối phần cứng ESP32 qua cổng COM.
- **Điều khiển & Kiểm thử thủ công:** Hỗ trợ test từng Servo, điều chỉnh tốc độ băng chuyền (`+`/`-`), tạm dừng/chạy tiếp và kiểm tra cảm biến ngay trên bàn phím.

---

## 🔄 Kiến trúc & Quy trình hoạt động

```mermaid
flowchart LR
    A[Cảm biến E18-D80NK phát hiện quả] --> B[ESP32-S3 dừng băng chuyền & gửi 'DETECT']
    B --> C[Laptop Python dừng soi 2.0s & lấy ~12 mẫu ROI 224x224]
    C --> D[Model Keras tomato_model.keras dự đoán trung bình]
    D --> E[Gửi mã nhãn '1' / '2' / '3' / '4' qua UART 115200 baud]
    E --> F[ESP32 chạy lại băng chuyền & đếm timer millis]
    F --> G[Kích hoạt Servo 1/2/3 hoặc cho đi thẳng]
```

---

## 🎯 Phân loại & Cơ cấu chấp hành

| Nhãn (Label) | Mô tả | Mã UART gửi ESP32 | Hành động Servo / Băng chuyền | Màu hiển thị |
| :--- | :--- | :---: | :--- | :--- |
| **Ripe** | Cà chua Chín | `1` | **Servo 1** gạt vào khay 1 (sau **3s**) | Cam |
| **Unripe** | Cà chua Xanh | `2` | **Servo 2** gạt vào khay 2 (sau **4s**) | Xanh lá |
| **Old** | Cà chua Già / Héo | `3` | **Servo 3** gạt vào khay 3 (sau **5s**) | Vàng |
| **Damaged** | Cà chua Hỏng | `4` | Không gạt — **Đi thẳng** cuối băng chuyền | Đỏ |

---

## 🛠 Phần cứng & Sơ đồ đấu nối

### 1. Danh sách linh kiện chính
- **Vi điều khiển:** ESP32-S3 DevKit (ZY ESP32), giao tiếp Laptop qua cáp USB UART (`115200 baud`).
- **Camera:** USB Webcam có đèn trợ sáng, lắp thẳng góc từ trên xuống tại vị trí mắt đọc cảm biến.
- **Nguồn chính:** Nguồn tổ ong **24V 5A**.
- **Mạch hạ áp:** 2x Module giảm áp DC **XL4015** (chỉnh đầu ra chuẩn **5V** bằng VOM trước khi cấp tải).
- **Driver động cơ:** Module **BTS7960** điều khiển động cơ giảm tốc DC **24V** cho băng tải PVC.
- **Cơ cấu gạt:** 3x Động cơ **Servo MG996R** (180°, bánh răng kim loại, mô-men xoắn ~11 kg·cm).
- **Cảm biến:** Cảm biến vật cản hồng ngoại **E18-D80NK**.

### 2. Bảng phân bố chân kết nối (Pinout)

| Thiết bị | Chân tín hiệu / Nguồn | Kết nối tới | Ghi chú an toàn |
| :--- | :--- | :--- | :--- |
| **BTS7960** | `B+`, `B-` / `M+`, `M-` | Nguồn 24V / Động cơ 24V | Cấp nguồn động lực 24V |
| **BTS7960** | `VCC` (Logic) | `OUT+ (5V)` XL4015 #2 | IC đệm cần 5V để đóng cắt ổn định |
| **BTS7960** | `R_EN`, `L_EN` | Chân `3.3V` ESP32 | Kích hoạt cầu H |
| **BTS7960** | `R_PWM`, `L_PWM` | `GPIO25`, `GPIO26` ESP32 | Điều khiển tốc độ PWM |
| **E18-D80NK** | `OUT` (Dây đen) | `GPIO13` ESP32 (`INPUT_PULLUP`) | **Bắt buộc** hạ áp 5V → 3.3V (cầu phân áp / Logic Level Converter) |
| **Servo 1** | Signal (Cam/Vàng) | `GPIO18` ESP32 | Nguồn 5V từ XL4015 #1 |
| **Servo 2** | Signal (Cam/Vàng) | `GPIO19` ESP32 | Nguồn 5V từ XL4015 #1 |
| **Servo 3** | Signal (Cam/Vàng) | `GPIO21` ESP32 | Nguồn 5V từ XL4015 #2 |

> [!CAUTION]
> - Luôn dùng đồng hồ VOM đo chỉnh đầu ra `OUT+` của cả 2 mạch **XL4015** đúng **5V** trước khi cắm Servo và cảm biến.
> - Tuyệt đối không cấp `5V` từ XL4015 vào chân nguồn ESP32; chỉ nối **chung mass (GND)** toàn hệ thống và cấp nguồn ESP32 qua cáp USB từ Laptop.
> - Tín hiệu `OUT` của cảm biến E18-D80NK (nuôi 5V) phải qua mạch hạ áp xuống **3.3V** trước khi đưa vào `GPIO13` để tránh cháy chip ESP32.

---

## 📡 Giao thức truyền thông UART

Cấu hình mặc định trong `dashboard_chinh_thuc.py`: `SERIAL_PORT = 'COM6'`, `BAUD_RATE = 115200`.

| Hướng truyền | Ký tự / Chuỗi | Ý nghĩa |
| :--- | :---: | :--- |
| ESP32 → Laptop | `DETECT` | Cảm biến E18 phát hiện cà chua, băng chuyền đã dừng để soi 2s |
| Laptop → ESP32 | `1`, `2`, `3`, `4` | Kết quả phân loại (`Ripe`, `Unripe`, `Old`, `Damaged`) |
| Laptop → ESP32 | `M` | Giả lập dừng băng chuyền thủ công (phím `SPACE`) |
| Laptop → ESP32 | `X`, `Y`, `Z` | Test gạt ngay Servo 1, Servo 2, Servo 3 |
| Laptop → ESP32 | `+` / `-` | Tăng / Giảm tốc độ băng chuyền (`±15`) |
| Laptop → ESP32 | `P` / `C` | Dừng hoặc chạy băng chuyền / Kiểm tra cảm biến E18 |

---

## 🚀 Cài đặt & Chạy chương trình

### 1. Tạo môi trường ảo và cài đặt thư viện

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Cài đặt thư viện cần thiết:
pip install -r requirements.txt
```

### 2. Cấu hình cổng COM & Camera
Mở tệp `dashboard_chinh_thuc.py` và chỉnh lại các hằng số nếu cần:
```python
SERIAL_PORT = 'COM6'  # Cổng COM của ESP32 trên máy của bạn
BAUD_RATE   = 115200
CAM_INDEX   = 0       # 0 = Camera mặc định, 1 = Webcam USB rời
```

### 3. Chạy Dashboard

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
doan2/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   │   └── bug_report.md
│   ├── workflows/
│   │   └── python-check.yml
│   └── PULL_REQUEST_TEMPLATE.md
├── dashboard_chinh_thuc.py    # Chương trình chính: AI Dashboard & giao tiếp UART ESP32
├── tomato_model.keras         # Mô hình Deep Learning phân loại 4 loại cà chua (224x224)
├── tomato_labels.json         # Ánh xạ chỉ số lớp (Damaged, Old, Ripe, Unripe)
├── Linh kiện dự kiến.docx     # Tài liệu chi tiết linh kiện & sơ đồ đấu nối phần cứng
├── requirements.txt           # Danh sách thư viện Python cần thiết
├── .gitignore                 # Loại trừ .venv, cache và file tạm
└── LICENSE                    # Giấy phép MIT
```
