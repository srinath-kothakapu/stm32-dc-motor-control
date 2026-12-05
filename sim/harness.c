#include <math.h>
#include "harness.h"
#include "board.h"

/* small deterministic noise, about +-2 ADC counts */
static float noise(struct sim *s)
{
	s->rng = s->rng * 1664525u + 1013904223u;
	return ((float)(s->rng >> 8) / 16777216.0f - 0.5f) * 4.0f;
}

static uint16_t adc(float volts, float n)
{
	float c = volts / ADC_VREF * ADC_FULL_SCALE + n;

	if (c < 0) {
		c = 0;
	}
	if (c > ADC_FULL_SCALE) {
		c = ADC_FULL_SCALE;
	}
	return (uint16_t)lroundf(c);
}

static uint16_t adc_current(struct sim *s)
{
	return adc(1.65f + (float)s->motor.i * CURRENT_V_PER_A, noise(s));
}

void sim_init(struct sim *s, const struct mc_config *cfg, FILE *log)
{
	double sum = 0;

	*s = (struct sim){ 0 };
	dc_motor_init(&s->motor, &dc_motor_12v_30to1);
	mc_init(&s->mc, cfg);
	s->vbus = 12.0;
	s->rng = 12345;
	s->log = log;

	/* the firmware measures the sensor offset with the motor off: 256 samples */
	for (int i = 0; i < 256; i++) {
		sum += adc_current(s);
	}
	s->adc_zero = (float)(sum / 256.0);
	s->enc_prev = dc_motor_encoder(&s->motor);

	if (log) {
		fprintf(log, "t_s,target_rpm,ref_rpm,speed_rpm,true_rpm,i_ref_a,i_meas_a,i_true_a,duty,vbus_v,state,faults\n");
	}
}

void sim_run(struct sim *s, double seconds)
{
	const double tc = s->mc.cfg.ts_current;
	const double dt = tc / SIM_SUBSTEPS;
	const uint32_t speed_div = (uint32_t)lround(s->mc.cfg.ts_speed / tc);
	double end = s->t + seconds;

	while (s->t < end - 1e-12) {
		/* ADC samples at the start of the period (the PWM centre on the STM32) */
		float i_meas = adc_to_current(adc_current(s), s->adc_zero);
		float vbus_meas = adc_to_vbus(adc((float)(s->vbus * VBUS_RATIO), noise(s)));
		float duty = mc_current_step(&s->mc, i_meas, vbus_meas, s->driver_fault);

		if (++s->ticks % speed_div == 0) {
			uint16_t enc = dc_motor_encoder(&s->motor);

			mc_speed_step(&s->mc, mc_encoder_delta(enc, s->enc_prev));
			s->enc_prev = enc;
		}

		/* the new duty takes effect in the next period; in FAULT the bridge is switched off */
		s->motor.hiz = s->mc.state == MC_FAULT;
		for (int k = 0; k < SIM_SUBSTEPS; k++) {
			dc_motor_step(&s->motor, s->duty_applied * s->vbus, s->vbus, dt);
			if (fabs(s->motor.i) > s->max_abs_i) {
				s->max_abs_i = (float)fabs(s->motor.i);
			}
		}
		s->duty_applied = duty;
		s->t += tc;

		if (s->log && s->ticks % 20 == 0) {
			fprintf(s->log, "%.4f,%.1f,%.2f,%.2f,%.2f,%.3f,%.3f,%.3f,%.4f,%.2f,%d,%u\n",
				s->t, s->mc.speed_target, s->mc.speed_ref, s->mc.speed, dc_motor_rpm_out(&s->motor),
				s->mc.i_ref, s->mc.i_meas, s->motor.i, s->mc.duty, s->vbus, s->mc.state, s->mc.faults);
		}
	}
}
