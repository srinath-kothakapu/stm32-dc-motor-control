/* Minimal system setup called by the startup code before main(). */
#include "stm32f4xx.h"

uint32_t SystemCoreClock = 16000000u; /* HSI after reset; main() switches to 84 MHz */

void SystemInit(void)
{
	SCB->CPACR |= (3u << 20) | (3u << 22); /* FPU: full access to CP10 and CP11 */
	__DSB();
	__ISB();
}
