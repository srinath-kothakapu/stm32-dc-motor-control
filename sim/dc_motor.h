/*
 * Model of a brushed DC gearmotor on an H-bridge, for testing the control
 * code on the PC. Electrical: L di/dt = V - R i - ke w. Mechanical:
 * J dw/dt = kt i - B w - T_load / gear. Averaged PWM (no switching ripple).
 */
#ifndef DC_MOTOR_H
#define DC_MOTOR_H

#include <stdint.h>
#include <stdbool.h>

struct dc_motor_params {
	double R;        /* winding resistance, ohm */
	double L;        /* winding inductance, H */
	double ke;       /* back-EMF constant at the motor shaft, V s/rad (= kt in N m/A) */
	double J;        /* inertia at the motor shaft (rotor + reflected load), kg m^2 */
	double B;        /* viscous friction at the motor shaft, N m s/rad */
	double gear;     /* gear ratio */
	double cpr;      /* encoder counts per motor revolution (4x decoded) */
};

/* a 12 V, 30:1 gearmotor with a 64 CPR encoder (typical datasheet values, see README) */
extern const struct dc_motor_params dc_motor_12v_30to1;

struct dc_motor {
	struct dc_motor_params p;
	double i;          /* A */
	double w;          /* motor shaft, rad/s */
	double theta;      /* motor shaft, rad */
	double load;       /* load torque at the output shaft, N m */
	bool locked;       /* rotor blocked */
	bool hiz;          /* bridge off: current decays through the body diodes */
};

void dc_motor_init(struct dc_motor *m, const struct dc_motor_params *p);
void dc_motor_step(struct dc_motor *m, double v_bridge, double vbus, double dt);
double dc_motor_rpm_out(const struct dc_motor *m);

/* 16-bit hardware encoder counter, as TIM3 would show it */
uint16_t dc_motor_encoder(const struct dc_motor *m);

#endif
