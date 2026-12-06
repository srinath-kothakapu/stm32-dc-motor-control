"""The circuit, in one place: parts, values and which net every pin is on.

gen_sch.py draws the schematic from this. The PCB script does NOT use this
file: it reads the netlist that KiCad exports from the schematic, so the
board always follows the schematic.

Design calculations (DRV8874 and INA240 datasheets):

  Current sense, INA240A1 at VS = 3.3 V, REF1 = VS, REF2 = GND
    output = 1.65 V + 20 * 10 mOhm * I = 1.65 V + 0.2 V/A * I
    -6 A .. +6 A  ->  0.45 V .. 2.85 V, inside the 3.3 V ADC range

  Hardware current limit of the DRV8874 (backup for the firmware's 6 A trip)
    IPROPI = 450 uA/A * I, RIPROPI = 1.5 k
    VREF = 3.3 V * 27 k / (2.2 k + 27 k) = 3.05 V   (abs. max 3.6 V)
    ITRIP = VREF / (RIPROPI * 450 uA/A) = 4.5 A
    IPROPI voltage at 3 A = 2.0 V, so the pin can also be read by an ADC
    IMODE = 20 k to GND: cycle-by-cycle chopping, automatic retry

  Supply measurement
    VBUS_SNS = VM * 6.8 k / (47 k + 6.8 k) = 0.126 * VM -> 1.52 V at 12 V,
    full ADC range up to 26 V

  TVS on VM: SMBJ24A, stand-off 24 V, clamps at 38.9 V, below the 40 V
  absolute maximum of the DRV8874
"""

PARTS = {
    # ref: (symbol, value, footprint, description for the BOM)
    "U1": ("DRV8874", "DRV8874PWPR", "HTSSOP-16-1EP_PWP", "H-bridge motor driver, TI"),
    "U2": ("INA240", "INA240A1PWR", "TSSOP-8_PW", "Current-sense amplifier, gain 20, TI"),
    "R1": ("R_Shunt", "10m 1W 1%", "R_2512", "Current shunt"),
    "R2": ("R", "1.5k 1%", "R_0603", "RIPROPI"),
    "R3": ("R", "2.2k 1%", "R_0603", "VREF divider, top"),
    "R4": ("R", "27k 1%", "R_0603", "VREF divider, bottom"),
    "R5": ("R", "20k", "R_0603", "IMODE: cycle-by-cycle current regulation"),
    "R6": ("R", "10k", "R_0603", "nFAULT pull-up"),
    "R7": ("R", "100", "R_0603", "Current-sense output, series"),
    "R8": ("R", "47k 1%", "R_0603", "Supply divider, top"),
    "R9": ("R", "6.8k 1%", "R_0603", "Supply divider, bottom"),
    "C1": ("CP", "100u 50V", "CP_Radial_D8.0mm_P3.50mm", "VM bulk capacitor"),
    "C2": ("C", "100n 50V X7R", "C_0603", "VM bypass, at the VM pin"),
    "C3": ("C", "100n 16V X7R", "C_0603", "Charge pump, VCP to VM"),
    "C4": ("C", "22n 50V X7R", "C_0603", "Charge pump flying capacitor"),
    "C5": ("C", "100n 16V X7R", "C_0603", "INA240 supply bypass"),
    "C6": ("C", "1n 50V C0G", "C_0603", "ADC charge reservoir, current sense"),
    "C7": ("C", "100n 16V X7R", "C_0603", "Supply divider filter"),
    "D1": ("D_TVS", "SMBJ24A", "D_SMB", "TVS on VM"),
    "J1": ("Conn_01x02", "VIN 12V", "TerminalBlock_1x02_P5.08mm", "Supply terminal"),
    "J2": ("Conn_01x02", "MOTOR", "TerminalBlock_1x02_P5.08mm", "Motor terminal"),
    "J3": ("Conn_01x12", "NUCLEO", "PinHeader_1x12_P2.54mm", "To the NUCLEO-F446RE"),
    "J4": ("Conn_01x04", "ENCODER", "PinHeader_1x04_P2.54mm", "Motor encoder"),
    "H1": ("MountingHole", "M3", "MountingHole_3.2mm_M3", ""),
    "H2": ("MountingHole", "M3", "MountingHole_3.2mm_M3", ""),
    "H3": ("MountingHole", "M3", "MountingHole_3.2mm_M3", ""),
    "H4": ("MountingHole", "M3", "MountingHole_3.2mm_M3", ""),
}

# ref -> {pin number: net}; pins that are not listed must be no-connect
NETS = {
    "U1": {1: "EN", 2: "PH", 3: "NSLEEP", 4: "NFAULT", 5: "VREF", 6: "IPROPI", 7: "IMODE", 8: "OUT1",
           9: "GND", 10: "OUT2", 11: "VM", 12: "VCP", 13: "CPH", 14: "CPL", 15: "GND", 16: "GND", 17: "GND"},
    "U2": {2: "OUT1", 3: "MOT_A", 4: "GND", 5: "+3V3", 6: "GND", 7: "+3V3", 8: "ISENSE_RAW"},
    "R1": {1: "MOT_A", 2: "OUT1"},
    "R2": {1: "IPROPI", 2: "GND"},
    "R3": {1: "+3V3", 2: "VREF"},
    "R4": {1: "VREF", 2: "GND"},
    "R5": {1: "IMODE", 2: "GND"},
    "R6": {1: "+3V3", 2: "NFAULT"},
    "R7": {1: "ISENSE_RAW", 2: "ISENSE"},
    "R8": {1: "VM", 2: "VBUS_SNS"},
    "R9": {1: "VBUS_SNS", 2: "GND"},
    "C1": {1: "VM", 2: "GND"},
    "C2": {1: "VM", 2: "GND"},
    "C3": {1: "VCP", 2: "VM"},
    "C4": {1: "CPH", 2: "CPL"},
    "C5": {1: "+3V3", 2: "GND"},
    "C6": {1: "ISENSE", 2: "GND"},
    "C7": {1: "VBUS_SNS", 2: "GND"},
    "D1": {1: "VM", 2: "GND"},
    "J1": {1: "VM", 2: "GND"},
    "J2": {1: "MOT_A", 2: "OUT2"},
    "J3": {1: "GND", 2: "+3V3", 3: "ISENSE", 4: "IPROPI", 5: "NFAULT", 6: "NSLEEP", 7: "PH", 8: "EN",
           9: "VBUS_SNS", 10: "ENC_A", 11: "ENC_B", 12: "GND"},
    "J4": {1: "ENC_A", 2: "ENC_B", 3: "+3V3", 4: "GND"},
}

NO_CONNECT = {"U2": [1]}  # NC pin of the INA240, may float (datasheet)

# nets that get a PWR_FLAG for ERC (they come in through a connector)
POWER_FLAGS = ["VM", "GND", "+3V3"]
