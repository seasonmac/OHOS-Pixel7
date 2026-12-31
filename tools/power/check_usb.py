"""Read-only comparison of Pixel 7 USB and battery state with OHOS BatteryService."""
import argparse
import json
import re
import subprocess
import time

COMMAND = """grep -E "^POWER_SUPPLY_(STATUS|CURRENT_NOW|CHARGE_COUNTER|CAPACITY|TEMP|PRESENT|VOLTAGE_NOW)=" /sys/class/power_supply/battery/uevent &&
echo USB_ONLINE=$(cat /sys/class/power_supply/usb/online) &&
hidumper -s 3302 -a '-i'"""
STATUS = {"Discharging": 0, "Charging": 1, "Not charging": 2, "Full": 3}


def sample(text):
    fields = dict(re.findall(r'^(?:POWER_SUPPLY_)?([A-Z_]+)=(.+)$', text, re.M))
    service = {k: int(v) for k, v in re.findall(r'^(\w+): (-?\d+) *$', text, re.M)}
    state = fields['STATUS'].strip()
    usb = int(fields['USB_ONLINE'])
    result = dict(status=state, usb=usb, service_status=service['chargingStatus'],
                  plugged=service['pluggedType'], current_ua=int(fields['CURRENT_NOW']),
                  counter_uah=int(fields['CHARGE_COUNTER']))
    errors = []
    if usb not in (0, 1) or service['pluggedType'] != (2 if usb else 0):
        errors.append('USB source')
    if STATUS.get(state) != service['chargingStatus']:
        errors.append('charging state')
    for key, name, tolerance in [('CAPACITY', 'capacity', 1), ('TEMP', 'temperature', 10),
                                 ('PRESENT', 'present', 0), ('VOLTAGE_NOW', 'voltage', 100000)]:
        result[name] = actual = int(fields[key])
        result['service_' + name] = service[name]
        if abs(actual - service[name]) > tolerance:
            errors.append(name)
    if result['present'] != 1 or not 0 <= result['capacity'] <= 100:
        errors.append('battery')
    result['mismatches'] = errors
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True)
    parser.add_argument('--samples', type=int, default=3)
    parser.add_argument('--interval', type=float, default=5)
    args = parser.parse_args()
    if args.samples < 1 or args.interval < 0:
        parser.error('invalid sample count or interval')
    failed = False
    for index in range(args.samples):
        if index:
            time.sleep(args.interval)
        raw = subprocess.check_output(['hdc', '-t', args.target, 'shell', COMMAND],
                                      timeout=15, text=True)
        row = sample(raw)
        row['time'] = time.time()
        print(json.dumps(row, sort_keys=True), flush=True)
        failed |= bool(row['mismatches'])
    raise SystemExit(int(failed))


if __name__ == '__main__':
    main()
