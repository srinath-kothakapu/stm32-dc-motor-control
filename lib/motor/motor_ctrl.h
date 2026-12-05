/*
 * Cascaded control for a brushed DC motor on an H-bridge:
 *
 *   speed ref -> ramp -> speed PI (1 kHz) -> current ref (limited)
 *                -> current PI (20 kHz) -> voltage -> / Vbus -> PWM duty
 *
 * plus the protections a drive needs: overcurrent trip, stall detection,
 * under- and overvoltage, and the driver's own fault pin. Every fault is
 * latched; the bridge stays off until the fault is gone and cleared.
 *
 * Plain C with float (the STM32F4 has an FPU), no hardware access, so the
 * same file runs in the firmware and in the PC simulation.
 */
#ifndef MOTOR_CTRL_H
#define MOTOR_CTRL_H

#include <stdint.h>
#include <stdbool.h>

/* PI controller with clamping anti-windup */
struct pi {
	float kp, ki;      /* ki in 1/s */
	float ts;          /* sample time in s */
	float out_min, out_max;
	float integ;
};

void pi_init(struct pi *c, float kp, float ki, float ts, float out_min, float out_max);
float pi_step(struct pi *c, float err);
void pi_reset(struct pi *c);

/* rate limiter for the speed reference */
struct ramp {
	float rate;        /* units per second */
	float value;
};

float ramp_step(struct ramp *r, float target, float ts);

enum mc_state { MC_IDLE, MC_RUN, MC_FAULT };

enum mc_fault {
	MC_FAULT_OVERCURRENT  = 1u << 0,
	MC_FAULT_STALL        = 1u << 1,
	MC_FAULT_UNDERVOLTAGE = 1u << 2,
	MC_FAULT_OVERVOLTAGE  = 1u << 3,
	MC_FAULT_DRIVER       = 1u << 4,
};

struct mc_config {
	float ts_current;      /* current loop period, s */
	float ts_speed;        /* speed loop period, s */
	float counts_per_rev;  /* encoder counts per output shaft revolution (4x decoded) */

	float speed_max;       /* rpm at the output shaft */
	float ramp_rate;       /* rpm/s */
	float i_max;           /* current limit, A */
	float i_trip;          /* overcurrent trip, A (above i_max) */
	float v_min, v_max;    /* allowed bus voltage, V */
	uint16_t v_debounce;   /* current-loop samples outside the range before a fault */
	float stall_time;      /* s at the current limit without moving */
	float stall_speed;     /* rpm below which the motor counts as not moving */
	float speed_filter;    /* 0..1, weight of the newest speed sample */

	float kp_i, ki_i;      /* current PI: V/A, 1/s */
	float kp_w, ki_w;      /* speed PI: A/rpm, 1/s */
};

struct mc {
	struct mc_config cfg;
	enum mc_state state;
	uint32_t faults;

	struct pi pi_i, pi_w;
	struct ramp ramp;

	float speed_target;    /* rpm, what the user asked for */
	float speed_ref;       /* rpm, after the ramp */
	float speed;           /* rpm, measured and filtered */
	float i_ref, i_meas;   /* A */
	float v_out;           /* V, output of the current PI */
	float duty;            /* -1..1 */

	uint32_t stall_ticks;
	uint16_t uv_count, ov_count;
};

void mc_init(struct mc *m, const struct mc_config *cfg);
void mc_set_speed(struct mc *m, float rpm);
void mc_start(struct mc *m);
void mc_stop(struct mc *m);

/* clears the faults if their causes are gone; returns true if the drive is no longer in FAULT */
bool mc_clear_faults(struct mc *m, float i_meas, float vbus, bool driver_fault);

/*
 * Current loop, called at 1/ts_current (in the ADC interrupt on the STM32).
 * Returns the PWM duty for the H-bridge, -1..1 (sign = direction).
 */
float mc_current_step(struct mc *m, float i_meas, float vbus, bool driver_fault);

/* speed loop, called at 1/ts_speed with the encoder counts since the last call */
void mc_speed_step(struct mc *m, int32_t encoder_delta);

/* encoder counter difference that survives the 16-bit wrap-around */
int32_t mc_encoder_delta(uint16_t now, uint16_t before);

#endif
