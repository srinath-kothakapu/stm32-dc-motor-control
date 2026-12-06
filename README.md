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
below), the register-level firmware builds in CI, and the firmware itself
runs in the Renode emulator against the motor model (see
[Firmware in the emulator](#firmware-in-the-emulator-renode)). The motor
driver board is designed in KiCad, DRC clean and ready to order (see
[hardware/](hardware/README.md)). I have not run it on a real motor yet. The hardware tests I still want to do are in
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

## Hardware

The power stage is my own 2-layer board, designed in KiCad with my own symbols and
footprints: [hardware/](hardware/README.md) has the schematic, layout, BOM, design
calculations and the DRC results.

![Motor driver PCB](hardware/docs/pcb_top.png)

- NUCLEO-F446RE, plugged into the board's 12-pin header
- DRV8874 H-bridge (PH/EN mode), with a 4.5 A hardware current limit as backup for the firmware
- INA240A1 current-sense amplifier with a 10 mΩ shunt in series with the motor (bidirectional, 0.2 V/A)
- 12 V 30:1 gearmotor with a 64 CPR quadrature encoder
- 47 k / 6.8 k divider for the supply voltage, TVS diode on the supply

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

## Firmware in the emulator (Renode)

Testing the control code on the PC doesn't tell me whether the firmware
around it works: clock setup, timer and GPIO registers, interrupts, the UART
commands. To check that without a board, the firmware runs in
[Renode](https://renode.io), which emulates the STM32F4 at instruction level
(Cortex-M4F, timers, GPIO, UART, watchdog).

Renode has no ADC and of course no motor, so there is a second build,
`make PIL=1` (processor-in-the-loop):

- The control code is the same function `control_step()` in both builds. On
  the board the ADC interrupt calls it; in the PIL build the TIM1 update
  interrupt calls it, which on the board is the event that starts the ADC, so
  the rate (20 kHz) and the code path are the same.
- [`firmware/pil_model.c`](firmware/pil_model.c) is a small float version of
  the motor model. Before each control step it turns the motor current and
  supply voltage into ADC counts (same scaling as `board.h`) and gives the
  encoder count. After the step it reads the duty from `TIM1->CCR1`, the
  direction from the PH pin and the bridge enable from nSLEEP, so it only
  sees what the firmware actually wrote into the registers.
- Extra commands in this build: `l` / `u` lock and unlock the rotor,
  `v 8` sets the supply to 8 V.

[`firmware/sim/motor.robot`](firmware/sim/motor.robot) (Robot Framework,
run by the `renode-pil` CI job) checks:

| Test | What happens |
|---|---|
| Boot and register setup | banner over USART2 with the measured current offset (2048 counts = 1.65 V); PLL, TIM1, TIM3, ADC1, GPIO, USART2 and NVIC registers read back as intended |
| Speed forward and reverse | `r`, `s 200` → telemetry reaches 196–204 rpm, nSLEEP high, PH high, CCR1 > 0; `s -150` → −146…−154 rpm, PH low |
| Locked rotor | `l` at 150 rpm → stall fault, nSLEEP low, CCR1 = 0; fault stays latched after `u` until `c` |
| Undervoltage | `v 8` while running → undervoltage fault; `c` is refused at 8 V and works at 12 V |

What this does not prove: Renode's timers don't model PWM edges or the ADC
trigger, and some register bits (TIM1 CR2/BDTR, preload and filter bits)
always read 0 there, so those are not checked. The sampling point, the ISR
run time and the real motor are still hardware tests (HW-01 to HW-04).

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

# processor-in-the-loop build and Renode test (needs Renode 1.17)
make CMSIS=cmsis PIL=1 && renode-test sim/motor.robot
```

GitHub Actions runs the 14 tests, the demo, the firmware build (about
26 KB flash, 4 KB RAM) and the four Renode tests on every push, and keeps
the `.bin` as an artifact.

## Folders

```text
lib/motor/    control: PI, ramp, current and speed loop, protections, parameters, board scaling
sim/          DC motor model, closed-loop harness, demo
tests/        unit and system tests
firmware/     STM32F446 firmware: main.c, startup via CMSIS, linker script, Makefile,
              pil_model.c (motor model for the emulator), sim/motor.robot (Renode test)
tools/        plot.py
docs/         requirements, demo plot
hardware/     motor driver PCB: KiCad schematic and board, own library, BOM, generator scripts
```

## Next

- order and assemble the board, then do the HW tests: sample timing on the scope,
  ISR time, step response compared with the model
- identify R, L, ke and J on the real motor and update the model
- feed-forward of the back-EMF in the current loop
- a brushless (BLDC) version with field-oriented control
