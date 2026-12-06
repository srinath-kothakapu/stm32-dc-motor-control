"""Reads a KiCad netlist (kicadsexpr) exported from the schematic."""

import re


def read(path):
    """returns {ref: {pin: net}} and {ref: (value, footprint)}"""
    text = open(path).read()
    comps = {}
    for m in re.finditer(r'\(comp \(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)', text):
        comps[m.group(1)] = (m.group(2), m.group(3))
    pins = {}
    for m in re.finditer(r'\(net \(code "\d+"\) \(name "([^"]+)"\)(.*?)\)\s*(?=\(net |\)\s*\)\s*$)', text, re.S):
        net = m.group(1)  # schematic net names keep their "/" (sheet path)
        for n in re.finditer(r'\(node \(ref "([^"]+)"\) \(pin "([^"]+)"\)', m.group(2)):
            pins.setdefault(n.group(1), {})[n.group(2)] = net
    return pins, comps
