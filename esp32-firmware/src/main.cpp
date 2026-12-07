#include <Arduino.h>
#include <ESP32Servo.h>

// =========================================================================
// 1. KHAI BÁO CHÂN PHẦN CỨNG (KHỚP SƠ ĐỒ ZY ESP32)
// =========================================================================
#define LED_PIN    2   // LED xanh on-board báo phát hiện vật
#define SENSOR_PIN 13  // Cảm biến hồng ngoại E18-D80NK (đã hạ áp 3.3V)
#define SERVO1_PIN 18  // Servo 1 (Khay 1 - Chín / Ripe)
#define SERVO2_PIN 19  // Servo 2 (Khay 2 - Xanh / Unripe)
#define SERVO3_PIN 21  // Servo 3 (Khay 3 - Già-Héo / Old)
#define RPWM_PIN   25  // BTS7960 PWM chiều thuận
#define LPWM_PIN   26  // BTS7960 PWM chiều nghịch

// PWM cho BTS7960 trên Timer 3 (Kênh 6 & 7) tách biệt hoàn toàn với Servo
const int PWM_FREQ     = 1000;
const int PWM_RES      = 8;
const int RPWM_CHANNEL = 6;
const int LPWM_CHANNEL = 7;

// =========================================================================
// 2. THÔNG SỐ VẬN HÀNH (ĐÃ ĐỔI SANG 3s - 4s - 5s)
// =========================================================================
int CONVEYOR_SPEED = 115; // Tốc độ băng tải (0 - 255). Chỉnh nhanh bằng +/- trên Dashboard

// Thời gian quả cà chua chạy từ lúc băng chuyền khởi động lại -> Tới từng Servo (ms)
const unsigned long TIME_TO_SERVO_1 = 3000; // 3 giây -> Servo 1 (Chín)
const unsigned long TIME_TO_SERVO_2 = 4000; // 4 giây -> Servo 2 (Xanh)
const unsigned long TIME_TO_SERVO_3 = 5000; // 5 giây -> Servo 3 (Già/Héo)

// Cấu hình thanh đẩy Servo 360 độ (180 đẩy ra, 0 thu về, đẩy xong thu ngay)
const int GIA_TRI_DUNG   = 90;   // Điểm dừng (chỉnh 88-93 nếu trục vẫn nhích)
const int GIA_TRI_DAY_RA = 180;  // Chiều đẩy ra
const int GIA_TRI_THU_VE = 0;    // Chiều thu về

// Thời gian hành trình thanh đẩy (ms)
const unsigned long TG_DAY_RA_MS = 3000;
const unsigned long TG_THU_VE_MS = 3000;

// Chống nhiễu cảm biến E18-D80NK & thời gian chờ AI tối đa
const unsigned long DEBOUNCE_MS        = 50;
const unsigned long SENSOR_COOLDOWN_MS = 1200; // Tránh 1 quả vừa đi qua bị kích hoạt lặp lại
const unsigned long AI_TIMEOUT_MS      = 6000; // An toàn: nếu mất kết nối Python quá 6s tự chạy lại

// =========================================================================
// 3. QUẢN LÝ BĂNG TẢI, HÀNG ĐỢI & THANH ĐẨY (HOÀN TOÀN KHÔNG DÙNG DELAY)
// =========================================================================
Servo servos[3];

enum PusherPhase {
    PHASE_IDLE,
    PHASE_PUSHING,
    PHASE_RETRACTING
};

struct PusherState {
    PusherPhase phase = PHASE_IDLE;
    unsigned long phaseStart = 0;
};
PusherState pushers[3];

#define MAX_TASKS 20
struct SortTask {
    bool active = false;
    uint8_t servoIndex = 0;
    unsigned long triggerRunTime = 0; // Mốc tính theo thời gian băng tải THỰC TẾ quay
};
SortTask taskQueue[MAX_TASKS];

// Quản lý trạng thái băng chuyền & đồng hồ tích lũy thời gian băng tải quay
bool conveyorRunning = false;
bool manualPaused    = false;
bool waitingForAI    = false;
unsigned long aiWaitStartTime = 0;

bool kickstartActive = false;
unsigned long kickstartEndTime = 0;

unsigned long conveyorRunMillis = 0;
unsigned long lastLoopMillis    = 0;

// Biến cảm biến
int lastRawSensor = HIGH;
int stableSensorState = HIGH;
unsigned long lastDebounceTime = 0;
unsigned long lastTriggerSentTime = 0;

// =========================================================================
// 4. CÁC HÀM ĐIỀU KHIỂN
// =========================================================================
void stopConveyor() {
    kickstartActive = false;
    conveyorRunning = false;
    ledcWrite(RPWM_CHANNEL, 0);
    ledcWrite(LPWM_CHANNEL, 0);
}

void startConveyorWithKickstart() {
    conveyorRunning = true;
    kickstartActive = true;
    kickstartEndTime = millis() + 200; // Kickstart nhẹ 0.2s không chặn mạch để thắng ma sát
    ledcWrite(LPWM_CHANNEL, 0);
    ledcWrite(RPWM_CHANNEL, 230);
}

void updateConveyorKickstart(unsigned long now) {
    if (kickstartActive && (long)(now - kickstartEndTime) >= 0) {
        kickstartActive = false;
        if (conveyorRunning) {
            ledcWrite(LPWM_CHANNEL, 0);
            ledcWrite(RPWM_CHANNEL, CONVEYOR_SPEED);
        }
    }
}

void scheduleSortTask(uint8_t servoIndex) {
    unsigned long travelTime = 0;
    if (servoIndex == 0)      travelTime = TIME_TO_SERVO_1;
    else if (servoIndex == 1) travelTime = TIME_TO_SERVO_2;
    else if (servoIndex == 2) travelTime = TIME_TO_SERVO_3;
    else return;

    for (int i = 0; i < MAX_TASKS; i++) {
        if (!taskQueue[i].active) {
            taskQueue[i].active = true;
            taskQueue[i].servoIndex = servoIndex;
            taskQueue[i].triggerRunTime = conveyorRunMillis + travelTime;
            return;
        }
    }
}

void startPusher(uint8_t idx) {
    if (idx > 2) return;
    if (pushers[idx].phase == PHASE_IDLE) {
        servos[idx].write(GIA_TRI_DAY_RA);
        pushers[idx].phase = PHASE_PUSHING;
        pushers[idx].phaseStart = millis();
        Serial.printf("PUSHING:SERVO_%d\n", idx + 1);
    } else {
        Serial.printf("BUSY:SERVO_%d\n", idx + 1);
    }
}

void updatePushersAndQueue(unsigned long now) {
    // 1. Chỉ kích hoạt lịch đẩy khi băng tải đang chạy và đã đủ 3s / 4s / 5s di chuyển
    if (conveyorRunning) {
        for (int i = 0; i < MAX_TASKS; i++) {
            if (taskQueue[i].active && (long)(conveyorRunMillis - taskQueue[i].triggerRunTime) >= 0) {
                startPusher(taskQueue[i].servoIndex);
                taskQueue[i].active = false;
            }
        }
    }

    // 2. Thanh đẩy chạy độc lập theo thời gian thực (đẩy ra xong thu về ngay)
    for (int i = 0; i < 3; i++) {
        unsigned long elapsed = now - pushers[i].phaseStart;

        if (pushers[i].phase == PHASE_PUSHING && elapsed >= TG_DAY_RA_MS) {
            servos[i].write(GIA_TRI_THU_VE);
            pushers[i].phase = PHASE_RETRACTING;
            pushers[i].phaseStart = now;
        } else if (pushers[i].phase == PHASE_RETRACTING && elapsed >= TG_THU_VE_MS) {
            servos[i].write(GIA_TRI_DUNG);
            pushers[i].phase = PHASE_IDLE;
            Serial.printf("DONE:SERVO_%d\n", i + 1);
        }
    }
}

void readSensor(unsigned long now) {
    int raw = digitalRead(SENSOR_PIN);

    if (raw != lastRawSensor) {
        lastDebounceTime = now;
        lastRawSensor = raw;
    }

    if ((now - lastDebounceTime) >= DEBOUNCE_MS) {
        if (raw != stableSensorState) {
            stableSensorState = raw;

            if (stableSensorState == LOW) {
                digitalWrite(LED_PIN, HIGH);
                // Chỉ kích hoạt dừng + soi camera khi băng chuyền đang chạy và không bận chờ AI
                if (!waitingForAI && !manualPaused && (now - lastTriggerSentTime >= SENSOR_COOLDOWN_MS)) {
                    lastTriggerSentTime = now;
                    stopConveyor(); // DỪNG BĂNG CHUYỀN NGAY LẬP TỨC
                    waitingForAI = true;
                    aiWaitStartTime = now;
                    Serial.println("DETECT");
                }
            } else {
                digitalWrite(LED_PIN, LOW);
            }
        }
    }
}

void handleSerialCommands() {
    while (Serial.available() > 0) {
        char cmd = Serial.read();
        if (cmd == '\r' || cmd == '\n') continue;

        switch (cmd) {
            // Nhận nhãn từ Python sau 2 giây dự đoán -> Chạy lại băng chuyền & hẹn giờ đẩy
            case '1': { // Ripe -> Servo 1 sau 3 giây
                waitingForAI = false;
                manualPaused = false;
                startConveyorWithKickstart();
                scheduleSortTask(0);
                Serial.println("ACK:1_RIPE_3S");
                break;
            }
            case '2': { // Unripe -> Servo 2 sau 4 giây
                waitingForAI = false;
                manualPaused = false;
                startConveyorWithKickstart();
                scheduleSortTask(1);
                Serial.println("ACK:2_UNRIPE_4S");
                break;
            }
            case '3': { // Old -> Servo 3 sau 5 giây
                waitingForAI = false;
                manualPaused = false;
                startConveyorWithKickstart();
                scheduleSortTask(2);
                Serial.println("ACK:3_OLD_5S");
                break;
            }
            case '4': { // Damaged -> Chạy tiếp, không đẩy, đi thẳng đến cuối băng chuyền
                waitingForAI = false;
                manualPaused = false;
                startConveyorWithKickstart();
                Serial.println("ACK:4_DAMAGED_PASS");
                break;
            }

            // Lệnh dừng băng chuyền để soi 2 giây khi người dùng bấm SPACE test thủ công
            case 'M': case 'm': {
                stopConveyor();
                waitingForAI = true;
                aiWaitStartTime = millis();
                Serial.println("STOP_FOR_2S_SCAN");
                break;
            }

            // Lệnh TEST đẩy Servo NGAY LẬP TỨC từ phím 1, 2, 3 trên Dashboard
            case 'X': case 'x': startPusher(0); break;
            case 'Y': case 'y': startPusher(1); break;
            case 'Z': case 'z': startPusher(2); break;

            case 'C': case 'c': {
                int s = digitalRead(SENSOR_PIN);
                Serial.printf("SENSOR_GPIO13:%s\n", s == HIGH ? "HIGH_OK" : "LOW_KET_HOAC_CO_VAT");
                break;
            }

            case 'P': case 'p': {
                waitingForAI = false;
                if (conveyorRunning) {
                    manualPaused = true;
                    stopConveyor();
                    Serial.println("CONVEYOR:PAUSED");
                } else {
                    manualPaused = false;
                    startConveyorWithKickstart();
                    Serial.printf("CONVEYOR:RUN_%d\n", CONVEYOR_SPEED);
                }
                break;
            }
            case '+': {
                CONVEYOR_SPEED = constrain(CONVEYOR_SPEED + 15, 60, 255);
                if (conveyorRunning && !kickstartActive) {
                    ledcWrite(LPWM_CHANNEL, 0);
                    ledcWrite(RPWM_CHANNEL, CONVEYOR_SPEED);
                }
                Serial.printf("SPEED:%d\n", CONVEYOR_SPEED);
                break;
            }
            case '-': {
                CONVEYOR_SPEED = constrain(CONVEYOR_SPEED - 15, 60, 255);
                if (conveyorRunning && !kickstartActive) {
                    ledcWrite(LPWM_CHANNEL, 0);
                    ledcWrite(RPWM_CHANNEL, CONVEYOR_SPEED);
                }
                Serial.printf("SPEED:%d\n", CONVEYOR_SPEED);
                break;
            }
            default:
                break;
        }
    }
}

// =========================================================================
// 5. SETUP & LOOP
// =========================================================================
void setup() {
    Serial.begin(115200);
    delay(500);

    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    pinMode(SENSOR_PIN, INPUT_PULLUP);
    stableSensorState = digitalRead(SENSOR_PIN);
    lastRawSensor = stableSensorState;

    ESP32PWM::allocateTimer(0);
    ESP32PWM::allocateTimer(1);

    int servoPins[3] = {SERVO1_PIN, SERVO2_PIN, SERVO3_PIN};
    for (int i = 0; i < 3; i++) {
        servos[i].setPeriodHertz(50);
        servos[i].attach(servoPins[i], 500, 2400);
        servos[i].write(GIA_TRI_DUNG);
    }

    ledcSetup(RPWM_CHANNEL, PWM_FREQ, PWM_RES);
    ledcSetup(LPWM_CHANNEL, PWM_FREQ, PWM_RES);
    ledcAttachPin(RPWM_PIN, RPWM_CHANNEL);
    ledcAttachPin(LPWM_PIN, LPWM_CHANNEL);

    lastLoopMillis = millis();
    startConveyorWithKickstart();

    Serial.printf("READY|SPEED:%d|E18:%s\n", CONVEYOR_SPEED,
                  stableSensorState == HIGH ? "OK_HIGH" : "WARN_LOW");
}

void loop() {
    unsigned long now = millis();
    unsigned long dt  = now - lastLoopMillis;
    lastLoopMillis    = now;

    // Chỉ cộng thời gian di chuyển khi băng tải đang thực sự chạy
    if (conveyorRunning) {
        conveyorRunMillis += dt;
    }

    // Tự động chạy lại nếu chờ quá 6s mà Python không trả lời (tránh treo hệ thống)
    if (waitingForAI && (now - aiWaitStartTime >= AI_TIMEOUT_MS)) {
        waitingForAI = false;
        if (!manualPaused) {
            startConveyorWithKickstart();
        }
        Serial.println("WARN:AI_TIMEOUT_RESUME");
    }

    updateConveyorKickstart(now);
    readSensor(now);
    handleSerialCommands();
    updatePushersAndQueue(now);
}