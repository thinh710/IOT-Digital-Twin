#pragma once
#include "config.h"

#ifndef CLASSROOM_CO2_SIM
#include <SensirionI2cScd4x.h>
#include <Wire.h>
#endif

class CarbonDioxide {
 public:
  void begin() {
#ifdef CLASSROOM_CO2_SIM
    analogReadResolution(12);
#else
    Wire.begin(GPIO_CO2_SDA, GPIO_CO2_SCL);
    sensor_.begin(Wire, SCD41_I2C_ADDR_62);
#endif
  }

  bool read(uint16_t& ppm) {
#ifdef CLASSROOM_CO2_SIM
    ppm = map(analogRead(GPIO_CO2_SIM), 0, 4095, 400, 2400);
    return true;
#else
    unsigned long now = millis();
    if (!running_) {
      if (attempted_ && now - lastAttempt_ < 10000) return false;
      attempted_ = true;
      lastAttempt_ = now;
      // The sensor can still be measuring after an ESP32-only restart.
      sensor_.stopPeriodicMeasurement();
      running_ = sensor_.startPeriodicMeasurement() == 0;
      return false;
    }
    bool ready = false;
    if (sensor_.getDataReadyStatus(ready) != 0) return invalidate();
    if (ready) {
      float temperature, humidity;
      if (sensor_.readMeasurement(value_, temperature, humidity) != 0 || value_ == 0) {
        return invalidate();
      }
      lastReading_ = now;
    }
    if (!value_) return false;
    if (now - lastReading_ >= 15000) return invalidate();
    ppm = value_;
    return true;
#endif
  }

  const char* source() const {
#ifdef CLASSROOM_CO2_SIM
    return "WOKWI_SIM";
#else
    return "SCD41";
#endif
  }

#ifndef CLASSROOM_CO2_SIM
 private:
  bool invalidate() {
    running_ = false;
    value_ = 0;
    return false;
  }

  SensirionI2cScd4x sensor_;
  bool running_ = false, attempted_ = false;
  uint16_t value_ = 0;
  unsigned long lastAttempt_ = 0, lastReading_ = 0;
#endif
};
