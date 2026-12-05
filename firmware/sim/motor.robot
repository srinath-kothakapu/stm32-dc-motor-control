*** Comments ***
Processor-in-the-loop test: the real firmware (PIL build) runs on Renode's
emulated STM32F4 and controls the motor model in firmware/pil_model.c.

Checks
- boot: clock setup finishes, current offset calibration, banner on USART2
- register setup of RCC, TIM1 (PWM), TIM3 (encoder), ADC1, GPIO, USART2, NVIC
- closed loop on the emulated chip: speed steps forward and reverse,
  direction pin and nSLEEP, locked rotor -> stall fault, undervoltage fault,
  fault reset

Not covered: real ADC timing, PWM edges, encoder signals on pins and the
gate driver. Renode has no ADC model, so the control runs from the TIM1
update interrupt instead of the ADC end-of-conversion interrupt (same rate,
same code). That part can only be checked on the board.

Run:  make -C firmware PIL=1 && renode-test firmware/sim/motor.robot


*** Settings ***
Library             OperatingSystem
Resource            ${RENODEKEYWORDS}

Suite Setup         Suite Setup With Platform
Suite Teardown      Teardown
Test Setup          Start Firmware
Test Teardown       Test Teardown


*** Variables ***
${ELF}              ${CURDIR}/../build/motor_pil.elf

${RCC_PLLCFGR}      0x40023804
${TIM1}             0x40010000
${TIM3}             0x40000400
${ADC1}             0x40012000
${ADC_CCR}          0x40012304
${GPIOA}            0x40020000
${GPIOB}            0x40020400
${USART2}           0x40004400
${NVIC_ISER0}       0xE000E100

# telemetry: t_ms,ref_rpm,speed_rpm,i_ref_mA,i_mA,duty_permille,state,faults
${TEL}              ^\\d+,


*** Test Cases ***
PIL-01 Boots And Configures The Peripherals
    # HSI 16 MHz / M 16 * N 336 / P 4 = 84 MHz, Q 7, R 2
    Register Should Be    ${RCC_PLLCFGR}    0xFFFFFFFF    0x27015410

    # Renode's timer model does not keep every bit: TIM1 CR2 (MMS), BDTR (MOE),
    # the OCxPE preload bits and the input filters always read 0. Those are
    # left out here and have to be checked on the board.

    # TIM1: centre-aligned 20 kHz PWM, one update per period
    Register Should Be    ${TIM1} + 0x00    0xE1          0xA1          # CR1: ARPE, CMS=01, CEN
    Register Should Be    ${TIM1} + 0x0C    0x1           0x1           # DIER.UIE (PIL build)
    Register Should Be    ${TIM1} + 0x18    0x73          0x60          # CCMR1: CC1S=00, PWM mode 1
    Register Should Be    ${TIM1} + 0x20    0x1           0x1           # CCER.CC1E
    Register Should Be    ${TIM1} + 0x28    0xFFFF        0             # PSC
    Register Should Be    ${TIM1} + 0x2C    0xFFFF        2100          # ARR
    Register Should Be    ${TIM1} + 0x30    0xFF          1             # RCR

    # TIM3: encoder mode 3, both channels as inputs, full 16 bit range
    Register Should Be    ${TIM3} + 0x08    0x7           3             # SMCR.SMS
    Register Should Be    ${TIM3} + 0x18    0x0303        0x0101        # CCMR1: CC1S=01, CC2S=01
    Register Should Be    ${TIM3} + 0x2C    0xFFFF        0xFFFF        # ARR

    # ADC1: injected ch0 + ch1 triggered by TIM1_TRGO, interrupt at end of sequence
    Register Should Be    ${ADC1} + 0x04    0xFFFFFFFF    0x180         # CR1: SCAN, JEOCIE
    Register Should Be    ${ADC1} + 0x08    0xFFFFFFFF    0x110001      # CR2: JEXTEN=01, JEXTSEL=0001, ADON
    Register Should Be    ${ADC1} + 0x10    0xFFFFFFFF    0x9           # SMPR2: 15 cycles on ch0, ch1
    Register Should Be    ${ADC1} + 0x38    0xFFFFFFFF    0x108000      # JSQR: JL=1, JSQ3=0, JSQ4=1
    Register Should Be    ${ADC_CCR}        0x30000       0x10000       # ADCPRE /4

    # GPIOA: PA0/1 analog, PA2/3 USART2, PA5 LED, PA6/7 TIM3, PA8 TIM1_CH1, PA9 PH
    Register Should Be    ${GPIOA} + 0x00    0xFFCFF      0x6A4AF       # MODER
    Register Should Be    ${GPIOA} + 0x20    0xFF00FF00   0x22007700    # AFRL
    Register Should Be    ${GPIOA} + 0x24    0xF          0x1           # AFRH
    # GPIOB: PB4 nFAULT input with pull-up, PB10 nSLEEP output
    Register Should Be    ${GPIOB} + 0x00    0x300300     0x100000      # MODER
    Register Should Be    ${GPIOB} + 0x0C    0x300        0x100         # PUPDR

    # USART2: 42 MHz / 365 = 115068 Bd (115200 nominal, -0.11 %)
    Register Should Be    ${USART2} + 0x08    0xFFFF      365

    # TIM1_UP (IRQ 25) and ADC (IRQ 18) enabled
    Register Should Be    ${NVIC_ISER0}    0x2040000      0x2040000

PIL-02 Holds Speed Forward And Reverse
    Send Command    r    \# state=1 faults=0x0
    Send Command    s 200    \# state=1 faults=0x0 target=200
    Wait For Line On Uart    ${TEL}200,(19[6-9]|20[0-4]),-?\\d+,-?\\d+,-?\\d+,1,0$    treatAsRegex=true
    Pin Should Be    ${GPIOB}    10    1    nSLEEP (bridge on)
    Pin Should Be    ${GPIOA}    9     1    PH (forward)
    PWM Duty Should Be Above Zero

    Send Command    s -150    \# state=1 faults=0x0 target=-150
    Wait For Line On Uart    ${TEL}-150,-(14[6-9]|15[0-4]),-?\\d+,-?\\d+,-?\\d+,1,0$    treatAsRegex=true
    Pin Should Be    ${GPIOA}    9     0    PH (reverse)
    PWM Duty Should Be Above Zero

    Send Command    x    \# state=0 faults=0x0

PIL-03 Locked Rotor Trips The Stall Protection
    Send Command    r    \# state=1 faults=0x0
    Send Command    s 150    \# state=1
    Wait For Line On Uart    ${TEL}150,(14[6-9]|15[0-4]),    treatAsRegex=true
    Send Command    l    \# state=1
    # at the current limit without moving for 0.5 s -> FAULT, bridge off
    Wait For Line On Uart    ${TEL}-?\\d+,-?\\d+,-?\\d+,-?\\d+,-?\\d+,2,2$    treatAsRegex=true
    Pin Should Be    ${GPIOB}    10    0    nSLEEP (bridge off)
    Register Should Be    ${TIM1} + 0x34    0xFFFF    0    # CCR1

    # fault stays latched until the cause is gone and it is cleared
    Send Command    u    \# state=2 faults=0x2
    Send Command    c    \# state=0 faults=0x0

PIL-04 Low Supply Trips The Undervoltage Protection
    Send Command    r    \# state=1 faults=0x0
    Send Command    s 100    \# state=1
    Wait For Line On Uart    ${TEL}100,(9[6-9]|10[0-4]),    treatAsRegex=true
    Send Command    v 8    \# state=1
    Wait For Line On Uart    ${TEL}-?\\d+,-?\\d+,-?\\d+,-?\\d+,-?\\d+,2,4$    treatAsRegex=true
    Pin Should Be    ${GPIOB}    10    0    nSLEEP (bridge off)
    Send Command    c    \# state=2 faults=0x4
    Send Command    v 12    \# state=2
    Send Command    c    \# state=0 faults=0x0


*** Keywords ***
Suite Setup With Platform
    Setup
    # Renode's stock STM32F4 description with four changes:
    # - no ApplySVD line (it downloads a file that only adds register names to the log)
    # - Cortex-M4F instead of M4, the firmware uses the FPU
    # - TIM1 and SysTick clocked at 84 MHz like the firmware sets up
    # - plain memory at the ADC address, so the ADC register setup can be read back
    ${root}=    Evaluate    [p for p in __import__('pathlib').Path(r'''${RENODEKEYWORDS}''').resolve().parents if (p / 'platforms/cpus/stm32f4.repl').exists()][0]
    ${repl}=    Get File    ${root}/platforms/cpus/stm32f4.repl
    ${repl}=    Evaluate    '\\n'.join(l for l in r'''${repl}'''.splitlines() if 'ApplySVD' not in l)
    ${extra}=    Catenate    SEPARATOR=\n
    ...    ${EMPTY}
    ...    cpu:
    ...    ${SPACE * 4}cpuType: "cortex-m4f"
    ...    ${EMPTY}
    ...    nvic:
    ...    ${SPACE * 4}systickFrequency: 84000000
    ...    ${EMPTY}
    ...    timer1:
    ...    ${SPACE * 4}frequency: 84000000
    ...    ${EMPTY}
    ...    adc_regs: Memory.MappedMemory @ sysbus 0x40012000
    ...    ${SPACE * 4}size: 0x400
    ...    ${EMPTY}
    Create File    ${TEMPDIR}/stm32f4_motor.repl    ${repl}\n${extra}
    Set Suite Variable    ${PLATFORM_FILE}    ${TEMPDIR}/stm32f4_motor.repl
    File Should Exist    ${ELF}

Start Firmware
    Reset Emulation
    Execute Command    mach create "nucleo"
    Execute Command    machine LoadPlatformDescription @${PLATFORM_FILE}
    Execute Command    sysbus LoadELF @${ELF}
    Create Terminal Tester    sysbus.usart2    timeout=10
    Start Emulation
    Wait For Line On Uart    ^# dc motor control \\(processor-in-the-loop\\), current offset 20[3-5]\\d counts$    treatAsRegex=true

Send Command
    [Arguments]    ${cmd}    ${reply}
    Write Line To Uart    ${cmd}    waitForEcho=false
    Wait For Line On Uart    ${reply}

Pin Should Be
    [Arguments]    ${port}    ${pin}    ${level}    ${name}
    ${addr}=    Evaluate    ${port} + 0x14
    ${raw}=    Execute Command    sysbus ReadDoubleWord ${addr}
    ${value}=    Evaluate    (int("""${raw}""".strip(), 16) >> ${pin}) & 1
    Should Be Equal As Integers    ${value}    ${level}    msg=${name}: ODR bit ${pin} is ${value}

PWM Duty Should Be Above Zero
    ${addr}=    Evaluate    ${TIM1} + 0x34
    ${raw}=    Execute Command    sysbus ReadDoubleWord ${addr}
    ${ccr}=    Evaluate    int("""${raw}""".strip(), 16)
    Should Be True    0 < ${ccr} <= 2100    msg=TIM1 CCR1 is ${ccr}

Register Should Be
    [Arguments]    ${address}    ${mask}    ${expected}
    ${addr}=    Evaluate    ${address}
    ${raw}=    Execute Command    sysbus ReadDoubleWord ${addr}
    ${value}=    Evaluate    int("""${raw}""".strip(), 16) & ${mask}
    ${want}=    Evaluate    ${expected}
    ${hex}=    Evaluate    hex(${addr})
    Run Keyword And Continue On Failure    Should Be Equal As Integers    ${value}    ${want}    msg=register ${hex} masked with ${mask}: got ${value}, expected ${want}
