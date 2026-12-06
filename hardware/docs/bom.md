| References | Qty | Value | Footprint | Part number | Purpose |
|---|---|---|---|---|---|
| C1 | 1 | 100u 50V | CP_Radial_D8.0mm_P3.50mm |  | VM bulk capacitor |
| C2 | 1 | 100n 50V X7R | C_0603 |  | VM bypass, at the VM pin |
| C3, C5, C7 | 3 | 100n 16V X7R | C_0603 |  | Charge pump, VCP to VM; INA240 supply bypass; Supply divider filter |
| C4 | 1 | 22n 50V X7R | C_0603 |  | Charge pump flying capacitor |
| C6 | 1 | 1n 50V C0G | C_0603 |  | ADC charge reservoir, current sense |
| D1 | 1 | SMBJ24A | D_SMB | Littelfuse SMBJ24A | TVS on VM |
| J1 | 1 | VIN 12V | TerminalBlock_1x02_P5.08mm |  | Supply terminal |
| J2 | 1 | MOTOR | TerminalBlock_1x02_P5.08mm |  | Motor terminal |
| J3 | 1 | NUCLEO | PinHeader_1x12_P2.54mm |  | To the NUCLEO-F446RE |
| J4 | 1 | ENCODER | PinHeader_1x04_P2.54mm |  | Motor encoder |
| R1 | 1 | 10m 1W 1% | R_2512 | e.g. Vishay WSL2512R0100FEA | Current shunt |
| R2 | 1 | 1.5k 1% | R_0603 |  | RIPROPI |
| R3 | 1 | 2.2k 1% | R_0603 |  | VREF divider, top |
| R4 | 1 | 27k 1% | R_0603 |  | VREF divider, bottom |
| R5 | 1 | 20k | R_0603 |  | IMODE: cycle-by-cycle current regulation |
| R6 | 1 | 10k | R_0603 |  | nFAULT pull-up |
| R7 | 1 | 100 | R_0603 |  | Current-sense output, series |
| R8 | 1 | 47k 1% | R_0603 |  | Supply divider, top |
| R9 | 1 | 6.8k 1% | R_0603 |  | Supply divider, bottom |
| U1 | 1 | DRV8874PWPR | HTSSOP-16-1EP_PWP | Texas Instruments DRV8874PWPR | H-bridge motor driver, TI |
| U2 | 1 | INA240A1PWR | TSSOP-8_PW | Texas Instruments INA240A1PWR | Current-sense amplifier, gain 20, TI |
