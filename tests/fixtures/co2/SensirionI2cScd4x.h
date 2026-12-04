#pragma once
#include <stdint.h>
#include "Wire.h"

constexpr uint8_t SCD41_I2C_ADDR_62 = 0x62;

struct SensorState {
    uint8_t address = 0;
    int starts = 0;
    bool ready = false;
    uint16_t reading = 0;
    int16_t startError = 0;
    int16_t readinessError = 0;
    int16_t measurementError = 0;
};

extern SensorState testSensor;

class SensirionI2cScd4x {
 public:
    void begin(TwoWire&, uint8_t address) { testSensor.address = address; }
    int16_t stopPeriodicMeasurement() { return 0; }
    int16_t startPeriodicMeasurement() {
        ++testSensor.starts;
        return testSensor.startError;
    }
    int16_t getDataReadyStatus(bool& ready) {
        ready = testSensor.ready;
        return testSensor.readinessError;
    }
    int16_t readMeasurement(uint16_t& reading, float&, float&) {
        reading = testSensor.reading;
        return testSensor.measurementError;
    }
};
