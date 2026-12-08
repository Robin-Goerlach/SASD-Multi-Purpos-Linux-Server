"""Checks for secret-free host inventory parsing and output."""

import json
from pathlib import Path
import tempfile
import unittest

import sasd_host_inventory


class InventoryTests(unittest.TestCase):
    def test_parses_wireless_devices_without_mac_address(self):
        value = """phy#0
\tInterface wlan0
\t\tifindex 3
\t\taddr 00:11:22:33:44:55
\t\ttype managed
\t\tchannel 6 (2437 MHz), width: 20 MHz
"""
        parsed = sasd_host_inventory.parse_iw_dev(value)
        self.assertEqual(
            [{
                "interface": "wlan0",
                "phy": "phy0",
                "type": "managed",
                "channel": "6 (2437 MHz), width: 20 MHz",
            }],
            parsed,
        )
        self.assertNotIn("00:11:22:33:44:55", repr(parsed))

    def test_output_is_private_and_refuses_implicit_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "facts.json"
            facts = {"privacy": "no secrets", "host": {"hostname": "inf01"}}
            sasd_host_inventory.write_json(facts, path, False)
            self.assertEqual(facts, json.loads(path.read_text()))
            self.assertEqual(0o600, path.stat().st_mode & 0o777)
            with self.assertRaises(ValueError):
                sasd_host_inventory.write_json(facts, path, False)
            sasd_host_inventory.write_json(facts, path, True)


if __name__ == "__main__":
    unittest.main()
