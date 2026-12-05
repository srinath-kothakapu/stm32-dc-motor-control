#include <math.h>
#include <string.h>
#include "dc_motor.h"

#define TWO_PI 6.283185307179586

/*
 * Stall current 5.5 A at 12 V -> R = 2.18 ohm. No-load speed about
 * 10 000 rpm at the motor (333 rpm after 30:1) at 0.2 A -> ke = 0.011 V s/rad.
 * L, J and B are typical values for this motor size, not measured.
 */
const struct dc_motor_params dc_motor_12v_30to1 = {
	.R = 2.18,
	.L = 1.0e-3,
	.ke = 0.0110,
	.J = 3.1e-6,
	.B = 2.1e-6,
	.gear = 30.0,
	.cpr = 64.0,
};

void dc_motor_init(struct dc_motor *m, const struct dc_motor_params *p)
{
	memset(m, 0, sizeof(*m));
	m->p = *p;
}

void dc_motor_step(struct dc_motor *m, double v_bridge, double vbus, double dt)
{
	const struct dc_motor_params *p = &m->p;
	double v = v_bridge;
	double torque;

	if (m->hiz) {
		/* bridge off: the freewheeling current pushes against the full bus voltage */
		if (m->i > 0) {
			v = -vbus;
		} else if (m->i < 0) {
			v = vbus;
		} else {
			v = p->ke * m->w; /* no current: terminals just follow the back-EMF */
		}
	}

	{
		double i_old = m->i;

		m->i += dt * (v - p->R * m->i - p->ke * m->w) / p->L;
		if (m->hiz && (i_old > 0) != (m->i > 0)) {
			m->i = 0; /* diodes stop conducting at zero */
		}
	}

	if (m->locked) {
		m->w = 0;
	} else {
		torque = p->ke * m->i - p->B * m->w - m->load / p->gear;
		m->w += dt * torque / p->J;
	}
	m->theta += dt * m->w;
}

double dc_motor_rpm_out(const struct dc_motor *m)
{
	return m->w / m->p.gear * 60.0 / TWO_PI;
}

uint16_t dc_motor_encoder(const struct dc_motor *m)
{
	double counts = floor(m->theta / TWO_PI * m->p.cpr);

	return (uint16_t)(int64_t)counts;
}
