# Build for the NUCLEO-F446RE with the GNU Arm toolchain.
#   make CMSIS=path      (folder that contains cmsis_device_f4 and CMSIS_5, see get_cmsis.sh)
CMSIS ?= cmsis
CC = arm-none-eabi-gcc
OBJCOPY = arm-none-eabi-objcopy
SIZE = arm-none-eabi-size

ARCH = -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard
CFLAGS = $(ARCH) -std=c99 -O2 -g -Wall -Wextra -Werror -Wdouble-promotion -fsingle-precision-constant \
         -ffunction-sections -fdata-sections -DSTM32F446xx \
         -I../lib/motor -I$(CMSIS)/cmsis_device_f4/Include -I$(CMSIS)/CMSIS_5/CMSIS/Core/Include
LDFLAGS = $(ARCH) -T stm32f446re.ld -Wl,--gc-sections -Wl,-Map=build/$(NAME).map --specs=nano.specs --specs=nosys.specs

SRC = main.c system.c ../lib/motor/motor_ctrl.c ../lib/motor/mc_params.c

# make PIL=1: processor-in-the-loop build for the Renode emulator (motor model
# instead of ADC and encoder, see pil_model.h). Output build/motor_pil.elf.
ifeq ($(PIL),1)
CFLAGS += -DPIL=1
SRC += pil_model.c
NAME = motor_pil
else
NAME = motor
endif

STARTUP = $(CMSIS)/cmsis_device_f4/Source/Templates/gcc/startup_stm32f446xx.s

all: build/$(NAME).elf build/$(NAME).bin
	$(SIZE) build/$(NAME).elf

build/$(NAME).elf: $(SRC) $(STARTUP) stm32f446re.ld pil_model.h
	mkdir -p build
	$(CC) $(CFLAGS) $(SRC) $(STARTUP) $(LDFLAGS) -o $@

build/$(NAME).bin: build/$(NAME).elf
	$(OBJCOPY) -O binary $< $@

clean:
	rm -rf build

.PHONY: all clean
