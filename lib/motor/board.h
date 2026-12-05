/*
 * Scaling of the measured signals on the planned board. Shared by the
 * firmware and the simulation so both convert ADC counts the same way.
 *
 *   current: 10 mOhm shunt in series with the motor, INA240A1 (gain 20,
 *            bidirectional, output centred at 1.65 V) -> 0.2 V/A, +-8 A range
 *   bus:     47 k / 6.8 k divider -> 0.1264 V/V, up to 26 V
 *   ADC:     12 bit, 3.3 V reference
 */
#ifndef BOARD_H
#define BOARD_H

#include <stdint.h>

#define ADC_FULL_SCALE   4095.0f
#define ADC_VREF         3.3f
#define CURRENT_V_PER_A  (0.010f * 20.0f)
#define VBUS_RATIO       (6.8f / (47.0f + 6.8f))

static inline float adc_to_current(uint16_t counts, float zero_counts)
{
	return ((float)counts - zero_counts) * (ADC_VREF / ADC_FULL_SCALE) / CURRENT_V_PER_A;
}

static inline float adc_to_vbus(uint16_t counts)
{
	return (float)counts * (ADC_VREF / ADC_FULL_SCALE) / VBUS_RATIO;
}

#endif
