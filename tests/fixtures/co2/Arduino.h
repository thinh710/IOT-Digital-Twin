#pragma once
#include <stdint.h>

extern unsigned long testNow;
extern int testAdc;
extern int testResolution;
extern int testAdcPin;

inline unsigned long millis() { return testNow; }
inline void analogReadResolution(int bits) { testResolution = bits; }
inline int analogRead(int pin) {
    testAdcPin = pin;
    return testAdc;
}
inline long map(long value, long fromMin, long fromMax, long toMin, long toMax) {
    return (value - fromMin) * (toMax - toMin) / (fromMax - fromMin) + toMin;
}
