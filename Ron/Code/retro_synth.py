from musicpy.daw import Synth
from pydub.generators import Sine, Square, Triangle, WhiteNoise


class RetroGameSynth(Synth):
    def __init__(self, wave="triangle", decay_ms=180):
        super().__init__()
        self.instrument_name = "RetroSynth"
        self.wave = wave
        self.decay_ms = decay_ms

    def generate_sound(self, current_note, bpm=120, channel=0):
        # Convert note duration (in bars) to milliseconds
        ms_per_bar = (60_000 / bpm) * 4
        duration_ms = max(20, int(current_note.duration * ms_per_bar))
        freq = current_note.frequency

        # Route MIDI drum channel (channel 9) to synthesized percussion
        if channel == 9:
            note_num = current_note.degree
            if note_num == 36:    # Kick drum (low sine drop)
                snd = Sine(65).to_audio_segment(duration=120).fade_out(100)
            elif note_num == 38:  # Snare drum (white noise burst)
                snd = WhiteNoise().to_audio_segment(duration=110).fade_out(90) - 6
            else:                 # Hi-hat (short crisp tick)
                snd = WhiteNoise().to_audio_segment(duration=40).fade_out(35) - 10
            return snd + AudioSegment.silent(duration=max(0, duration_ms - len(snd)))

        # Melodic / Chord waveforms
        if self.wave == "square":
            gen = Square(freq)
        elif self.wave == "sine":
            gen = Sine(freq)
        else:
            gen = Triangle(freq)

        snd = gen.to_audio_segment(duration=duration_ms)
        return snd.fade_in(10).fade_out(min(self.decay_ms, duration_ms // 2))
