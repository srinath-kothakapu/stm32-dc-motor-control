/*
 * One run through everything the controller has to handle, written as CSV
 * (one line per ms) for tools/plot.py:
 *
 *   0.0 s  start, 200 rpm
 *   1.0 s  0.5 N m load on the output shaft
 *   1.6 s  load off
 *   2.0 s  reverse to -200 rpm
 *   3.0 s  supply drops from 12 V to 10 V
 *   3.5 s  rotor blocked -> stall fault
 *
 *   ./demo out.csv
 */
#include <stdio.h>
#include "harness.h"
#include "mc_params.h"

int main(int argc, char **argv)
{
	FILE *f = fopen(argc > 1 ? argv[1] : "demo.csv", "w");
	struct sim s;

	if (!f) {
		return 1;
	}
	sim_init(&s, &mc_default_cfg, f);
	mc_start(&s.mc);
	mc_set_speed(&s.mc, 200);
	sim_run(&s, 1.0);
	s.motor.load = 0.5;
	sim_run(&s, 0.6);
	s.motor.load = 0.0;
	sim_run(&s, 0.4);
	mc_set_speed(&s.mc, -200);
	sim_run(&s, 1.0);
	s.vbus = 10.0;
	sim_run(&s, 0.5);
	s.motor.locked = true;
	sim_run(&s, 1.0);
	fclose(f);
	printf("state %d, faults 0x%x\n", s.mc.state, s.mc.faults);
	return 0;
}
