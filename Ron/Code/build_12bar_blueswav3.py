from musicpy import C, P, chord, drum
from musicpy.daw import daw


# Helper: Create a strummed chord at a specific velocity (volume)
# Helper: Create a strummed chord at a specific velocity (volume)
# 3rd argument (dur) advances the playhead by the full beat duration before the next strum
# Helper: Create a strummed chord at a specific velocity (volume)
# Sets the last note's interval so the entire strum advances by exact `dur`
def strum(ch, dur, vel):
    strum_step = 1/64
    c = ch % (dur, strum_step)
    c.interval[-1] = dur - strum_step * (len(c) - 1)
    c.set_volume(vel)
    return c

#def strum(ch, dur, vel):
#    c = ch % (dur, 1/64)
#    c.set_volume(vel)
#    return c

# Helper: Build 1 bar of shuffled guitar strums (long-short triplet feel: 1/6 + 1/12 = 1/4 beat)
def shuffle_guitar_bar(root, chord_type=''):
    ch = C(f'{root}{chord_type}', 4)
    beat1 = strum(ch, 1/6, 75) + strum(ch, 1/12, 65)
    beat2 = strum(ch, 1/6, 95) + strum(ch, 1/12, 70)
    beat3 = strum(ch, 1/6, 80) + strum(ch, 1/12, 65)
    beat4 = strum(ch, 1/6, 95) + strum(ch, 1/12, 75)
    return beat1 + beat2 + beat3 + beat4

# 1. Guitar Track (12 bars, strummed with shuffle feel & dynamics)
chords = (
    shuffle_guitar_bar('C', '7') * 4 +
    shuffle_guitar_bar('F', '7') * 2 +
    shuffle_guitar_bar('C', '7') * 2 +
    shuffle_guitar_bar('G', '7') +
    shuffle_guitar_bar('F', '7') +
    shuffle_guitar_bar('C', '7') +
    strum(C('G7', 4), 1/8, 90) * 8  # Bar 12 driving turnaround
)

# 2. Walking Bassline (12 bars, accented on beats 1 and 3)
def walk_bar(notes_str):
    bar = chord(notes_str) % (1/4, 1/4)
    bar.set_volume([105, 85, 95, 85])
    return bar

bass = (
    walk_bar('C2, E2, G2, A2') * 4 +
    walk_bar('F2, A2, C3, D3') * 2 +
    walk_bar('C2, E2, G2, A2') * 2 +
    walk_bar('G2, B2, D3, F3') +
    walk_bar('F2, A2, C3, D3') +
    walk_bar('C2, E2, G2, A2') +
    walk_bar('G2, G2, D2, B1')
)

# 3. Shuffled Drum Track (12 bars; '0' is a rest in Musicpy drum syntax)
one_bar_shuffle = drum(
    'K;H, 0, H, S;H, 0, H, K;H, 0, H, S;H, 0, H',
    default_duration=1/12,
    default_interval=1/12
)
drums = (one_bar_shuffle * 12).notes
drums.set_volume([95, 65, 105, 65, 95, 65, 105, 65] * 12)

# Verify total bar lengths (sum of note intervals = 12.0 bars)
print(
    f"Lengths (bars) -> Guitar: {sum(chords.interval):.2f}, "
    f"Bass: {sum(bass.interval):.2f}, Drums: {sum(drums.interval):.2f}"
)

# Combine into Piece (28 = Clean Electric Guitar, 34 = Fingered Electric Bass)
song = P(
    tracks=[chords, bass, drums],
    instruments=[28, 34, 1],
    channels=[0, 1, 9],
    daw_channels=[0, 1, 2],
    bpm=140
)

sf2_path = "FluidR3_GM.sf2"  # Ensure this matches your .sf2 filename
renderer = daw(num=3, name='ArcadeBluesBuilder')
renderer.load(0, sf2_path)
renderer.load(1, sf2_path)
renderer.load(2, sf2_path)

renderer.export(song, mode="wav", filename="blues_track.wav")
print("Saved 12-bar shuffled blues_track.wav!")
