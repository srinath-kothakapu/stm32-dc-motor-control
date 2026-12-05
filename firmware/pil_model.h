/*
 * Processor-in-the-loop plant for running the firmware in Renode.
 *
 * Renode models the STM32F4 timers, GPIO and UART but not the ADC or a
 * motor. So in the PIL build a small motor model runs inside the TIM1
 * update interrupt: it produces the ADC counts and the encoder count the
 * real board would give, and it reads the bridge command back from the
 * TIM1 and GPIO registers the firmware just wrote. The control code in
 * between is the normal firmware.
 */
#ifndef PIL_MODEL_H
#define PIL_MODEL_H

#include <stdint.h>
#include <stdbool.h>

void pil_inputs(uint16_t *raw_i, uint16_t *raw_v, uint16_t *enc);
void pil_apply(void);

void pil_lock(bool locked);
void pil_set_vbus(float volts);
float pil_vbus(void);

#endif
