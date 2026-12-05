/*
 * Closed loop on the PC: the real control code (lib/motor) drives the motor
 * model through the same signals the STM32 sees:
 *   - motor current through the INA240 scaling, 12-bit ADC and noise
 *   - bus voltage through the divider and the ADC
 *   - the 16-bit encoder counter
 *   - the duty cycle computed in one PWM period is applied in the next
 * The control runs at 20 kHz, the speed loop at 1 kHz, the motor model at 200 kHz.
 */
#ifndef HARNESS_H
#define HARNESS_H

#include <stdio.h>
#include "dc_motor.h"
#include "motor_ctrl.h"

#define SIM_SUBSTEPS 10

struct sim {
	struct dc_motor motor;
	struct mc mc;
	double t;              /* s */
	double vbus;           /* V, true supply */
	bool driver_fault;     /* the H-bridge driver's nFAULT pin */
	float adc_zero;        /* current-sense offset, measured at start */
	uint16_t enc_prev;
	uint32_t ticks;        /* current-loop periods */
	float duty_applied;
	uint32_t rng;
	float max_abs_i;       /* largest true current since the last reset_stats */

	FILE *log;             /* CSV, one line per ms, may be NULL */
};

void sim_init(struct sim *s, const struct mc_config *cfg, FILE *log);
void sim_run(struct sim *s, double seconds);

#endif
