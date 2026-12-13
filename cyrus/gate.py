"""Tells speech meant for CYRUS from room chatter. Pure logic, so it is easy to test."""
import statistics

FOLLOW_UP_GAIN = 1.8  # a follow-up must be this much louder than the idle threshold
AMBIENT_MARGIN = 1.5  # ...and this much louder than recent rejected speech
MAX_NO_SPEECH = 0.6
MIN_LOGPROB = -1.0


class Gate:
    def __init__(self):
        self.ambient = 0.0  # running level of speech we turned away

    def reject(self, rms):
        """Remember how loud the chatter we turned away was."""
        self.ambient = rms if not self.ambient else 0.7 * self.ambient + 0.3 * rms

    def directed(self, rms, threshold):
        """True if this follow-up is clearly louder/closer than the background."""
        return rms >= max(threshold * FOLLOW_UP_GAIN, self.ambient * AMBIENT_MARGIN)


def voiced_level(levels, threshold):
    """RMS over the voiced blocks only, so pre-roll and trailing silence don't dilute it.

    `levels` is the RMS of each block of the clip.
    """
    voiced = [l for l in levels if l > threshold] or list(levels)
    return (sum(l * l for l in voiced) / len(voiced)) ** 0.5 if voiced else 0.0


def confident(segment):
    """False for a transcript piece whisper itself doubts."""
    return (getattr(segment, "no_speech_prob", 0.0) <= MAX_NO_SPEECH
            and getattr(segment, "avg_logprob", 0.0) >= MIN_LOGPROB)


def adapt_threshold(old, quiet_levels, floor=0.008):
    """Move the loudness threshold toward 3x the recent non-speech level."""
    target = max(statistics.median(quiet_levels) * 3, floor)
    return 0.8 * old + 0.2 * target
