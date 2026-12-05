# STM32 DC motor control

[![ci](https://github.com/srinath-kothakapu/stm32-dc-motor-control/actions/workflows/ci.yml/badge.svg)](https://github.com/srinath-kothakapu/stm32-dc-motor-control/actions/workflows/ci.yml)

Speed control for a 12 V brushed DC gearmotor on an STM32F446 (NUCLEO-F446RE)
with an H-bridge, current sensing and an encoder. It's the classic drive
structure: a fast current loop inside a slower speed loop, plus the
protections a real drive needs (overcurrent, stall, supply voltage, driver
fault).

I wanted to learn how a motor drive works beyond "set a PWM duty", so the
control code is plain C without any hardware access. The same files run in
the STM32 firmware and on the PC against a model of the motor, where I can
test things I wouldn't want to try first on real hardware, like a short
circuit or a blocked rotor.

**Status:** the control code is tested against the motor model (results
below), and the register-level firmware builds in CI. I have not run it on a
real motor yet. The hardware tests I still want to do are in
[docs/requirements.md](docs/requirements.md).

![Simulation](docs/demo.png)

## Structure

```text
             ramp            speed PI              current PI             / Vbus
 target ─► 800 rpm/s ─►(+)─► (1 kHz) ─► limit ─►(+)─► (20 kHz) ─► volts ─► duty ─► TIM1 PWM ─► H-bridge ─► motor
                        ▲ −                ±3 A   ▲ −                                                   │
                        │                         │                                                     │
                 speed (filtered) ◄── TIM3 encoder│◄──────── ADC (middle of the PWM pulse) ◄── INA240 ◄─┘
```

- **Current loop, 20 kHz.** Runs in the ADC interrupt, once per PWM period.
  Controlling the current directly means the motor current, and so the torque,
  can never go above the limit, even when the speed loop asks for more.
- **Speed loop, 1 kHz.** Gives the current reference, limited to ±3 A. The
  motor would draw 5.5 A if it were blocked at 12 V.
- **Bus-voltage compensation.** The current PI outputs volts, and the duty is
  volts ÷ measured supply. So a battery at 10 V behaves the same as 12 V.
- **Anti-windup** in both PI controllers: the integrator stops while the
  output is at its limit. Without it, a long start at the current limit
  charges the integrator and the speed overshoots badly afterwards.

## Protection

| Fault | Condition | Reaction |
|---|---|---|
| Overcurrent | \|I\| > 6 A, one sample | bridge off immediately, no debounce |
| Stall | current at the limit and speed < 10 rpm for 0.5 s | bridge off |
| Undervoltage / overvoltage | supply < 9 V or > 16 V for 1 ms | bridge off |
| Driver fault | DRV8874 nFAULT low | bridge off |

Every fault is **latched**: the bridge goes to high impedance and stays off,
and the fault can only be cleared when its cause is gone (for example the
voltage is back in range). After that the motor still needs a new start
command, so it never restarts by itself.

## Results against the motor model

From `tests/test_motor.c` (14 tests, all pass):

| Test | Result |
|---|---|
| Speed step 0 → 200 rpm | peak 213 rpm (6.6 % overshoot), within ±2 % after 0.33 s, max 1.0 A |
| Hard start to 300 rpm without ramp | current held at **3.00 A** (limit 3 A) |
| 0.5 N m load step at 200 rpm | lowest 173 rpm, back to 200 rpm |
| Reverse +200 → −200 rpm | max 0.93 A |
| Supply 12 V → 10 V | speed stays at 200 rpm |
| Blocked rotor | STALL fault after 0.53 s, current then 0 A |
| Short circuit at the motor | OVERCURRENT after 2 PWM periods (100 µs) |
| 8 V / 18 V supply | fault after the 1 ms debounce; a 0.5 ms dip is ignored |

**How real is the model?** It's a standard DC motor model (resistance,
inductance, back-EMF, inertia, friction) with averaged PWM, so there is no
switching ripple. The current and voltage go through the same scaling, 12-bit
ADC and noise as on the board. The encoder is a real 16-bit counter, and the
duty calculated in one period only acts in the next one, like on the STM32.
The motor values are typical datasheet numbers for a 12 V 30:1 gearmotor,
not measured: R = 2.18 Ω (5.5 A stall at 12 V), ke = 0.011 V·s/rad (about
10 000 rpm no load). L, J and B are typical values for this size.

## How I chose the gains

- **Current loop.** The PI zero cancels the motor's electrical pole:
  ki/kp = R/L = 2180 1/s. With kp = 6.3 V/A the bandwidth is kp/L ≈ 6300 rad/s
  (1 kHz), a twentieth of the 20 kHz sample rate.
- **Speed loop.** From current to output speed the motor is close to an
  integrator, ≈ 1130 rpm/s per ampere. kp = 0.06 A/rpm gives a crossover
  around 68 rad/s (11 Hz). That is slower than the 10 ms speed filter, which
  is needed because the encoder gives only 1920 counts per output turn (1 ms
  of counts is a 31 rpm step).
- **A mistake I made first:** I set ki = 15 for the speed loop, which put the
  PI zero at 300 rad/s, above the crossover. The loop had no phase margin and
  oscillated at about 20 Hz between ±3 A. With the zero at 10 rad/s
  (ki = 0.6) it is stable, with 6.6 % overshoot.

## Hardware (planned)

- NUCLEO-F446RE
- DRV8874 H-bridge carrier (PH/EN mode; current limit and its own overcurrent protection on the chip)
- INA240A1 current-sense amplifier with a 10 mΩ shunt in series with the motor (bidirectional, 0.2 V/A)
- 12 V 30:1 gearmotor with a 64 CPR quadrature encoder
- 47 k / 6.8 k divider for the supply voltage

| Signal | Pin |
|---|---|
| PWM → DRV8874 EN | PA8 (D7), TIM1_CH1 |
| direction → PH | PA9 (D8) |
| bridge on/off → nSLEEP | PB10 (D6) |
| nFAULT | PB4 (D5), pull-up |
| current sense | PA0 (A0) |
| supply voltage | PA1 (A1) |
| encoder A / B | PA6 / PA7 (D12 / D11), TIM3 encoder mode |
| UART | USART2 over the ST-LINK USB port, 115200 baud |

### Firmware details

- **Clock:** 84 MHz from the HSI through the PLL, register level with CMSIS
  only (no HAL).
- **PWM:** TIM1 counts up and down (centre-aligned) at 20 kHz. With RCR = 1 it
  makes one update per period, at the counter's lowest point, which is the
  middle of the on-pulse. That update triggers the injected ADC conversion of
  current and voltage, so the current is always sampled where it equals its
  average, away from the switching edges.
- **Current-sensor offset:** measured from 1024 samples at start-up, while
  the bridge is still off.
- **Watchdog:** fed only if the control interrupt has run since the last
  check, so a hung interrupt also resets the MCU.
- **Self-check:** the interrupt measures its own worst-case run time with the
  DWT cycle counter.
- **Commands** over the UART: `r` run, `x` stop, `s 150` set 150 rpm, `c`
  clear faults. Telemetry every 10 ms: `t_ms,ref,speed,i_ref_mA,i_mA,duty_permille,state,faults`.

## Running it

```bash
# control code + motor model: unit and system tests
cmake -S . -B build && cmake --build build
./build/test_motor

# demo run and plot
./build/demo demo.csv
python tools/plot.py demo.csv docs/demo.png

# firmware (needs arm-none-eabi-gcc)
cd firmware && ./get_cmsis.sh && make CMSIS=cmsis
```

GitHub Actions runs the 14 tests, the demo and the firmware build (about
26 KB flash, 4 KB RAM) on every push, and keeps the `.bin` as an artifact.

## Folders

```text
lib/motor/    control: PI, ramp, current and speed loop, protections, parameters, board scaling
sim/          DC motor model, closed-loop harness, demo
tests/        unit and system tests
firmware/     STM32F446 firmware: main.c, startup via CMSIS, linker script, Makefile
tools/        plot.py
docs/         requirements, demo plot
```

## Next

- build it and do the HW tests: sample timing on the scope, ISR time, step
  response compared with the model
- identify R, L, ke and J on the real motor and update the model
- feed-forward of the back-EMF in the current loop
- a brushless (BLDC) version with field-oriented control
