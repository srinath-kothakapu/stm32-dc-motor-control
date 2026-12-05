# Requirements and tests

UT = unit test, ST = system test against the motor model (both in
`tests/test_motor.c`), CI = a job in `.github/workflows/ci.yml`, HW = on the
real motor, still to do.

## Control

| ID | Requirement | Test | Status |
|---|---|---|---|
| REQ-01 | PI controllers stay inside their limits and don't wind up when saturated. | UT-01 | pass |
| REQ-02 | The speed reference changes at most 800 rpm/s (ramp). | UT-02 | pass |
| REQ-03 | Speed is calculated correctly from the encoder, also across the 16-bit counter wrap-around. | UT-03, UT-04 | pass |
| REQ-04 | A speed step 0 → 200 rpm overshoots by at most 10 % and is within ±2 % after 0.5 s. | ST-01 (213 rpm, 0.33 s) | pass |
| REQ-05 | The motor current never goes above the 3 A limit (+10 %), even on a hard start. | ST-02 (3.00 A) | pass |
| REQ-06 | A 0.5 N m load step at 200 rpm drops the speed by less than 20 % and is corrected within 0.5 s. | ST-03 (173 rpm lowest) | pass |
| REQ-07 | Reversing from +200 to −200 rpm stays inside the current limit. | ST-04 | pass |
| REQ-08 | A supply drop from 12 V to 10 V does not change the speed (bus-voltage compensation). | ST-05 | pass |

## Protection

| ID | Requirement | Test | Status |
|---|---|---|---|
| REQ-10 | Overcurrent above 6 A switches the bridge off within 2 PWM periods (100 µs). | ST-07 | pass |
| REQ-11 | A blocked rotor (current at the limit, speed below 10 rpm) trips a stall fault after 0.5 s. | ST-06 (0.53 s) | pass |
| REQ-12 | Supply below 9 V or above 16 V for more than 1 ms trips a fault; shorter dips are ignored. | ST-08 | pass |
| REQ-13 | The driver's nFAULT pin trips a fault. | UT-05, ST-09 | pass |
| REQ-14 | Every fault is latched: the bridge stays off, and the fault can only be cleared when its cause is gone. A restart needs clear + start. | UT-05, ST-08, ST-09 | pass |

## Firmware

| ID | Requirement | Test | Status |
|---|---|---|---|
| REQ-20 | The firmware builds for the NUCLEO-F446RE with the same control files as the tests. | CI `firmware` | pass in CI |
| REQ-21 | The watchdog is only fed while the control interrupt is still running. | code review (`main.c`) | done |
| REQ-22 | The firmware boots on the STM32F4, sets up clock, timers, ADC, GPIO, UART and NVIC as intended and answers the UART commands. | PIL-01 (Renode) | pass in CI |
| REQ-23 | Running on the MCU, the firmware holds 200 rpm and −150 rpm within ±2 % and sets PH, nSLEEP and the PWM duty accordingly. | PIL-02 (Renode + motor model) | pass in CI |
| REQ-24 | Running on the MCU, a locked rotor and an 8 V supply each switch the bridge off and stay latched until cleared. | PIL-03, PIL-04 (Renode + motor model) | pass in CI |
| HW-01 | The current is sampled in the middle of the PWM on-pulse (TIM1 TRGO → ADC injected). | scope: PWM and ADC trigger pin | open |
| HW-02 | The control interrupt takes well under 50 µs (it measures its own worst case with the DWT counter). | read `isr_max_cycles` in the debugger | open |
| HW-03 | Step response and load step on the real motor are close to the simulation. | telemetry over UART, compare with `docs/demo.png` | open |
| HW-04 | Stall, short circuit (through a test resistor) and supply faults switch the bridge off on the real board. | lab test with current-limited supply | open |
