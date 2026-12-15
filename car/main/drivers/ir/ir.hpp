#pragma once

// IR obstacle sensor (front center, very short range "bumper").
// Create the object, then call init() once:
//
//   IrSensor ir_front(PIN_IR_FRONT);
//   ir_front.init();
//
//   if (ir_front.blocked()) { ... }

class IrSensor {
public:
    IrSensor(int pin);

    void init();

    // true when something is right in front of the sensor.
    bool blocked();

private:
    int pin_;
};
