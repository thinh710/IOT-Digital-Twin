#include "../firmware/carbon-dioxide.h"
#include <cassert>
#include <cstring>
#include <iostream>

unsigned long testNow = 0;
int testAdc = 0, testResolution = 0, testAdcPin = -1;

#ifndef CLASSROOM_CO2_SIM
TwoWire Wire;
SensorState testSensor;

void verifyHardware(CarbonDioxide& sensor) {
    assert(Wire.sda == 21 && Wire.scl == 22 && testSensor.address == 0x62);
    assert(std::strcmp(sensor.source(), "SCD41") == 0);
    uint16_t ppm = 0;
    assert(!sensor.read(ppm) && testSensor.starts == 1);
    testNow = 4999;
    assert(!sensor.read(ppm));
    testNow = 5000;
    testSensor.ready = true;
    testSensor.reading = 827;
    assert(sensor.read(ppm) && ppm == 827);
    testNow = 19999;
    testSensor.ready = false;
    assert(sensor.read(ppm) && ppm == 827);
    testNow = 20000;
    assert(!sensor.read(ppm));
    testNow = 20001;
    assert(!sensor.read(ppm) && testSensor.starts == 2);
    testNow = 25001;
    testSensor.ready = true;
    testSensor.reading = 900;
    assert(sensor.read(ppm) && ppm == 900);
    testSensor.readinessError = 1;
    assert(!sensor.read(ppm));
    testSensor.readinessError = 0;
    testNow = 30000;
    assert(!sensor.read(ppm) && testSensor.starts == 2);
    testNow = 30001;
    testSensor.startError = 1;
    assert(!sensor.read(ppm) && testSensor.starts == 3);
    testNow = 40001;
    testSensor.startError = 0;
    assert(!sensor.read(ppm) && testSensor.starts == 4);
    testNow = 45001;
    testSensor.measurementError = 1;
    assert(!sensor.read(ppm));
    testNow = 50001;
    testSensor.measurementError = 0;
    assert(!sensor.read(ppm) && testSensor.starts == 5);
    testNow = 55001;
    testSensor.reading = 0;
    assert(!sensor.read(ppm));
    std::cout << "CO05 PASS: SCD41 pinout, warmup, stale cutoff, I2C errors, retries and zero reading\n";
}
#endif

int main() {
    CarbonDioxide sensor;
    sensor.begin();
#ifdef CLASSROOM_CO2_SIM
    uint16_t ppm = 0;
    assert(testResolution == 12);
    assert(std::strcmp(sensor.source(), "WOKWI_SIM") == 0);
    assert(sensor.read(ppm) && ppm == 400);
    testAdc = 2048;
    assert(sensor.read(ppm) && ppm == 1400);
    testAdc = 4095;
    assert(sensor.read(ppm) && ppm == 2400);
    assert(testAdcPin == 34);
    std::cout << "CO04 PASS: Wokwi ADC minimum, midpoint, maximum and source label\n";
#else
    verifyHardware(sensor);
#endif
}
