import sys
import unittest
from unittest import mock

from assistant import sysstats


class Stats(unittest.TestCase):
    def test_gpu_is_the_busiest_engine_over_all_programs(self):
        """Task Manager adds the programs of one engine and shows the busiest engine, not the sum of all engines."""
        e = "pid_{}_luid_0x0_0xAB_phys_0_eng_{}_engtype_X"
        got = sysstats.gpu_load([(e.format(1, 0), 20), (e.format(2, 0), 15), (e.format(1, 3), 30), ("nonsense", 99),
                                 ("pid_9_luid_0x0_0xCD_phys_0_eng_0_engtype_3D", 5)])
        self.assertEqual(got, {"luid_0x0_0xAB_phys_0": 35, "luid_0x0_0xCD_phys_0": 5})

    def test_without_windows_counters(self):
        with mock.patch.object(sysstats.psutil, "cpu_percent", return_value=12.0):
            v = sysstats._measure(None, {"gpu": 7.0, "used": 6.0, "total": 24.0, "temp": 50.0}, 0)
        self.assertEqual((v["cpu"], v["gpu"], v["vram"]), (12.0, 7.0, 25.0))
        self.assertNotIn("gpu", sysstats._measure(None, {}, 0))

    @unittest.skipUnless(sys.platform == "win32", "Windows counters")
    def test_real_numbers(self):
        v = sysstats.stats()
        for k in ("cpu", "ram", "disk"):
            self.assertTrue(0 <= v[k] <= 100, (k, v))


if __name__ == "__main__":
    unittest.main()
