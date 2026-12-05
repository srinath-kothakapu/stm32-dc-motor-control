/*
 * Unit tests (UT) for the control blocks and system tests (ST) of the whole
 * control loop against the motor model. IDs match docs/requirements.md.
 */
#include <math.h>
#include <stdio.h>
#include "motor_ctrl.h"
#include "mc_params.h"
#include "harness.h"

static int failures;
static const char *current;

#define CHECK(cond)                                                          \
	do {                                                                     \
		if (!(cond)) {                                                       \
			printf("FAIL %s line %d: %s\n", current, __LINE__, #cond);        \
			failures++;                                                      \
		}                                                                    \
	} while (0)

#define REPORT(...) printf("  " __VA_ARGS__)

/* UT-01: PI output stays in its limits and the integrator does not wind up */
static void ut_pi(void)
{
	struct pi c;

	current = "UT-01";
	pi_init(&c, 1.0f, 100.0f, 0.001f, -5.0f, 5.0f);
	for (int i = 0; i < 10000; i++) {
		CHECK(pi_step(&c, 10.0f) == 5.0f);
	}
	CHECK(c.integ < 5.0f);                 /* stopped when saturated */
	CHECK(pi_step(&c, -1.0f) < 5.0f);      /* reacts at once when the error turns */

	pi_init(&c, 2.0f, 0.0f, 0.001f, -10.0f, 10.0f);
	CHECK(fabsf(pi_step(&c, 1.5f) - 3.0f) < 1e-6f);
}

/* UT-02: the ramp limits the rate of change in both directions */
static void ut_ramp(void)
{
	struct ramp r = { 100.0f, 0.0f };

	current = "UT-02";
	CHECK(fabsf(ramp_step(&r, 50.0f, 0.1f) - 10.0f) < 1e-5f);
	for (int i = 0; i < 10; i++) {
		ramp_step(&r, 50.0f, 0.1f);
	}
	CHECK(r.value == 50.0f);
	CHECK(fabsf(ramp_step(&r, -50.0f, 0.1f) - 40.0f) < 1e-5f);
}

/* UT-03: encoder difference across the 16-bit counter wrap-around */
static void ut_encoder(void)
{
	current = "UT-03";
	CHECK(mc_encoder_delta(10, 65530) == 16);
	CHECK(mc_encoder_delta(65530, 10) == -16);
	CHECK(mc_encoder_delta(1000, 1000) == 0);
}

/* UT-04: speed from encoder counts: 32 counts per ms = 1 rev/60 ms = 1000 rpm */
static void ut_speed(void)
{
	struct mc m;
	struct mc_config c = mc_default_cfg;

	current = "UT-04";
	c.speed_filter = 1.0f;
	mc_init(&m, &c);
	mc_speed_step(&m, 32);
	CHECK(fabsf(m.speed - 1000.0f) < 0.01f);
}

/* UT-05: faults are latched and can only be cleared when the cause is gone */
static void ut_faults(void)
{
	struct mc m;

	current = "UT-05";
	mc_init(&m, &mc_default_cfg);
	mc_start(&m);
	CHECK(mc_current_step(&m, 0.0f, 12.0f, true) == 0.0f);
	CHECK(m.state == MC_FAULT && (m.faults & MC_FAULT_DRIVER));
	CHECK(!mc_clear_faults(&m, 0.0f, 12.0f, true));   /* pin still low */
	CHECK(mc_clear_faults(&m, 0.0f, 12.0f, false));
	CHECK(m.state == MC_IDLE && m.faults == 0);
	mc_start(&m);
	mc_current_step(&m, 7.0f, 12.0f, false);
	CHECK(m.faults & MC_FAULT_OVERCURRENT);
	mc_start(&m);                                       /* start is ignored in FAULT */
	CHECK(m.state == MC_FAULT);
}

static struct sim s;

static void start_at(float rpm)
{
	sim_init(&s, &mc_default_cfg, NULL);
	mc_start(&s.mc);
	mc_set_speed(&s.mc, rpm);
}

static double rpm(void)
{
	return dc_motor_rpm_out(&s.motor);
}

/* ST-01: speed step 0 -> 200 rpm: <= 10 % overshoot, within 2 % after 0.5 s, no error at the end */
static void st_step(void)
{
	double peak = 0, settled = -1;

	current = "ST-01";
	start_at(200);
	for (int k = 0; k < 1000; k++) {
		sim_run(&s, 0.001);
		peak = rpm() > peak ? rpm() : peak;
		if (fabs(rpm() - 200) > 4) {
			settled = -1;
		} else if (settled < 0) {
			settled = s.t;
		}
	}
	REPORT("step 0->200 rpm: peak %.1f rpm, within 2 %% from %.3f s, end %.1f rpm, max %.2f A\n",
	       peak, settled, rpm(), s.max_abs_i);
	CHECK(peak <= 220.0);
	CHECK(settled > 0 && settled <= 0.5);
	CHECK(fabs(s.mc.speed - 200) < 2.0);
}

/* ST-02: hard start without ramp: the current never goes over the limit (3 A + 10 %) */
static void st_current_limit(void)
{
	struct mc_config c = mc_default_cfg;

	current = "ST-02";
	c.ramp_rate = 1e6f;
	sim_init(&s, &c, NULL);
	mc_start(&s.mc);
	mc_set_speed(&s.mc, 300);
	sim_run(&s, 0.3);
	REPORT("hard start to 300 rpm: max current %.2f A (limit 3.0 A, motor stall current 5.5 A)\n", s.max_abs_i);
	CHECK(s.max_abs_i <= 3.3f);
	CHECK(s.max_abs_i >= 2.7f); /* it does use the current it is allowed */
}

/* ST-03: load step 0.5 N m at 200 rpm: dip below 20 %, back within 2 % after 0.5 s */
static void st_load_step(void)
{
	double low = 1e9;

	current = "ST-03";
	start_at(200);
	sim_run(&s, 1.0);
	s.motor.load = 0.5;
	for (int k = 0; k < 500; k++) {
		sim_run(&s, 0.001);
		low = rpm() < low ? rpm() : low;
	}
	REPORT("0.5 N m load step at 200 rpm: lowest %.1f rpm, after 0.5 s %.1f rpm, current %.2f A\n",
	       low, rpm(), s.motor.i);
	CHECK(low >= 160.0);
	CHECK(fabs(s.mc.speed - 200) < 4.0);
}

/* ST-04: reversing from +200 to -200 rpm stays inside the current limit */
static void st_reverse(void)
{
	current = "ST-04";
	start_at(200);
	sim_run(&s, 1.0);
	s.max_abs_i = 0;
	mc_set_speed(&s.mc, -200);
	sim_run(&s, 1.0);
	REPORT("reverse +200 -> -200 rpm: end %.1f rpm, max %.2f A\n", rpm(), s.max_abs_i);
	CHECK(fabs(s.mc.speed + 200) < 4.0);
	CHECK(s.max_abs_i <= 3.3f);
}

/* ST-05: supply drop 12 -> 10 V: speed held thanks to bus-voltage compensation */
static void st_vbus(void)
{
	current = "ST-05";
	start_at(200);
	sim_run(&s, 1.0);
	s.vbus = 10.0;
	sim_run(&s, 0.5);
	REPORT("supply 12 -> 10 V: %.1f rpm, state %d\n", rpm(), s.mc.state);
	CHECK(s.mc.state == MC_RUN && fabs(s.mc.speed - 200) < 4.0);
}

/* ST-06: locked rotor: stall fault after about 0.5 s, then no current */
static void st_stall(void)
{
	double t0;

	current = "ST-06";
	start_at(200);
	sim_run(&s, 0.5);
	s.motor.locked = true;
	t0 = s.t;
	while (s.mc.state == MC_RUN && s.t - t0 < 2.0) {
		sim_run(&s, 0.001);
	}
	sim_run(&s, 0.01);
	REPORT("locked rotor: STALL after %.3f s, current then %.3f A\n", s.t - 0.01 - t0, s.motor.i);
	CHECK(s.mc.faults == MC_FAULT_STALL);
	CHECK(s.t - 0.01 - t0 < 0.7);
	CHECK(fabs(s.motor.i) < 0.01);
}

/* ST-07: short circuit at the motor terminals: overcurrent trip within 2 PWM periods */
static void st_short(void)
{
	uint32_t t0;

	current = "ST-07";
	start_at(200);
	sim_run(&s, 0.5);
	s.motor.p.R = 0.05;   /* short: only wiring resistance and inductance left */
	s.motor.p.L = 20e-6;
	s.motor.p.ke = 0.0;
	t0 = s.ticks;
	while (s.mc.state == MC_RUN && s.ticks - t0 < 100) {
		sim_run(&s, s.mc.cfg.ts_current);
	}
	REPORT("short circuit: OVERCURRENT after %u PWM periods (%.0f us)\n",
	       s.ticks - t0, (s.ticks - t0) * 50.0);
	CHECK(s.mc.faults & MC_FAULT_OVERCURRENT);
	CHECK(s.ticks - t0 <= 2);
}

/* ST-08: under- and overvoltage trip after the 1 ms debounce, short dips are ignored */
static void st_voltage(void)
{
	current = "ST-08";
	start_at(100);
	sim_run(&s, 0.3);
	s.vbus = 8.0;
	sim_run(&s, 0.0005);           /* 0.5 ms dip: ignored */
	s.vbus = 12.0;
	sim_run(&s, 0.01);
	CHECK(s.mc.state == MC_RUN);
	s.vbus = 8.0;
	sim_run(&s, 0.002);
	CHECK(s.mc.faults & MC_FAULT_UNDERVOLTAGE);

	start_at(100);
	sim_run(&s, 0.3);
	s.vbus = 18.0;
	sim_run(&s, 0.002);
	CHECK(s.mc.faults & MC_FAULT_OVERVOLTAGE);
	CHECK(!mc_clear_faults(&s.mc, 0.0f, 18.0f, false)); /* still too high */
	REPORT("8 V and 18 V supply: UNDERVOLTAGE and OVERVOLTAGE after the 1 ms debounce\n");
}

/* ST-09: after a fault the drive restarts only after clear + start */
static void st_restart(void)
{
	current = "ST-09";
	start_at(150);
	sim_run(&s, 0.3);
	s.driver_fault = true;
	sim_run(&s, 0.001);
	CHECK(s.mc.state == MC_FAULT);
	s.driver_fault = false;
	sim_run(&s, 0.3);
	CHECK(s.mc.state == MC_FAULT && s.mc.duty == 0.0f && fabs(s.motor.i) < 0.01); /* stays off by itself (the shaft coasts) */
	CHECK(mc_clear_faults(&s.mc, 0.0f, 12.0f, false));
	mc_start(&s.mc);
	sim_run(&s, 1.0);
	CHECK(s.mc.state == MC_RUN && fabs(s.mc.speed - 150) < 3.0);
}

int main(void)
{
	printf("unit tests\n");
	ut_pi();
	ut_ramp();
	ut_encoder();
	ut_speed();
	ut_faults();
	printf("system tests against the motor model\n");
	st_step();
	st_current_limit();
	st_load_step();
	st_reverse();
	st_vbus();
	st_stall();
	st_short();
	st_voltage();
	st_restart();

	if (failures) {
		printf("%d check(s) failed\n", failures);
		return 1;
	}
	printf("all tests passed\n");
	return 0;
}
