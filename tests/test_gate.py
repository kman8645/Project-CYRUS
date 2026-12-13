import unittest
from types import SimpleNamespace

from cyrus.gate import Gate, adapt_threshold, confident, voiced_level


class GateTest(unittest.TestCase):
    def test_quiet_follow_up_rejected(self):
        self.assertFalse(Gate().directed(0.012, 0.01))
        self.assertTrue(Gate().directed(0.05, 0.01))

    def test_ambient_chatter_raises_bar(self):
        gate = Gate()
        gate.reject(0.04)
        self.assertFalse(gate.directed(0.05, 0.01))
        self.assertTrue(gate.directed(0.08, 0.01))

    def test_voiced_level_ignores_silence(self):
        levels = [0.002] * 10 + [0.03] * 5 + [0.002] * 27  # pre-roll, speech, trailing silence
        self.assertAlmostEqual(voiced_level(levels, 0.01), 0.03)
        self.assertLess(sum(levels) / len(levels), 0.01 * 1.8)  # a whole-clip average would be dropped
        self.assertTrue(Gate().directed(voiced_level(levels, 0.01), 0.01))
        self.assertEqual(voiced_level([], 0.01), 0.0)

    def test_confidence(self):
        self.assertTrue(confident(SimpleNamespace(no_speech_prob=0.1, avg_logprob=-0.3)))
        self.assertFalse(confident(SimpleNamespace(no_speech_prob=0.9, avg_logprob=-0.3)))
        self.assertFalse(confident(SimpleNamespace(no_speech_prob=0.1, avg_logprob=-1.5)))

    def test_threshold_rises_in_noisy_room(self):
        self.assertGreater(adapt_threshold(0.01, [0.02] * 10), 0.01)
        self.assertGreaterEqual(adapt_threshold(0.01, [0.0] * 10), 0.008)


if __name__ == "__main__":
    unittest.main()
