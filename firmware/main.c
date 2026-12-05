/*
 * DC motor control on a NUCLEO-F446RE, register level (CMSIS only).
 *
 *   TIM1 CH1 (PA8, D7)   20 kHz centre-aligned PWM -> DRV8874 EN
 *   PA9 (D8)             direction                 -> DRV8874 PH
 *   PB10 (D6)            bridge on/off             -> DRV8874 nSLEEP
 *   PB4 (D5)             driver fault, active low  <- DRV8874 nFAULT
 *   PA0 (A0)             motor current             <- INA240A1 + 10 mOhm shunt
 *   PA1 (A1)             bus voltage               <- 47 k / 6.8 k divider
 *   PA6/PA7 (D12/D11)    encoder A/B               -> TIM3 encoder mode
 *   PA2/PA3              USART2 to the ST-LINK virtual COM port, 115200 baud
 *   PA5 (LD2)            on while running, blinks on a fault
 *
 * TIM1 starts an injected ADC conversion of both channels in the middle of
 * every PWM on-pulse, where the motor current equals its average. The ADC
 * interrupt runs the current loop at 20 kHz and every 20th time the speed
 * loop. Everything else (commands, telemetry) is in the main loop.
 *
 * Status: builds in CI with arm-none-eabi-gcc. Not tested on hardware yet.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "stm32f4xx.h"
#include "motor_ctrl.h"
#include "mc_params.h"
#include "board.h"

#ifndef PIL
#define PIL 0
#endif
#if PIL
#include "pil_model.h"
#endif

#define CPU_HZ       84000000u
#define PWM_HZ       20000u
#define PWM_ARR      (CPU_HZ / (2u * PWM_HZ)) /* centre-aligned counts up and down: 2100 */
#define SPEED_DIV    20u                      /* 20 kHz / 20 = 1 kHz speed loop */
#define CAL_SAMPLES  1024u

static struct mc m;
static volatile uint32_t ms;
static volatile uint32_t isr_count;
static volatile uint32_t isr_max_cycles;

/* offset calibration of the current sensor, done in the ISR before the bridge is on */
static volatile uint32_t cal_left = CAL_SAMPLES;
static uint32_t cal_sum;
static float i_zero;

/* ------------------------------------------------------------------ setup */

static void clock_84mhz(void)
{
	/* HSI 16 MHz / M 16 * N 336 / P 4 = 84 MHz. Only defined PLLCFGR fields are written. */
	FLASH->ACR = FLASH_ACR_ICEN | FLASH_ACR_DCEN | FLASH_ACR_PRFTEN | FLASH_ACR_LATENCY_2WS;
	RCC->PLLCFGR = (16u << RCC_PLLCFGR_PLLM_Pos) | (336u << RCC_PLLCFGR_PLLN_Pos) |
		       (1u << RCC_PLLCFGR_PLLP_Pos) | (7u << RCC_PLLCFGR_PLLQ_Pos) |
		       (2u << RCC_PLLCFGR_PLLR_Pos); /* PLLSRC = HSI */
	RCC->CR |= RCC_CR_PLLON;
	while (!(RCC->CR & RCC_CR_PLLRDY)) {
	}
	RCC->CFGR = RCC_CFGR_PPRE1_DIV2 | RCC_CFGR_SW_PLL; /* APB1 42 MHz, APB2 84 MHz */
	while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {
	}
	SystemCoreClock = CPU_HZ;
}

static void gpio_mode(GPIO_TypeDef *g, uint32_t pin, uint32_t mode, uint32_t af)
{
	g->MODER = (g->MODER & ~(3u << (2 * pin))) | (mode << (2 * pin));
	if (mode == 2u) {
		g->OSPEEDR |= 3u << (2 * pin);
		g->AFR[pin / 8] = (g->AFR[pin / 8] & ~(0xFu << (4 * (pin % 8)))) | (af << (4 * (pin % 8)));
	}
}

static void gpio_setup(void)
{
	RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN;
	GPIOB->BSRR = 1u << (10 + 16);           /* nSLEEP low: bridge off before anything else */
	gpio_mode(GPIOB, 10, 1, 0);
	gpio_mode(GPIOA, 9, 1, 0);               /* PH */
	gpio_mode(GPIOA, 5, 1, 0);               /* LED */
	gpio_mode(GPIOB, 4, 0, 0);               /* nFAULT (PB4 is JTAG NJTRST after reset) */
	GPIOB->PUPDR = (GPIOB->PUPDR & ~(3u << 8)) | (1u << 8);
	gpio_mode(GPIOA, 8, 2, 1);               /* TIM1_CH1 */
	gpio_mode(GPIOA, 6, 2, 2);               /* TIM3_CH1 */
	gpio_mode(GPIOA, 7, 2, 2);               /* TIM3_CH2 */
	gpio_mode(GPIOA, 2, 2, 7);               /* USART2 TX */
	gpio_mode(GPIOA, 3, 2, 7);               /* USART2 RX */
	gpio_mode(GPIOA, 0, 3, 0);               /* analog */
	gpio_mode(GPIOA, 1, 3, 0);
}

static void pwm_setup(void)
{
	RCC->APB2ENR |= RCC_APB2ENR_TIM1EN;
	TIM1->PSC = 0;
	TIM1->ARR = PWM_ARR;
	TIM1->CCR1 = 0;
	TIM1->CCMR1 = (6u << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE; /* PWM mode 1, preload */
	TIM1->CCER = TIM_CCER_CC1E;
	TIM1->BDTR = TIM_BDTR_MOE;
	/* one update (and ADC trigger) per period, at the counter's low point = middle of the on-pulse */
	TIM1->RCR = 1;
	TIM1->CR2 = 2u << TIM_CR2_MMS_Pos;       /* TRGO = update */
	TIM1->CR1 = (1u << TIM_CR1_CMS_Pos) | TIM_CR1_ARPE;
	TIM1->EGR = TIM_EGR_UG;
#if PIL
	TIM1->SR = 0;
	TIM1->DIER = TIM_DIER_UIE;           /* PIL: run the control from the update interrupt */
	NVIC_SetPriority(TIM1_UP_TIM10_IRQn, 0);
	NVIC_EnableIRQ(TIM1_UP_TIM10_IRQn);
#endif
	TIM1->CR1 |= TIM_CR1_CEN;
}

static void encoder_setup(void)
{
	RCC->APB1ENR |= RCC_APB1ENR_TIM3EN;
	TIM3->CCMR1 = (1u << TIM_CCMR1_CC1S_Pos) | (1u << TIM_CCMR1_CC2S_Pos) |
		      (3u << TIM_CCMR1_IC1F_Pos) | (3u << TIM_CCMR1_IC2F_Pos); /* short input filter */
	TIM3->SMCR = 3u << TIM_SMCR_SMS_Pos;     /* encoder mode 3: count on both edges of A and B */
	TIM3->ARR = 0xFFFF;
	TIM3->CR1 = TIM_CR1_CEN;
}

static void adc_setup(void)
{
	RCC->APB2ENR |= RCC_APB2ENR_ADC1EN;
	ADC->CCR = 1u << ADC_CCR_ADCPRE_Pos;     /* 84 / 4 = 21 MHz */
	ADC1->SMPR2 = (1u << ADC_SMPR2_SMP0_Pos) | (1u << ADC_SMPR2_SMP1_Pos); /* 15 cycles */
	/* injected sequence of 2: JSQ3 = ch0 (current), JSQ4 = ch1 (bus) -> JDR1, JDR2 */
	ADC1->JSQR = (1u << ADC_JSQR_JL_Pos) | (0u << ADC_JSQR_JSQ3_Pos) | (1u << ADC_JSQR_JSQ4_Pos);
	ADC1->CR1 = ADC_CR1_SCAN | ADC_CR1_JEOCIE;
	ADC1->CR2 = (1u << ADC_CR2_JEXTEN_Pos) | (1u << ADC_CR2_JEXTSEL_Pos) | ADC_CR2_ADON; /* TIM1_TRGO */
	NVIC_SetPriority(ADC_IRQn, 0);
	NVIC_EnableIRQ(ADC_IRQn);
}

static void uart_setup(void)
{
	RCC->APB1ENR |= RCC_APB1ENR_USART2EN;
	USART2->BRR = (42000000u + 57600u) / 115200u;
	USART2->CR1 = USART_CR1_TE | USART_CR1_RE | USART_CR1_UE;
}

static void watchdog_setup(void)
{
	IWDG->KR = 0x5555;
	IWDG->PR = 1;                            /* 32 kHz / 8 */
	IWDG->RLR = 400;                         /* about 100 ms */
	IWDG->KR = 0xCCCC;
}

/* ------------------------------------------------------------------ bridge */

/* nFAULT of the gate driver, active low. In the PIL build nothing drives the pin. */
static bool driver_fault(void)
{
#if PIL
	return false;
#else
	return !(GPIOB->IDR & (1u << 4));
#endif
}

static void bridge_enable(bool on)
{
	GPIOB->BSRR = on ? (1u << 10) : (1u << (10 + 16));
}

static void bridge_output(float duty)
{
	float d = duty < 0 ? -duty : duty;

	GPIOA->BSRR = duty < 0 ? (1u << (9 + 16)) : (1u << 9);
	TIM1->CCR1 = (uint32_t)(d * (float)PWM_ARR); /* takes effect at the next update */
}

/* ------------------------------------------------------------------ control, 20 kHz */

/*
 * One control period. On the board the inputs come from the ADC and TIM3;
 * in the processor-in-the-loop build (PIL=1) they come from pil_model.c.
 * Everything from here on is the same code in both builds.
 */
static void control_step(uint16_t raw_i, uint16_t raw_v, uint16_t enc)
{
	static uint16_t enc_prev;
	static uint32_t div;
	uint32_t t0 = DWT->CYCCNT;
	float duty;
	bool drv_fault;

	if (cal_left) {
		cal_sum += raw_i;
		if (--cal_left == 0) {
			i_zero = (float)cal_sum / CAL_SAMPLES;
			enc_prev = enc;
		}
		return;
	}

	drv_fault = driver_fault();
	duty = mc_current_step(&m, adc_to_current(raw_i, i_zero), adc_to_vbus(raw_v), drv_fault);
	if (++div >= SPEED_DIV) {
		div = 0;
		mc_speed_step(&m, mc_encoder_delta(enc, enc_prev));
		enc_prev = enc;
	}

	/* in FAULT the bridge goes to high impedance, like in the simulation */
	bridge_enable(m.state != MC_FAULT);
	bridge_output(duty);

	isr_count++;
	{
		uint32_t c = DWT->CYCCNT - t0;
		if (c > isr_max_cycles) {
			isr_max_cycles = c;
		}
	}
}

#if PIL
/* TIM1 update: once per PWM period, the same moment the ADC is triggered on the board */
void TIM1_UP_TIM10_IRQHandler(void)
{
	uint16_t raw_i, raw_v, enc;

	TIM1->SR = ~TIM_SR_UIF;
	pil_inputs(&raw_i, &raw_v, &enc);
	control_step(raw_i, raw_v, enc);
	pil_apply();          /* the model reads back CCR1, PH and nSLEEP from the registers */
}
#else
void ADC_IRQHandler(void)
{
	if (!(ADC1->SR & ADC_SR_JEOC)) {
		return;
	}
	ADC1->SR = ~ADC_SR_JEOC;
	control_step((uint16_t)ADC1->JDR1, (uint16_t)ADC1->JDR2, (uint16_t)TIM3->CNT);
}
#endif

void SysTick_Handler(void)
{
	ms++;
}

static float vbus_now(void)
{
#if PIL
	return pil_vbus();
#else
	return adc_to_vbus((uint16_t)ADC1->JDR2);
#endif
}

/* ------------------------------------------------------------------ serial */

static void uart_puts(const char *s)
{
	while (*s) {
		while (!(USART2->SR & USART_SR_TXE)) {
		}
		USART2->DR = (uint8_t)*s++;
	}
}

/*
 * Commands, one per line:
 *   r        run          x        stop
 *   s <rpm>  set speed    c        clear faults
 * PIL build only:
 *   l        lock rotor   u        unlock rotor
 *   v <V>    supply voltage
 */
static void handle_command(const char *line)
{
	char reply[64];

	__disable_irq();
	switch (line[0]) {
	case 'r':
		mc_start(&m);
		break;
	case 'x':
		mc_stop(&m);
		break;
	case 's':
		mc_set_speed(&m, strtof(line + 1, NULL));
		break;
	case 'c':
		mc_clear_faults(&m, m.i_meas, vbus_now(), driver_fault());
		break;
#if PIL
	case 'l':                                /* PIL: block the rotor */
		pil_lock(true);
		break;
	case 'u':                                /* PIL: free the rotor */
		pil_lock(false);
		break;
	case 'v':                                /* PIL: supply voltage, e.g. "v 8" */
		pil_set_vbus(strtof(line + 1, NULL));
		break;
#endif
	default:
		break;
	}
	snprintf(reply, sizeof(reply), "# state=%d faults=0x%lx target=%d\r\n", (int)m.state,
		 (unsigned long)m.faults, (int)m.speed_target);
	__enable_irq();
	uart_puts(reply);
}

static void telemetry(void)
{
	struct mc snap;
	char line[128];

	__disable_irq();
	snap = m;
	__enable_irq();
	/* t_ms,ref_rpm,speed_rpm,i_ref_mA,i_mA,duty_permille,state,faults */
	snprintf(line, sizeof(line), "%lu,%d,%d,%d,%d,%d,%d,%lu\r\n", (unsigned long)ms, (int)snap.speed_ref,
		 (int)snap.speed, (int)(snap.i_ref * 1000), (int)(snap.i_meas * 1000), (int)(snap.duty * 1000),
		 (int)snap.state, (unsigned long)snap.faults);
	uart_puts(line);
}

/* ------------------------------------------------------------------ main */

int main(void)
{
	char line[32];
	uint32_t n = 0, last_tel = 0, last_isr = 0;

	clock_84mhz();
	gpio_setup();
	SysTick_Config(CPU_HZ / 1000u);
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CYCCNT = 0;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

	mc_init(&m, &mc_default_cfg);
	uart_setup();
	encoder_setup();
	adc_setup();
	pwm_setup();                             /* starts the ADC triggers, calibration runs first */
	watchdog_setup();
	while (cal_left) {
	}
	bridge_enable(true);
	{
		char msg[80];
		snprintf(msg, sizeof(msg), "# dc motor control%s, current offset %d counts\r\n",
			 PIL ? " (processor-in-the-loop)" : "", (int)i_zero);
		uart_puts(msg);
	}

	for (;;) {
		/* feed the watchdog only while the control interrupt is still running */
		if (isr_count != last_isr) {
			last_isr = isr_count;
			IWDG->KR = 0xAAAA;
		}

		if (USART2->SR & USART_SR_RXNE) {
			char c = (char)USART2->DR;

			if (c == '\r' || c == '\n') {
				if (n) {
					line[n] = '\0';
					handle_command(line);
					n = 0;
				}
			} else if (n < sizeof(line) - 1) {
				line[n++] = c;
			}
		}

		if (ms - last_tel >= 10) {
			last_tel = ms;
			telemetry();
		}

		if (m.state == MC_FAULT) {
			GPIOA->BSRR = (ms / 200) % 2 ? (1u << 5) : (1u << (5 + 16));
		} else {
			GPIOA->BSRR = m.state == MC_RUN ? (1u << 5) : (1u << (5 + 16));
		}
	}
}
