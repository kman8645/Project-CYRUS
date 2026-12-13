"""Hands-free mode: say "Hey Cyrus, ...". Speech is processed on this machine.

Run with: .venv/bin/python -m cyrus.voice
"""
import os
import queue
import re
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel

from . import config, plugins, setup, update
from .gate import AMBIENT_MARGIN, FOLLOW_UP_GAIN, Gate, adapt_threshold, confident, voiced_level
from .greeting import greeting
from .router import Router
from .tts import Voice, sentences
from .unlock import GREET_FILE, is_locked
from .wake import command_after_wake, wants_interrupt

RATE = 16000
BLOCK = 480  # 30 ms
END_SILENCE = 30  # blocks: a 0.9 s pause ends your sentence
MAX_BLOCKS = 500  # 15 s
# While planning you get time to think: longer pauses and longer turns.
PLANNING_SILENCE = 70  # 2.1 s
PLANNING_BLOCKS = 2000  # 60 s
AFTER_WAKE = config.AFTER_WAKE  # seconds to give a command after a bare "Hey Cyrus"
AFTER_GREETING = config.AFTER_GREETING  # seconds to ask something after unlocking, then CYRUS turns off


STATUS_FILE = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "cyrus-status"


def set_status(status):
    """Tell the bar widget what CYRUS is doing."""
    try:
        STATUS_FILE.write_text(status + "\n")
    except OSError:
        pass


def greeting_requested():
    """True once after an unlock. Old requests are discarded."""
    try:
        age = time.time() - GREET_FILE.stat().st_mtime
        GREET_FILE.unlink()
    except OSError:
        return False
    return age < 60


class Ears:
    def __init__(self):
        load = lambda name, threads: WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads)
        # Commands get more threads for speed; the always-on listener stays light.
        self.model = load(config.WHISPER_MODEL, 4)
        self.spotter = load(config.WAKE_MODEL, 2)
        self.blocks = queue.Queue()
        self.threshold = 0.01
        self.quiet = []  # recent non-speech levels while idle

    def callback(self, data, frames, time_info, status):
        self.blocks.put(data[:, 0].copy())

    def level(self, block):
        return float(np.sqrt(np.mean(block**2)))

    def voiced_level(self, audio):
        """Loudness of the voiced blocks of a clip, ignoring pre-roll and trailing silence."""
        levels = [self.level(audio[i:i + BLOCK]) for i in range(0, len(audio), BLOCK)]
        return voiced_level(levels, self.threshold)

    def calibrate(self):
        levels = [self.level(self.blocks.get()) for _ in range(40)]
        self.threshold = max(float(np.median(levels)) * 3, 0.008)

    def flush(self):
        while not self.blocks.empty():
            self.blocks.get_nowait()

    def utterance(self, until=None, patient=False):
        """Wait for speech and return it up to the next pause.

        Returns None if nobody has started speaking by the time `until`.
        """
        end_silence, longest = (PLANNING_SILENCE, PLANNING_BLOCKS) if patient else (END_SILENCE, MAX_BLOCKS)
        before, speech, quiet = [], [], 0
        while True:
            if not speech and ((until and time.monotonic() > until) or GREET_FILE.exists()):
                return None
            block = self.blocks.get()
            loud = self.level(block) > self.threshold
            if not speech:
                before = (before + [block])[-10:]  # keep the start of the first word
                if loud:
                    speech = before
                else:  # adapt the threshold to the room while idle
                    self.quiet.append(self.level(block))
                    if len(self.quiet) >= 200:  # about 6 s
                        self.threshold = adapt_threshold(self.threshold, self.quiet)
                        self.quiet = []
                continue
            speech.append(block)
            quiet = 0 if loud else quiet + 1
            if quiet >= end_silence or len(speech) >= longest:
                return np.concatenate(speech)

    def transcribe(self, audio, model=None, strict=False):
        """strict drops pieces whisper isn't confident are speech."""
        segments, _ = (model or self.model).transcribe(
            audio, language="en", vad_filter=True, hotwords="Cyrus", beam_size=1
        )
        return " ".join(s.text.strip() for s in segments if not strict or confident(s)).strip()


class Mouth:
    def __init__(self):
        self.voice = Voice()

    def say(self, text, stop=None):
        """Play each sentence while the next one is still being generated.

        Setting the `stop` event cuts it off.
        """
        stop = stop or threading.Event()
        ready = queue.Queue()

        def generate():
            try:
                for sentence in sentences(text):
                    if stop.is_set():
                        break
                    ready.put(self.voice.render(sentence))
            finally:
                ready.put(None)

        threading.Thread(target=generate, daemon=True).start()
        stream = None
        try:
            while (item := ready.get()) is not None:
                audio, rate = item
                if stream is None:
                    stream = sd.OutputStream(samplerate=rate, channels=1, dtype="float32")
                    stream.start()
                samples = audio.astype("float32").reshape(-1, 1)
                step = rate // 10  # small pieces, so an interruption is quick
                for i in range(0, len(samples), step):
                    if stop.is_set():
                        break
                    stream.write(samples[i:i + step])
        finally:
            if stream is not None:
                if stop.is_set():
                    stream.abort()
                else:
                    stream.stop()  # waits for the audio to finish
                stream.close()


def listen_for_interrupt(ears, stop, done):
    """While CYRUS talks, check the last two seconds of audio for "Cyrus, stop"."""
    window, fresh = [], 0
    while not done.is_set():
        try:
            block = ears.blocks.get(timeout=0.1)
        except queue.Empty:
            continue
        window = (window + [block])[-67:]  # 2 s
        fresh += 1
        if fresh < 17 or not any(ears.level(b) > ears.threshold for b in window[-fresh:]):
            continue
        fresh = 0
        if wants_interrupt(ears.transcribe(np.concatenate(window), ears.spotter)):
            stop.set()
            return


def speak(ears, mouth, text):
    """Say something, listening for an interruption. Returns True if cut off."""
    ears.flush()
    stop, done = threading.Event(), threading.Event()
    listener = None
    if not wants_interrupt(text):  # don't let CYRUS interrupt itself
        listener = threading.Thread(target=listen_for_interrupt, args=(ears, stop, done), daemon=True)
        listener.start()
    try:
        mouth.say(text, stop)
    finally:
        done.set()
        if listener:
            listener.join()
    return stop.is_set()


def main():
    loaded, errors = plugins.load_all(config.PLUGIN_DIR)
    for error in errors:
        print(f"Skipped plugin {error}")
    router = Router(loaded, locked=is_locked)
    setup.hint()
    threading.Thread(target=update.watch, daemon=True).start()  # only notifies, never updates
    set_status("loading")
    print("Loading speech models...")
    ears, mouth = Ears(), Mouth()
    if not shutil.which("claude") and not config.api_key():
        print(f"No Claude Code or API key found. Put a key in {config.API_KEY_FILE}")

    with sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK, callback=ears.callback):
        print("Stay quiet for a second...")
        ears.calibrate()
        router.prepare()
        print('Listening. Say "Hey Cyrus". Ctrl+C to quit.')
        gate = Gate()
        awake_until = 0.0
        after_bare_wake = False  # the next reply answers a bare "Hey Cyrus"
        greeted = False  # waiting for a question after an unlock greeting
        while True:
            if greeting_requested():
                hello = greeting()
                print(f"CYRUS: {hello}")
                set_status("speaking")
                mouth.say(hello)
                ears.flush()
                awake_until = time.monotonic() + AFTER_GREETING
                greeted = True
            if greeted and time.monotonic() >= awake_until:
                print("Nothing asked after unlock, turning off.")
                break
            open_mic = time.monotonic() < awake_until
            set_status("conversing" if open_mic else "listening")
            audio = ears.utterance(until=awake_until if open_mic else None, patient=router.plan is not None)
            if audio is None:
                set_status("listening")  # the window closed: back to waiting for the wake word
                awake_until = 0.0
                continue
            started = time.monotonic() - len(audio) / RATE
            follow_up = started <= awake_until
            if not follow_up and command_after_wake(ears.transcribe(audio, ears.spotter)) is None:
                continue  # not talking to CYRUS: drop it
            router.prepare()
            text = ears.transcribe(audio, strict=follow_up)
            command = command_after_wake(text)
            said_wake_word = command is not None
            if not said_wake_word:
                if not follow_up:
                    continue
                rms = ears.voiced_level(audio)
                # The first reply after a bare "Hey Cyrus" only has to be confidently transcribed.
                loud = after_bare_wake or gate.directed(rms, ears.threshold)
                if not text or config.FOLLOW_UP_REQUIRES_WAKE or not loud:
                    # Probably room chatter: remember it and close the window.
                    if not text:
                        print(f"(follow-up dropped: nothing confidently transcribed; level {rms:.4f})")
                    elif config.FOLLOW_UP_REQUIRES_WAKE:
                        print("(follow-up dropped: follow-ups need the wake word)")
                    else:
                        need = max(ears.threshold * FOLLOW_UP_GAIN, gate.ambient * AMBIENT_MARGIN)
                        print(f"(follow-up dropped: too quiet, level {rms:.4f} < needed {need:.4f})")
                    gate.reject(rms)
                    awake_until, greeted, after_bare_wake = 0.0, False, False
                    continue
                command = text
            after_bare_wake = False
            if command:
                print(f"You: {command}")
                set_status("thinking")
                reply = router.handle(command, follow_up=not said_wake_word)
                listen_for = router.listen_for
            else:
                reply, listen_for = "Yes?", AFTER_WAKE
                after_bare_wake = True
            if reply:
                greeted = False  # you're talking to it, so stay on
                print(f"CYRUS: {reply}")
                set_status("speaking")
                interrupted = speak(ears, mouth, reply)
                ears.flush()  # don't listen to ourselves
                if interrupted:
                    print("(interrupted)")
                    listen_for = AFTER_WAKE  # you probably have something to say
            if router.shutdown:
                break  # a clean exit, so the service stays off
            # The window starts once CYRUS has finished talking.
            awake_until = time.monotonic() + listen_for if listen_for else 0.0


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
