from pydub.generators import Triangle


class Synth:
    def __init__(self):
        self.instrument_name = "ChordSynth"

    def generate_sound(self, current_note, bpm=120):
        ms_per_bar = (60_000 / bpm) * 4
        duration_ms = max(20, int(current_note.duration * ms_per_bar))
        freq = 440.0 * (2.0 ** ((current_note.degree - 69) / 12.0))
        snd = Triangle(freq).to_audio_segment(duration=duration_ms)
        return snd.fade_in(10).fade_out(min(250, duration_ms // 2))
