/*
 * Controller settings for the 12 V 30:1 gearmotor, used by the firmware and
 * the simulation. How the gains were chosen is in the README.
 */
#include "mc_params.h"

const struct mc_config mc_default_cfg = {
	.ts_current = 1.0f / 20000.0f, /* 20 kHz, once per PWM period */
	.ts_speed = 1.0f / 1000.0f,    /* 1 kHz */
	.counts_per_rev = 64.0f * 30.0f,

	.speed_max = 300.0f,
	.ramp_rate = 800.0f,
	.i_max = 3.0f,
	.i_trip = 6.0f,
	.v_min = 9.0f,
	.v_max = 16.0f,
	.v_debounce = 20,              /* 1 ms */
	.stall_time = 0.5f,
	.stall_speed = 10.0f,
	.speed_filter = 0.1f,

	/* current loop: zero cancels the L/R pole, about 1 kHz bandwidth */
	.kp_i = 6.3f,
	.ki_i = 13700.0f,

	/* speed loop: crossover about 68 rad/s (11 Hz), PI zero at ki/kp = 10 rad/s, well below it */
	.kp_w = 0.06f,
	.ki_w = 0.6f,
};
