#include <string.h>
#include "motor_ctrl.h"

static float clampf(float v, float lo, float hi)
{
	return v < lo ? lo : (v > hi ? hi : v);
}

static float absf(float v)
{
	return v < 0 ? -v : v;
}

void pi_init(struct pi *c, float kp, float ki, float ts, float out_min, float out_max)
{
	c->kp = kp;
	c->ki = ki;
	c->ts = ts;
	c->out_min = out_min;
	c->out_max = out_max;
	c->integ = 0;
}

void pi_reset(struct pi *c)
{
	c->integ = 0;
}

/*
 * Clamping anti-windup: the integrator only runs while the output is not
 * saturated, or when the error would pull it back out of saturation.
 * Without this, a long start at the current limit charges the integrator
 * and the speed overshoots badly afterwards.
 */
float pi_step(struct pi *c, float err)
{
	float p = c->kp * err;
	float next = c->integ + c->ki * c->ts * err;
	float out = p + next;

	if ((out > c->out_max && err > 0) || (out < c->out_min && err < 0)) {
		out = p + c->integ; /* keep the integrator where it is */
	} else {
		c->integ = next;
	}
	return clampf(out, c->out_min, c->out_max);
}

float ramp_step(struct ramp *r, float target, float ts)
{
	float step = r->rate * ts;

	if (target > r->value + step) {
		r->value += step;
	} else if (target < r->value - step) {
		r->value -= step;
	} else {
		r->value = target;
	}
	return r->value;
}

void mc_init(struct mc *m, const struct mc_config *cfg)
{
	memset(m, 0, sizeof(*m));
	m->cfg = *cfg;
	m->state = MC_IDLE;
	m->ramp.rate = cfg->ramp_rate;
	pi_init(&m->pi_i, cfg->kp_i, cfg->ki_i, cfg->ts_current, -cfg->v_max, cfg->v_max);
	pi_init(&m->pi_w, cfg->kp_w, cfg->ki_w, cfg->ts_speed, -cfg->i_max, cfg->i_max);
}

void mc_set_speed(struct mc *m, float rpm)
{
	m->speed_target = clampf(rpm, -m->cfg.speed_max, m->cfg.speed_max);
}

static void outputs_off(struct mc *m)
{
	m->duty = 0;
	m->v_out = 0;
	m->i_ref = 0;
	pi_reset(&m->pi_i);
	pi_reset(&m->pi_w);
}

void mc_start(struct mc *m)
{
	if (m->state == MC_IDLE) {
		outputs_off(m);
		m->ramp.value = m->speed; /* start from where the shaft is */
		m->stall_ticks = 0;
		m->state = MC_RUN;
	}
}

void mc_stop(struct mc *m)
{
	if (m->state == MC_RUN) {
		m->state = MC_IDLE;
	}
	outputs_off(m);
}

static void trip(struct mc *m, uint32_t fault)
{
	m->faults |= fault;
	m->state = MC_FAULT;
	outputs_off(m);
}

bool mc_clear_faults(struct mc *m, float i_meas, float vbus, bool driver_fault)
{
	if (m->state != MC_FAULT) {
		return true;
	}
	/* only if the reason is really gone */
	if (absf(i_meas) > m->cfg.i_max || vbus < m->cfg.v_min || vbus > m->cfg.v_max || driver_fault) {
		return false;
	}
	m->faults = 0;
	m->uv_count = m->ov_count = 0;
	m->stall_ticks = 0;
	m->state = MC_IDLE;
	return true;
}

float mc_current_step(struct mc *m, float i_meas, float vbus, bool driver_fault)
{
	m->i_meas = i_meas;

	/* protections run in every state, first thing in the interrupt */
	if (absf(i_meas) > m->cfg.i_trip) {
		trip(m, MC_FAULT_OVERCURRENT); /* hard limit: no debounce */
	}
	if (driver_fault) {
		trip(m, MC_FAULT_DRIVER);
	}
	m->uv_count = vbus < m->cfg.v_min ? (uint16_t)(m->uv_count + 1) : 0;
	m->ov_count = vbus > m->cfg.v_max ? (uint16_t)(m->ov_count + 1) : 0;
	if (m->uv_count >= m->cfg.v_debounce) {
		trip(m, MC_FAULT_UNDERVOLTAGE);
	}
	if (m->ov_count >= m->cfg.v_debounce) {
		trip(m, MC_FAULT_OVERVOLTAGE);
	}

	if (m->state != MC_RUN) {
		m->duty = 0;
		return 0;
	}

	/*
	 * The PI gives a voltage. Dividing by the measured bus voltage makes
	 * the loop gain independent of the supply, so a weak battery doesn't
	 * change how the motor behaves.
	 */
	m->pi_i.out_min = -vbus;
	m->pi_i.out_max = vbus;
	m->v_out = pi_step(&m->pi_i, m->i_ref - i_meas);
	m->duty = vbus > 1.0f ? clampf(m->v_out / vbus, -1.0f, 1.0f) : 0.0f;
	return m->duty;
}

int32_t mc_encoder_delta(uint16_t now, uint16_t before)
{
	return (int16_t)(uint16_t)(now - before);
}

void mc_speed_step(struct mc *m, int32_t encoder_delta)
{
	const struct mc_config *c = &m->cfg;
	float rpm = (float)encoder_delta / c->counts_per_rev * 60.0f / c->ts_speed;

	m->speed += c->speed_filter * (rpm - m->speed);
	if (m->state != MC_RUN) {
		return;
	}

	m->speed_ref = ramp_step(&m->ramp, m->speed_target, c->ts_speed);
	m->i_ref = pi_step(&m->pi_w, m->speed_ref - m->speed);

	/* stall: asking for (almost) full current but the shaft does not turn */
	if (absf(m->i_ref) >= 0.95f * c->i_max && absf(m->speed) < c->stall_speed) {
		m->stall_ticks++;
		if ((float)m->stall_ticks * c->ts_speed >= c->stall_time) {
			trip(m, MC_FAULT_STALL);
		}
	} else {
		m->stall_ticks = 0;
	}
}
