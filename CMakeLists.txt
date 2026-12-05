cmake_minimum_required(VERSION 3.20)
project(stm32_dc_motor_control C)

set(CMAKE_C_STANDARD 99)
set(CMAKE_C_STANDARD_REQUIRED ON)
add_compile_options(-Wall -Wextra -Werror -Wdouble-promotion)

# control code: the same files as in the firmware
add_library(motor STATIC lib/motor/motor_ctrl.c lib/motor/mc_params.c)
target_include_directories(motor PUBLIC lib/motor)

# motor model and closed-loop harness
add_library(motorsim STATIC sim/dc_motor.c sim/harness.c)
target_include_directories(motorsim PUBLIC sim)
target_link_libraries(motorsim PUBLIC motor m)
# the model works in double on purpose
target_compile_options(motorsim PRIVATE -Wno-double-promotion)

add_executable(test_motor tests/test_motor.c)
target_link_libraries(test_motor motorsim)
target_compile_options(test_motor PRIVATE -Wno-double-promotion)

add_executable(demo sim/demo.c)
target_link_libraries(demo motorsim)

enable_testing()
add_test(NAME motor_tests COMMAND test_motor)
