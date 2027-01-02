"""The mask of a cut-out picture. The large model is not needed here."""
import importlib.util
import unittest

HERE = all(importlib.util.find_spec(m) for m in ("torch", "numpy"))


@unittest.skipUnless(HERE, "the AI packages are optional")
class Cutout(unittest.TestCase):
    def setUp(self):
        global torch, cutout
        import torch

        from assistant import cutout

    def test_the_mean_of_a_neighborhood(self):
        import torch.nn.functional as F
        x = torch.rand(1, 1, 40, 60)
        for r in (1, 7, 25):
            torch.testing.assert_close(cutout._boxes(x, r), F.avg_pool2d(x, 2 * r + 1, stride=1, padding=r, count_include_pad=False), atol=1e-5, rtol=1e-4)



if __name__ == "__main__":
    unittest.main()
