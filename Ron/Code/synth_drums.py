from pydub import AudioSegment
from pydub.generators import Sine, WhiteNoise


class Synth:
    def __init__(self):
        self.instrument_name = "DrumSynth"

    def generate_sound(self, current_note, bpm=120):
        ms_per_bar = (60_000 / bpm) * 4
        duration_ms = max(20, int(current_note.duration * ms_per_bar))
        note_num = current_note.degree

        if note_num == 36:    # Kick
            snd = Sine(65).to_audio_segment(duration=120).fade_out(100)
        elif note_num == 38:  # Snare
            snd = WhiteNoise().to_audio_segment(duration=110).fade_out(90) - 6
        else:                 # Hi-hat
            snd = WhiteNoise().to_audio_segment(duration=40).fade_out(35) - 10

        return snd + AudioSegment.silent(duration=max(0, duration_ms - len(snd)))
