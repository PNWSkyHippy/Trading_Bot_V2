from musicpy import C, P, chord, drum
from musicpy.daw import daw

# 1. Chords (Octave 5)
chords = (
    (C('C', 5) % (1, 1)) * 4 +
    (C('F', 5) % (1, 1)) * 2 +
    (C('C', 5) % (1, 1)) * 2 +
    (C('G', 5) % (1, 1)) +
    (C('F', 5) % (1, 1)) +
    (C('C', 5) % (1, 1)) +
    (C('G7', 5) % (1/8, 1/8)) * 8
)

# 2. Walking Bassline
walk_c = chord('C2, E2, G2, A2') % (1/4, 1/4)
walk_f = chord('F2, A2, C3, D3') % (1/4, 1/4)
walk_g = chord('G2, B2, D3, F3') % (1/4, 1/4)
turnaround = chord('G2, G2, D2, B1') % (1/4, 1/4)

bass = (
    walk_c * 4 +
    walk_f * 2 +
    walk_c * 2 +
    walk_g + walk_f + walk_c + turnaround
)

# 3. Drum Track (.notes converts the drum object into a chord object for P())
one_bar_beat = drum('K;H, H, S;H, H, K;H, K;H, S;H, H', default_duration=1/8, default_interval=1/8)
drums = (one_bar_beat * 12).notes

song = P(
    tracks=[chords, bass, drums],
    channels=[0, 1, 9],
    daw_channels=[0, 1, 2],
    bpm=140
)

# Load the .py synth files
renderer = daw(num=3, name='ArcadeBluesBuilder')
renderer.load(0, "synth_chords.py")
renderer.load(1, "synth_bass.py")
renderer.load(2, "synth_drums.py")

# Export directly as WAV
renderer.export(song, mode="wav", filename="blues_track.wav")
print("Saved blues_track.wav!")
