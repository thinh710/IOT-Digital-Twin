#pragma once

struct TwoWire {
    int sda = -1;
    int scl = -1;
    void begin(int data, int clock) {
        sda = data;
        scl = clock;
    }
};

extern TwoWire Wire;
