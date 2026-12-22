import random
import unittest

from assistant.xxh64 import Xxh64


class Xxh64Test(unittest.TestCase):
    def test_known_values(self):
        for data, want in ((b"", "ef46db3751d8e999"), (b"a", "d24ec4f1a98c6e5b"), (b"abc", "44bc2cf5ad770999"),
                           (b"Nobody inspects the spammish repetition", "fbcea83c8a378bf1")):
            self.assertEqual(Xxh64(data).hexdigest(), want)

    def test_pieces_give_the_same_as_the_whole(self):
        rnd = random.Random(7)
        data = rnd.randbytes(100_003)
        want, h, at = Xxh64(data).hexdigest(), Xxh64(), 0
        while at < len(data):
            n = rnd.choice((1, 7, 31, 32, 33, 4096))
            h.update(data[at:at + n])
            at += n
        self.assertEqual(h.hexdigest(), want)

    def test_one_changed_bit_is_found(self):
        a = bytearray(range(256)) * 40
        b = bytearray(a)
        b[5000] ^= 1
        self.assertNotEqual(Xxh64(bytes(a)).hexdigest(), Xxh64(bytes(b)).hexdigest())


if __name__ == "__main__":
    unittest.main()
