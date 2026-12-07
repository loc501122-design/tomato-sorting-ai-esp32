import os
import cv2
import json
import time
import serial
import numpy as np
import tensorflow as tf
from datetime import datetime

# =========================================================================
# 1. CẤU HÌNH HỆ THỐNG
# =========================================================================
SERIAL_PORT      = 'COM6'  # Khớp với cổng COM của ZY ESP32
BAUD_RATE        = 115200
CAM_INDEX        = 0       # 0 = Camera mặc định, đổi thành 1 nếu dùng Webcam USB rời
INSPECT_DURATION = 2.0     # Thời gian dừng băng chuyền để Camera nhìn & dự đoán (2 giây)
SAMPLE_INTERVAL  = 0.15    # Lấy mẫu nhận diện mỗi 0.15s trong suốt 2 giây (~12 mẫu/quả)

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH  = os.path.join(BASE_DIR, 'tomato_model.keras')
LABELS_PATH = os.path.join(BASE_DIR, 'tomato_labels.json')

# Đã cập nhật mốc đẩy 3s - 4s - 5s, quả hỏng đi thẳng
CLASS_CONFIG = {
    'ripe':    {'name': 'CHIN (Ripe)',    'action': 'Servo 1 - Day sau 3s', 'color': (0, 140, 255), 'esp': '1'},
    'unripe':  {'name': 'XANH (Unripe)',  'action': 'Servo 2 - Day sau 4s', 'color': (0, 220, 0),   'esp': '2'},
    'old':     {'name': 'GIA/HEO (Old)',  'action': 'Servo 3 - Day sau 5s', 'color': (0, 220, 255), 'esp': '3'},
    'damaged': {'name': 'HONG (Damaged)', 'action': 'Khong day - Di thang', 'color': (0, 0, 255),   'esp': '4'}
}

# =========================================================================
# 2. NẠP MÔ HÌNH AI & KẾT NỐI SERIAL ESP32
# =========================================================================
print(f"[INFO] Dang nap mo hinh AI tu: {MODEL_PATH}")
model = tf.keras.models.load_model(MODEL_PATH)

with open(LABELS_PATH, 'r', encoding='utf-8') as f:
    labels = json.load(f)

ser = None
esp_connected = False
try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.01)
    time.sleep(2.0)
    ser.reset_input_buffer()
    esp_connected = True
    print(f"[INFO] Da ket noi ZY ESP32 tai {SERIAL_PORT} ({BAUD_RATE} baud).")
except Exception as e:
    print(f"[CANH BAO] Khong ket noi duoc {SERIAL_PORT}: {e}")
    print("[INFO] Hay dong Serial Monitor tren VS Code roi chay lai! Dang chay che do OFFLINE.")

def get_raw_preds(roi_bgr):
    img_rgb = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2RGB)
    img_resized = cv2.resize(img_rgb, (224, 224))
    img_array = np.expand_dims(img_resized / 255.0, axis=0)
    return model.predict(img_array, verbose=0)[0]

def decode_preds(preds):
    class_idx = str(np.argmax(preds))
    confidence = float(np.max(preds)) * 100.0
    class_name = labels[class_idx].lower()
    return class_name, confidence

def send_to_esp32(cmd_char):
    if esp_connected and ser and ser.is_open:
        ser.write(cmd_char.encode('utf-8'))
        ser.flush()
        return True
    print(f"[LOI GUI] Chua ket noi {SERIAL_PORT} nen khong gui duoc lenh '{cmd_char}'!")
    return False

# =========================================================================
# 3. DASHBOARD DỪNG 2 GIÂY DỰ ĐOÁN & CHẠY MẠCH THỰC TẾ
# =========================================================================
def run_dashboard():
    cap = cv2.VideoCapture(CAM_INDEX)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 800)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 600)

    PANEL_WIDTH = 400
    BOX_SIZE    = 260

    counts = {'ripe': 0, 'unripe': 0, 'old': 0, 'damaged': 0}
    last_class = 'ripe'
    last_conf  = 0.0
    last_event_text = "CHO CAM BIEN E18 (Hoac bam SPACE)"
    esp_status_log  = "ESP32: CHO PHAN HOI..."

    # Biến trạng thái phiên soi camera 2 giây
    inspecting        = False
    inspect_start     = 0.0
    last_sample_time  = 0.0
    inspect_probs     = []
    inspect_source    = "AUTO"

    flash_until       = 0.0
    last_preview_time = 0.0

    if esp_connected:
        send_to_esp32('C')

    print("\n================ HE THONG PHAN LOAI CA CHUA (DUNG 2s) ================")
    print(" - Khi E18 phat hien qua: Dung bang chuyen -> Soi 2s -> Chay tiep -> Day 3s/4s/5s.")
    print(" - [SPACE]     : Gia lap dung bang chuyen & soi 2s thu cong")
    print(" - [1] [2] [3] : Test day NGAY Servo 1, 2, 3")
    print(" - [+] / [-]   : Tang / Giam toc do bang chuyen")
    print(" - [P] Dung/Chay | [C] Check E18 | [R] Reset | [Q] Thoat")
    print("======================================================================\n")

    while True:
        ret, frame = cap.read()
        if not ret:
            print("[LOI] Khong doc duoc hinh anh tu Webcam!")
            break

        h, w, _ = frame.shape
        x1, y1 = (w - BOX_SIZE) // 2, (h - BOX_SIZE) // 2
        x2, y2 = x1 + BOX_SIZE, y1 + BOX_SIZE
        roi = frame[y1:y2, x1:x2]

        now = time.time()

        # 1. ĐỌC PHẢN HỒI TỪ ZY ESP32
        while esp_connected and ser.in_waiting > 0:
            try:
                line = ser.readline().decode('utf-8', errors='ignore').strip()
                if line == "DETECT":
                    if not inspecting:
                        inspecting = True
                        inspect_start = now
                        last_sample_time = 0.0
                        inspect_probs = []
                        inspect_source = "AUTO"
                        last_event_text = "BANG CHUYEN DUNG - DANG SOI 2s..."
                        esp_status_log = "ESP32: DETECT -> DUNG BANG CHUYEN"
                        print("[DETECT] Da dung bang chuyen, bat dau du doan trong 2 giay...")
                elif line:
                    esp_status_log = f"ESP32: {line}"
                    print(f"[ESP32] {line}")
            except Exception:
                break

        # 2. XỬ LÝ PHÂN LOẠI: ĐANG SOI 2 GIÂY HAY ĐANG XEM TRƯỚC
        progress = 0.0
        remaining = 0.0

        if inspecting:
            elapsed = now - inspect_start
            progress = min(elapsed / INSPECT_DURATION, 1.0)
            remaining = max(INSPECT_DURATION - elapsed, 0.0)

            # Gom nhiều mẫu dự đoán trong 2 giây cho cực ổn định
            if now - last_sample_time >= SAMPLE_INTERVAL:
                last_sample_time = now
                preds = get_raw_preds(roi)
                inspect_probs.append(preds)
                avg_so_far = np.mean(inspect_probs, axis=0)
                last_class, last_conf = decode_preds(avg_so_far)

            # Hết 2 giây -> Chốt nhãn trung bình & gửi mã để băng chuyền chạy tiếp
            if elapsed >= INSPECT_DURATION:
                inspecting = False
                if not inspect_probs:
                    inspect_probs.append(get_raw_preds(roi))

                final_preds = np.mean(inspect_probs, axis=0)
                cls, conf = decode_preds(final_preds)
                last_class, last_conf = cls, conf
                cfg = CLASS_CONFIG.get(cls)

                if cfg:
                    sent = send_to_esp32(cfg['esp'])
                    counts[cls] += 1
                    flash_until = now + 0.9
                    last_event_text = f"{inspect_source} -> [{cfg['esp']}] {cfg['action']}"
                    print(f"[{inspect_source} CHOT 2s | {len(inspect_probs)} mau] "
                          f"{cfg['name']} ({conf:.1f}%) -> Gui '{cfg['esp']}' "
                          f"({'OK' if sent else 'OFFLINE'})")
        elif now - last_preview_time > 0.35:
            last_preview_time = now
            preds = get_raw_preds(roi)
            last_class, last_conf = decode_preds(preds)

        cfg_now = CLASS_CONFIG.get(
            last_class,
            {'name': 'KHONG RO', 'action': '---', 'color': (120, 120, 120), 'esp': '0'}
        )

        # 3. VẼ GIAO DIỆN DASHBOARD
        dashboard = np.zeros((h, w + PANEL_WIDTH, 3), dtype=np.uint8)

        mask = np.zeros_like(frame)
        mask[y1:y2, x1:x2] = roi
        dashboard[0:h, 0:w] = cv2.addWeighted(frame, 0.45, mask, 0.55, 0)

        # Màu khung ROI: Vàng khi đang dừng 2s soi, Xanh lá khi vừa chốt gửi, Trắng khi chờ
        if inspecting:
            box_color = (0, 255, 255)
            thickness = 4
            roi_label = f"DANG SOI CAMERA: {remaining:.1f}s ({len(inspect_probs)} mau)"
        elif now < flash_until:
            box_color = (0, 255, 0)
            thickness = 4
            roi_label = f"DA CHOT -> {cfg_now['name']}"
        else:
            box_color = (255, 255, 255)
            thickness = 2
            roi_label = "KHUNG QUET CA CHUA (ROI)"

        cv2.rectangle(dashboard, (x1, y1), (x2, y2), box_color, thickness)
        cv2.putText(dashboard, roi_label, (x1, y1 - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, box_color, 2)

        # Thanh tiến trình 2 giây ngay dưới khung ROI
        if inspecting:
            bar_y1, bar_y2 = y2 + 12, y2 + 28
            cv2.rectangle(dashboard, (x1, bar_y1), (x2, bar_y2), (70, 70, 70), -1)
            fill_w = int(BOX_SIZE * progress)
            cv2.rectangle(dashboard, (x1, bar_y1), (x1 + fill_w, bar_y2), (0, 255, 255), -1)
            cv2.rectangle(dashboard, (x1, bar_y1), (x2, bar_y2), (255, 255, 255), 1)

        # Thanh Panel bên phải
        cv2.rectangle(dashboard, (w, 0), (w + PANEL_WIDTH, h), (35, 35, 35), -1)
        cv2.putText(dashboard, "TOMATO AI DASHBOARD", (w + 20, 34),
                    cv2.FONT_HERSHEY_DUPLEX, 0.82, (255, 255, 255), 2)
        cv2.line(dashboard, (w + 20, 48), (w + PANEL_WIDTH - 20, 48), (100, 100, 100), 1)

        conn_text  = f"ESP32: DA KET NOI ({SERIAL_PORT})" if esp_connected else "ESP32: CHUA KET NOI (OFFLINE)"
        conn_color = (0, 255, 0) if esp_connected else (0, 100, 255)
        cv2.putText(dashboard, conn_text, (w + 20, 72), cv2.FONT_HERSHEY_SIMPLEX, 0.52, conn_color, 2)
        cv2.putText(dashboard, datetime.now().strftime("%H:%M:%S | %d/%m/%Y"), (w + 20, 94),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.46, (180, 180, 180), 1)

        # Tiêu đề khung kết quả
        if inspecting:
            mode_title = f"DANG DU DOAN (DUNG BANG CHUYEN {remaining:.1f}s)..."
            title_col  = (0, 255, 255)
        elif now < flash_until:
            mode_title = "DA CHOT NHAN -> CHAY TIEP BANG CHUYEN!"
            title_col  = (0, 255, 0)
        else:
            mode_title = "AI XEM TRUOC (Cho cam bien E18):"
            title_col  = (220, 220, 220)

        cv2.putText(dashboard, mode_title, (w + 20, 126), cv2.FONT_HERSHEY_SIMPLEX, 0.48, title_col, 1)

        cv2.rectangle(dashboard, (w + 20, 136), (w + PANEL_WIDTH - 20, 226), cfg_now['color'], -1)
        cv2.rectangle(dashboard, (w + 20, 136), (w + PANEL_WIDTH - 20, 226), (255, 255, 255), 2)

        cv2.putText(dashboard, cfg_now['name'], (w + 32, 168),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.76, (0, 0, 0), 2)
        cv2.putText(dashboard, f"Tin cay: {last_conf:.1f}% | Ma: [{cfg_now['esp']}]", (w + 32, 194),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.54, (0, 0, 0), 2)
        cv2.putText(dashboard, cfg_now['action'], (w + 32, 217),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.52, (20, 20, 20), 1)

        # Log lệnh & phản hồi từ ESP32
        cv2.putText(dashboard, last_event_text[:42], (w + 20, 252),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        cv2.putText(dashboard, esp_status_log[:42], (w + 20, 274),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 220, 255), 1)

        # Thống kê 4 khay (mốc 3s - 4s - 5s)
        cv2.line(dashboard, (w + 20, 288), (w + PANEL_WIDTH - 20, 288), (90, 90, 90), 1)
        cv2.putText(dashboard, "THONG KE SAN LUONG:", (w + 20, 312),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.54, (255, 255, 255), 1)

        y_pos = 340
        stats_rows = [
            ('1. Chin (Servo 1 - 3s):',    counts['ripe'],    (0, 140, 255)),
            ('2. Xanh (Servo 2 - 4s):',    counts['unripe'],  (0, 220, 0)),
            ('3. Gia/Heo (Servo 3 - 5s):', counts['old'],     (0, 220, 255)),
            ('4. Hong (Di thang):',        counts['damaged'], (0, 0, 255)),
        ]
        for label_str, val, col in stats_rows:
            cv2.putText(dashboard, label_str, (w + 22, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.52, col, 2)
            cv2.putText(dashboard, str(val), (w + PANEL_WIDTH - 55, y_pos),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            y_pos += 29

        total = sum(counts.values())
        cv2.putText(dashboard, f"TONG CONG: {total} qua", (w + 22, y_pos + 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Phím tắt phía dưới
        cv2.line(dashboard, (w + 20, h - 102), (w + PANEL_WIDTH - 20, h - 102), (90, 90, 90), 1)
        cv2.putText(dashboard, "[SPACE] Test dung 2s | [1/2/3] Day ngay", (w + 18, h - 78),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.44, (170, 255, 170), 1)
        cv2.putText(dashboard, "[+][-] Toc do        | [P] Dung/Chay", (w + 18, h - 52),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.44, (255, 255, 170), 1)
        cv2.putText(dashboard, "[C] Check E18        | [R] Reset | [Q] Thoat", (w + 18, h - 26),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.44, (170, 200, 255), 1)

        cv2.imshow("He Thong Phan Loai Ca Chua Thuc Te", dashboard)

        # 4. XỬ LÝ PHÍM TẮT
        key = cv2.waitKey(1) & 0xFF
        if key == ord(' ') and not inspecting:
            send_to_esp32('M')  # Ra lệnh ESP32 dừng băng chuyền giống cảm biến
            inspecting = True
            inspect_start = time.time()
            last_sample_time = 0.0
            inspect_probs = []
            inspect_source = "MANUAL"
            last_event_text = "MANUAL: DUNG BANG CHUYEN SOI 2s..."
        elif key == ord('1'):
            if send_to_esp32('X'): last_event_text = "TEST DAY NGAY SERVO 1"
        elif key == ord('2'):
            if send_to_esp32('Y'): last_event_text = "TEST DAY NGAY SERVO 2"
        elif key == ord('3'):
            if send_to_esp32('Z'): last_event_text = "TEST DAY NGAY SERVO 3"
        elif key in (ord('+'), ord('=')):
            if send_to_esp32('+'): last_event_text = "TANG TOC DO BANG CHUYEN (+15)"
        elif key in (ord('-'), ord('_')):
            if send_to_esp32('-'): last_event_text = "GIAM TOC DO BANG CHUYEN (-15)"
        elif key in (ord('p'), ord('P')):
            inspecting = False
            if send_to_esp32('P'): last_event_text = "GUI LENH DUNG / CHAY BANG CHUYEN"
        elif key in (ord('c'), ord('C')):
            if send_to_esp32('C'): last_event_text = "DANG KIEM TRA CAM BIEN E18..."
        elif key in (ord('r'), ord('R')):
            counts = {'ripe': 0, 'unripe': 0, 'old': 0, 'damaged': 0}
            last_event_text = "DA RESET BO DEM"
        elif key in (ord('q'), ord('Q')):
            break

    cap.release()
    cv2.destroyAllWindows()
    if esp_connected and ser:
        ser.close()

if __name__ == '__main__':
    run_dashboard()