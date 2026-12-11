#include <Wire.h>
#include <Adafruit_BNO08x.h>
#include <Adafruit_NeoPixel.h>

// ---------------------------------------------------------------
//  BNO-EZ Firmware
//  Der String FW_TAG steht im Binary, die GUI liest daraus die Version.
// ---------------------------------------------------------------
#define FW_VERSION "2.0.0"
static const char FW_TAG[] = "BNO-EZ-FW:" FW_VERSION;

#define SDA_BNO 8
#define SCL_BNO 9

#define SDA_SLAVE 10
#define SCL_SLAVE 11

#define INT_PIN   7
#define RESET_PIN 4

#define NEOPIXEL_PIN 48
#define SLAVE_ADDR   0x22

// I2C-Kommandos vom Master
#define CMD_ZERO        0x10   // aktuellen Winkel als 0 setzen
#define CMD_RESET_ZERO  0x11   // Nullpunkt zuruecksetzen

// Antwort, solange kein gueltiger Winkel vorliegt (Kompass fehlt/ausgefallen)
#define INVALID_HEADING 0xFFFF

// Zeiten
const uint32_t BNO_REPORT_US       = 10000;  // 100 Hz reicht voellig
const uint32_t BNO_DATA_TIMEOUT_MS = 1000;   // keine Daten -> Fehler
const uint32_t BNO_LOST_REINIT_MS  = 5000;   // nach so langer Funkstille neu initialisieren
const uint32_t BNO_RETRY_MS        = 3000;   // Abstand der Init-Versuche
const uint32_t MASTER_TIMEOUT_MS   = 3000;   // Master war aktiv, meldet sich nicht mehr
const uint32_t SLAVE_RETRY_MS      = 2000;
const uint32_t SLAVE_REINIT_MS     = 5000;
const uint32_t FLASH_MS            = 100;    // Dauer gelb/orange Blitz
const uint32_t REQUEST_FLASH_GAP   = 500;    // min. Abstand zwischen gelben Blitzen

Adafruit_BNO08x bno08x;
sh2_SensorValue_t sensorValue;
Adafruit_NeoPixel pixel(1, NEOPIXEL_PIN, NEO_GRB + NEO_KHZ800);

enum SystemStatus : uint8_t {
  STATE_OK = 0,
  STATE_BNO_ERROR = 1,        // Kompass nie initialisiert
  STATE_BNO_TIMEOUT = 2,      // Kompass war da, liefert keine Daten mehr
  STATE_I2C_MASTER_ERROR = 3  // Problem mit der Slave-Schnittstelle zum Master
};

SystemStatus status = STATE_OK;

// Von Interrupts / Callbacks geschrieben
volatile bool     dataReady = false;
volatile bool     zeroRequested = false;
volatile bool     resetZeroRequested = false;
volatile bool     requestFlag = false;
volatile bool     masterSeen = false;
volatile uint32_t lastMasterActivity = 0;
volatile uint16_t i2cValue = INVALID_HEADING;

// Nur im loop() benutzt
float    headingRaw = 0;
float    zeroOffset = 0;
int      headingInt = 0;
bool     headingValid = false;
bool     bnoReady = false;
bool     bnoEverOk = false;
bool     slaveReady = false;
uint32_t lastRvMs = 0;
uint32_t lastBnoTry = 0;
uint32_t lastSlaveTry = 0;
uint32_t lastSlaveReinit = 0;
uint32_t yellowUntil = 0;
uint32_t orangeUntil = 0;
uint32_t lastYellow = 0;
uint32_t lastColor = 0xFFFFFFFF;

String serialInput = "";

// ---------------------------------------------------------------
void IRAM_ATTR onDataReady() {
  dataReady = true;
}

// ---------------------------------------------------------------
//  Heading
// ---------------------------------------------------------------
float getHeading(sh2_SensorValue_t *sv) {
  float qr = sv->un.rotationVector.real;
  float qi = sv->un.rotationVector.i;
  float qj = sv->un.rotationVector.j;
  float qk = sv->un.rotationVector.k;

  float yaw = atan2f(2.0f * (qr * qk + qi * qj),
                     1.0f - 2.0f * (qj * qj + qk * qk));

  yaw = yaw * 180.0f / PI;
  if (yaw < 0) yaw += 360.0f;
  return yaw;
}

int applyZero(float raw) {
  float c = fmodf(raw - zeroOffset + 720.0f, 360.0f);
  int v = (int)c;
  if (v < 0) v = 0;
  if (v > 359) v = 359;
  return v;
}

// ---------------------------------------------------------------
//  LED
// ---------------------------------------------------------------
void ledShow(uint8_t r, uint8_t g, uint8_t b) {
  uint32_t c = pixel.Color(r, g, b);
  if (c == lastColor) return;       // nur bei Aenderung schreiben (weniger Stoerungen)
  lastColor = c;
  pixel.setPixelColor(0, c);
  pixel.show();
}

// Muster: abwechselnd an/aus-Dauern in ms, beginnend mit "an"
const uint16_t PATTERN_BNO_INIT[]    = {500, 2000};
const uint16_t PATTERN_BNO_LOST[]    = {200, 500, 200, 2500};
const uint16_t PATTERN_I2C_MASTER[]  = {100, 150, 100, 150, 100, 2000};

bool patternOn(const uint16_t *p, uint8_t n, uint32_t now) {
  uint32_t total = 0;
  for (uint8_t i = 0; i < n; i++) total += p[i];
  uint32_t t = now % total;
  for (uint8_t i = 0; i < n; i++) {
    if (t < p[i]) return (i % 2) == 0;
    t -= p[i];
  }
  return false;
}

void updateLed(uint32_t now) {
  if ((int32_t)(orangeUntil - now) > 0) {
    ledShow(255, 50, 0);                       // Master hat Zero gesetzt
    return;
  }
  if ((int32_t)(yellowUntil - now) > 0) {
    ledShow(255, 170, 0);                      // Daten an Master uebergeben
    return;
  }

  bool on = false;
  switch (status) {
    case STATE_BNO_ERROR:
      on = patternOn(PATTERN_BNO_INIT, 2, now);
      break;
    case STATE_BNO_TIMEOUT:
      on = patternOn(PATTERN_BNO_LOST, 4, now);
      break;
    case STATE_I2C_MASTER_ERROR:
      on = patternOn(PATTERN_I2C_MASTER, 6, now);
      break;
    default:
      break;
  }

  if (status != STATE_OK) {
    ledShow(on ? 255 : 0, 0, 0);
    return;
  }

  // Normalbetrieb: Helligkeit 0-100 % entspricht 0-360 Grad
  if (!headingValid) {
    ledShow(0, 0, 0);
    return;
  }
  uint8_t lin = (uint8_t)(((uint32_t)headingInt * 255UL) / 359UL);
  ledShow(0, Adafruit_NeoPixel::gamma8(lin), 0);
}

// ---------------------------------------------------------------
//  I2C-Slave (Master-Seite)
// ---------------------------------------------------------------
void onReceive(int len) {
  masterSeen = true;
  lastMasterActivity = millis();
  while (Wire1.available()) {
    uint8_t cmd = Wire1.read();
    if (cmd == CMD_ZERO) zeroRequested = true;
    else if (cmd == CMD_RESET_ZERO) resetZeroRequested = true;
    // alles andere (z.B. Register-Zeiger) wird ignoriert
  }
}

void onRequest() {
  uint16_t v = i2cValue;
  Wire1.write((uint8_t)(v >> 8));
  Wire1.write((uint8_t)(v & 0xFF));
  masterSeen = true;
  lastMasterActivity = millis();
  requestFlag = true;
}

bool slaveInit(bool again) {
  if (again) Wire1.end();
  bool ok = Wire1.begin((uint8_t)SLAVE_ADDR, SDA_SLAVE, SCL_SLAVE, 400000);
  if (ok) {
    Wire1.onReceive(onReceive);
    Wire1.onRequest(onRequest);
  }
  return ok;
}

void serviceSlave(uint32_t now) {
  if (!slaveReady) {
    if (now - lastSlaveTry >= SLAVE_RETRY_MS) {
      lastSlaveTry = now;
      slaveReady = slaveInit(true);
      lastSlaveReinit = now;
      if (slaveReady) lastMasterActivity = now;
    }
    return;
  }
  // Master war aktiv und ist verstummt -> Bus neu aufsetzen
  if (masterSeen && (now - lastMasterActivity > MASTER_TIMEOUT_MS) &&
      (now - lastSlaveReinit > SLAVE_REINIT_MS)) {
    lastSlaveReinit = now;
    slaveReady = slaveInit(true);
  }
}

// ---------------------------------------------------------------
//  BNO085
// ---------------------------------------------------------------
bool bnoInit() {
  digitalWrite(RESET_PIN, LOW);
  delay(20);
  digitalWrite(RESET_PIN, HIGH);
  delay(250);

  bool ok = bno08x.begin_I2C(0x4A, &Wire) || bno08x.begin_I2C(0x4B, &Wire);
  if (!ok) return false;
  if (!bno08x.enableReport(SH2_ROTATION_VECTOR, BNO_REPORT_US)) return false;
  return true;
}

void serviceBno(uint32_t now) {
  if (!bnoReady) {
    if (lastBnoTry == 0 || now - lastBnoTry >= BNO_RETRY_MS) {
      lastBnoTry = now ? now : 1;
      bnoReady = bnoInit();
      if (bnoReady) {
        bnoEverOk = true;
        lastRvMs = millis();
        dataReady = true;
        Serial.println("BNO085 OK");
      } else {
        headingValid = false;
        Serial.println("BNO085 FAIL");
      }
    }
    return;
  }

  // Sensor hat sich selbst neu gestartet -> Report erneut aktivieren
  if (bno08x.wasReset()) {
    bno08x.enableReport(SH2_ROTATION_VECTOR, BNO_REPORT_US);
  }

  static uint32_t lastPoll = 0;
  if (dataReady || now - lastPoll >= 20) {
    dataReady = false;
    lastPoll = now;

    uint8_t guard = 0;
    while (guard++ < 10 && bno08x.getSensorEvent(&sensorValue)) {
      if (sensorValue.sensorId == SH2_ROTATION_VECTOR) {
        float h = getHeading(&sensorValue);
        if (isnan(h) || isinf(h)) continue;
        headingRaw = h;
        headingInt = applyZero(headingRaw);
        headingValid = true;
        lastRvMs = now;
      }
    }
  }

  uint32_t silent = now - lastRvMs;
  if (silent > BNO_DATA_TIMEOUT_MS) headingValid = false;
  if (silent > BNO_LOST_REINIT_MS) {
    bnoReady = false;          // naechster Durchlauf versucht Neuinitialisierung
    headingValid = false;
    lastBnoTry = now ? now : 1;
  }
}

// ---------------------------------------------------------------
//  Status
// ---------------------------------------------------------------
void updateStatus(uint32_t now) {
  if (!bnoReady) {
    status = bnoEverOk ? STATE_BNO_TIMEOUT : STATE_BNO_ERROR;
  } else if (!headingValid && (now - lastRvMs > BNO_DATA_TIMEOUT_MS)) {
    status = STATE_BNO_TIMEOUT;
  } else if (!slaveReady ||
             (masterSeen && (now - lastMasterActivity > MASTER_TIMEOUT_MS))) {
    status = STATE_I2C_MASTER_ERROR;
  } else {
    status = STATE_OK;
  }

  // Master bekommt immer eine gueltige 2-Byte-Antwort
  i2cValue = headingValid ? (uint16_t)headingInt : (uint16_t)INVALID_HEADING;
}

void handleFlags(uint32_t now) {
  if (zeroRequested) {
    zeroRequested = false;
    zeroOffset = headingRaw;
    headingInt = applyZero(headingRaw);
    orangeUntil = now + FLASH_MS;
  }
  if (resetZeroRequested) {
    resetZeroRequested = false;
    zeroOffset = 0;
    headingInt = applyZero(headingRaw);
    orangeUntil = now + FLASH_MS;
  }
  if (requestFlag) {
    requestFlag = false;
    if (now - lastYellow >= REQUEST_FLASH_GAP) {
      lastYellow = now;
      yellowUntil = now + FLASH_MS;
    }
  }
}

// ---------------------------------------------------------------
//  Serial
// ---------------------------------------------------------------
void handleSerial() {
  while (Serial.available()) {
    char c = Serial.read();

    if (c == '\n' || c == '\r') {
      if (serialInput == "0") {
        zeroOffset = headingRaw;
        headingInt = applyZero(headingRaw);
        Serial.println("OK zero set");
      } else if (serialInput == "r") {
        zeroOffset = 0;
        headingInt = applyZero(headingRaw);
        Serial.println("OK zero reset");
      } else if (serialInput == "v") {
        Serial.println(FW_TAG);
      } else if (serialInput == "s") {
        Serial.printf("Heading=%d Raw=%.1f Zero=%.1f Status=%d\n",
                      headingInt, headingRaw, zeroOffset, (int)status);
      }
      serialInput = "";
    } else if (serialInput.length() < 16) {
      serialInput += c;
    } else {
      serialInput = "";
    }
  }
}

// ---------------------------------------------------------------
void setup() {
  Serial.begin(1000000);

  pixel.begin();
  pixel.setBrightness(255);
  ledShow(0, 0, 0);

  pinMode(RESET_PIN, OUTPUT);
  digitalWrite(RESET_PIN, HIGH);
  pinMode(INT_PIN, INPUT_PULLUP);

  // Slave zuerst, damit der Master sofort eine Antwort bekommt (0xFFFF = ungueltig)
  slaveReady = slaveInit(false);
  lastSlaveReinit = millis();

  Wire.begin(SDA_BNO, SCL_BNO, 400000);
  Wire.setTimeOut(100);

  attachInterrupt(digitalPinToInterrupt(INT_PIN), onDataReady, FALLING);

  // KEIN enableReport ohne erfolgreiches begin_I2C: das war der Absturz (NULL-Zugriff)
  bnoReady = bnoInit();
  if (bnoReady) {
    bnoEverOk = true;
    lastRvMs = millis();
    Serial.println("BNO085 OK");
  } else {
    lastBnoTry = millis() ? millis() : 1;
    Serial.println("BNO085 FAIL");
  }

  Serial.println(FW_TAG);
  Serial.println("SYSTEM READY");
}

void loop() {
  uint32_t now = millis();

  handleSerial();
  handleFlags(now);
  serviceBno(now);
  serviceSlave(now);
  updateStatus(now);
  updateLed(now);

  static uint32_t t = 0;
  if (now - t >= 100) {
    t = now;
    Serial.printf("H:%d R:%.1f Z:%.1f S:%d\n",
                  headingInt, headingRaw, zeroOffset, (int)status);
  }
}
