from musicpy import C, P, chord, drum
from musicpy.daw import daw

# 1. Chords (Octave 4 or 5; Octave 4 sits right in the natural guitar range)
chords = (
    (C('C', 4) % (1, 1)) * 4 +
    (C('F', 4) % (1, 1)) * 2 +
    (C('C', 4) % (1, 1)) * 2 +
    (C('G', 4) % (1, 1)) +
    (C('F', 4) % (1, 1)) +
    (C('C', 4) % (1, 1)) +
    (C('G7', 4) % (1/8, 1/8)) * 8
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

# 3. Drum Track
one_bar_beat = drum('K;H, H, S;H, H, K;H, K;H, S;H, H', default_duration=1/8, default_interval=1/8)
drums = (one_bar_beat * 12).notes

# General MIDI Instrument Numbers (1-based in Musicpy):
# 28 = Electric Guitar (clean) | 30 = Overdriven Guitar | 26 = Steel Acoustic Guitar
# 33 = Acoustic Upright Bass   | 34 = Electric Bass (finger)
# Channel 9 automatically uses the Standard Drum Kit
song = P(
    tracks=[chords, bass, drums],
    instruments=[28, 34, 1],
    channels=[0, 1, 9],
    daw_channels=[0, 1, 2],
    bpm=140
)

# Load your .sf2 file onto all 3 channels
sf2_path = "FluidR3_GM.sf2"  # Update filename to match your downloaded .sf2
renderer = daw(num=3, name='ArcadeBluesBuilder')
renderer.load(0, sf2_path)
renderer.load(1, sf2_path)
renderer.load(2, sf2_path)

renderer.export(song, mode="wav", filename="blues_track.wav")
print("Saved realistic blues_track.wav!")
