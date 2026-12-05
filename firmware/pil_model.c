#include "pil_model.h"
#include "stm32f4xx.h"
#include "board.h"

/*
 * Same motor as sim/dc_motor.c (12 V, 30:1, 64 CPR), but in float and
 * with the encoder kept as an integer count, so it is cheap enough to run
 * at 20 kHz on the emulated M4F.
 */
#define R_OHM     2.18f
#define L_H       1.0e-3f
#define KE        0.0110f
#define J_KGM2    3.1e-6f
#define B_NMS     2.1e-6f
#define CPR       64.0f
#define TWO_PI    6.2831853f

#define SUBSTEPS  2
#define DT        (1.0f / 20000.0f / SUBSTEPS)

#define ADC_FS    ADC_FULL_SCALE
#define VREF      ADC_VREF

static float i_a;          /* winding current */
static float w;            /* motor shaft speed, rad/s */
static float frac;         /* encoder position inside one count */
static uint16_t counts;    /* what TIM3->CNT would show */
static float vbus = 12.0f;
static bool locked;

/* last command read from the registers */
static float v_cmd;
static bool hiz = true;

static uint16_t to_adc(float volts)
{
	float c = volts / VREF * ADC_FS + 0.5f;

	if (c < 0.0f) {
		c = 0.0f;
	}
	if (c > ADC_FS) {
		c = ADC_FS;
	}
	return (uint16_t)c;
}

static void step(float dt)
{
	float v = v_cmd;
	float i_old = i_a;

	if (hiz) {
		/* bridge off: current freewheels through the body diodes into the supply */
		v = i_a > 0.0f ? -vbus : (i_a < 0.0f ? vbus : KE * w);
	}
	i_a += dt * (v - R_OHM * i_a - KE * w) / L_H;
	if (hiz && (i_old > 0.0f) != (i_a > 0.0f)) {
		i_a = 0.0f;
	}

	if (locked) {
		w = 0.0f;
	} else {
		w += dt * (KE * i_a - B_NMS * w) / J_KGM2;
	}

	frac += dt * w / TWO_PI * CPR;
	while (frac >= 1.0f) {
		frac -= 1.0f;
		counts++;
	}
	while (frac < 0.0f) {
		frac += 1.0f;
		counts--;
	}
}

void pil_inputs(uint16_t *raw_i, uint16_t *raw_v, uint16_t *enc)
{
	for (int k = 0; k < SUBSTEPS; k++) {
		step(DT);
	}
	/* 10 mOhm shunt, gain 20, centred at VREF/2 (see board.h) */
	*raw_i = to_adc(VREF / 2.0f + i_a * CURRENT_V_PER_A);
	*raw_v = to_adc(vbus * VBUS_RATIO);
	*enc = counts;
}

void pil_apply(void)
{
	float duty = (float)TIM1->CCR1 / (float)TIM1->ARR;
	bool forward = (GPIOA->ODR & (1u << 9)) != 0;      /* PH */
	bool enabled = (GPIOB->ODR & (1u << 10)) != 0;     /* nSLEEP */

	if (duty > 1.0f) {
		duty = 1.0f;
	}
	hiz = !enabled;
	v_cmd = (forward ? duty : -duty) * vbus;
}

void pil_lock(bool on)
{
	locked = on;
}

void pil_set_vbus(float volts)
{
	vbus = volts;
}

float pil_vbus(void)
{
	return vbus;
}
