import unittest

from cyrus.wake import command_after_wake, wants_interrupt


class WakeTest(unittest.TestCase):
    def test_command(self):
        self.assertEqual(command_after_wake("Hey, Cyrus, what time is it?"), "what time is it?")

    def test_bare_wake_word(self):
        self.assertEqual(command_after_wake("Hey Cyrus."), "")

    def test_ignores_other_speech(self):
        self.assertIsNone(command_after_wake("I told Cyrus about it"))
        self.assertIsNone(command_after_wake("what time is it"))

    def test_interrupt(self):
        for text in ["Cyrus, stop.", "stop, Cyrus", "Cyrus shut up", "Hey Cyrus", "the sky is blue Cyrus please stop"]:
            self.assertTrue(wants_interrupt(text), text)
        for text in ["stop", "the bus stop is over there", "I told Cyrus about it"]:
            self.assertFalse(wants_interrupt(text), text)


if __name__ == "__main__":
    unittest.main()
