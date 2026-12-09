import os
import random

from musicpy import C, P, chord, drum
from musicpy.daw import daw
from pydub import AudioSegment
from pydub.generators import Sawtooth, Sine, Square, WhiteNoise

"""

What This Script Generates in ./game_audio/


File	Technique Used	Arcade Usage
bgm_arcade.wav	musicpy.daw + .sf2 (Square Lead, Synth Bass, Drums)	arcade.play_sound(bgm, loop=True)
game_over_won.wav	musicpy.daw + .sf2 (Brass Section fanfare)	Victory / level clear screen
game_over_loss.wav	musicpy.daw + .sf2 (Descending Tuba/Brass)	Game over screen
sfx_laser.wav	pydub Square-wave downward frequency sweep	Space/arcade laser fire
sfx_bullet.wav	pydub Sine punch + WhiteNoise snap	Rapid machine-gun / projectile shot
sfx_rocket.wav	pydub Sawtooth rise + filtered noise whoosh	Missile / thruster launch
sfx_fireworks.wav	pydub Multi-layered whistles + low-end booms	End-of-round celebration
sfx_card_deal.wav	pydub 45ms crisp noise transient	Dealing a single card
sfx_card_shuffle.wav	pydub Staggered 18-card riffle cascade	Deck shuffle before a hand


Quick Tip for Looping bgm_arcade.wav

SoundFonts often leave ~0.3 seconds of reverb tail at the end of a rendered WAV file. If you hear a slight pause when bgm_arcade.wav loops in Arcade, trim it to the exact mathematical length of 4 bars at 130 BPM ((60_000 / 130) * 4 * 4 = 7384 ms) using AudioSegment.from_wav("game_audio/bgm_arcade.wav")[:7384].export(...).
Once you run this and test the sounds, let me know if you want to tweak any specific effect (like making the lasers longer, deepening the explosions, or adding a second background music track for menu vs. gameplay).

"""
SF2_PATH = "FluidR3_GM.sf2"  # Match your .sf2 filename
OUT_DIR = "game_audio"
os.makedirs(OUT_DIR, exist_ok=True)

def render_midi_wav(piece, filename, num_channels=1):
    renderer = daw(num=num_channels, name="SFXBuilder")
    for ch in range(num_channels):
        renderer.load(ch, SF2_PATH)
    renderer.export(piece, mode="wav", filename=os.path.join(OUT_DIR, filename))
    print(f"Exported {filename}")

# ==============================================================================
# 1. BACKGROUND MUSIC (Upbeat Synthwave / Arcade Loop - 130 BPM)
# ==============================================================================
arp = (
    (chord('A3, C4, E4, A4') % (1/16, 1/16)) * 4 +
    (chord('F3, A3, C4, F4') % (1/16, 1/16)) * 4 +
    (chord('C4, E4, G4, C5') % (1/16, 1/16)) * 4 +
    (chord('G3, B3, D4, G4') % (1/16, 1/16)) * 4
)
bass_bgm = (
    (chord('A1, A2') % (1/8, 1/8)) * 4 +
    (chord('F1, F2') % (1/8, 1/8)) * 4 +
    (chord('C2, C3') % (1/8, 1/8)) * 4 +
    (chord('G1, G2') % (1/8, 1/8)) * 4
)
drums_bgm = (drum('K;H, H, S;H, H, K;H, H, S;H, H', default_duration=1/8, default_interval=1/8) * 4).notes

# GM 81 = Square Lead, GM 39 = Synth Bass 1
bgm_piece = P(
    tracks=[arp, bass_bgm, drums_bgm],
    instruments=[81, 39, 1],
    channels=[0, 1, 9],
    daw_channels=[0, 1, 2],
    bpm=130
)
render_midi_wav(bgm_piece, "bgm_arcade.wav", num_channels=3)

# ==============================================================================
# 1B. SECOND BACKGROUND MUSIC (Chill Menu / Card Table Lounge - 95 BPM, 8 Bars)
# ==============================================================================
# Smooth Electric Piano chords (FMaj7 -> Em7 -> Dm7 -> Cmaj7, 2 bars each)
menu_chords = (
    (chord('F3, A3, C4, E4') % (2, 1/32)) +
    (chord('E3, G3, B3, D4') % (2, 1/32)) +
    (chord('D3, F3, A3, C4') % (2, 1/32)) +
    (chord('C3, E3, G3, B3') % (2, 1/32))
)
# Fix the trailing interval on each 2-bar chord so total length is exact 8.0 bars
for idx in (3, 7, 11, 15):
    menu_chords.interval[idx] = 2 - (1/32 * 3)
menu_chords.set_volume(75)

# Gentle Melody Lead (Vibraphone / Bell-like melody over the chords)
menu_melody = (
    chord('A4, G4, E4, C4, D4, E4, G4, E4') % (1/2, 1/2) +
    chord('F4, E4, D4, C4, B3, D4, E4, C4') % (1/2, 1/2)
)
menu_melody.set_volume(90)

# Mellow Upright/Finger Bass (Half notes on root & fifth)
menu_bass = (
    chord('F2, C2, F2, C2') % (1/2, 1/2) +
    chord('E2, B1, E2, B1') % (1/2, 1/2) +
    chord('D2, A1, D2, A1') % (1/2, 1/2) +
    chord('C2, G1, C2, G1') % (1/2, 1/2)
)
menu_bass.set_volume(85)

# Soft Lounge Beat (Light Kick + Closed Hi-Hat + Rimshot)
lounge_bar = drum(
    'K;H, H, H, H, S;H, H, K;H, H',
    default_duration=1/8,
    default_interval=1/8
)
menu_drums = (lounge_bar * 8).notes
menu_drums.set_volume([75, 45, 50, 45, 70, 45, 65, 45] * 8)

# GM 5 = Electric Piano 1, GM 12 = Vibraphone, GM 33 = Acoustic Bass
menu_bgm_piece = P(
    tracks=[menu_chords, menu_melody, menu_bass, menu_drums],
    instruments=[5, 12, 33, 1],
    channels=[0, 1, 2, 9],
    daw_channels=[0, 1, 2, 3],
    bpm=95
)
render_midi_wav(menu_bgm_piece, "bgm_menu_chill.wav", num_channels=4)

# ==============================================================================
# 2. GAME OVER WON & GAME OVER LOSS STINGERS (SoundFont Brass & Synth)
# ==============================================================================
# Victory Fanfare (GM 57 = Trumpet, GM 62 = Brass Section)
win_melody = chord('C5, C5, C5, C5, G#4, A#4, C5, A#4, C5') % (
    [1/12, 1/12, 1/12, 1/4, 1/4, 1/4, 1/6, 1/12, 1/2],
    [1/12, 1/12, 1/12, 1/4, 1/4, 1/4, 1/6, 1/12, 1/2]
)
win_piece = P(tracks=[win_melody], instruments=[62], channels=[0], daw_channels=[0], bpm=140)
render_midi_wav(win_piece, "game_over_won.wav")

# Loss Stinger (Descending sad trombone / synth brass)
loss_melody = chord('D4, C#4, C4, B3') % ([1/4, 1/4, 1/4, 3/4], [1/4, 1/4, 1/4, 3/4])
loss_piece = P(tracks=[loss_melody], instruments=[58], channels=[0], daw_channels=[0], bpm=110)
render_midi_wav(loss_piece, "game_over_loss.wav")

# ==============================================================================
# 3. BULLETS, LASERS, ROCKETS & FIREWORKS (Pure Pydub Synthesis)
# ==============================================================================
def freq_sweep(gen_cls, start_hz, end_hz, duration_ms, steps=25, gain_db=0):
    step_ms = max(2, duration_ms // steps)
    out = AudioSegment.empty()
    for i in range(steps):
        t = i / max(1, steps - 1)
        hz = start_hz + (end_hz - start_hz) * t
        out += gen_cls(hz).to_audio_segment(duration=step_ms)
    return out.fade_out(min(40, duration_ms // 2)) + gain_db

# Laser Blast (Fast high-to-low square/sawtooth pew)
laser = freq_sweep(Square, 1400, 180, duration_ms=160, steps=30, gain_db=-6)
laser.export(os.path.join(OUT_DIR, "sfx_laser.wav"), format="wav")

# Bullet Shot (Punchy low thump + crisp noise crack)
bullet_thump = freq_sweep(Sine, 260, 55, duration_ms=70, steps=14, gain_db=-2)
bullet_crack = WhiteNoise().to_audio_segment(duration=55).fade_out(45) - 6
bullet = bullet_thump.overlay(bullet_crack)
bullet.export(os.path.join(OUT_DIR, "sfx_bullet.wav"), format="wav")

# Rocket Launch (Rising pitch whoosh + rumble)
rocket_whoosh = WhiteNoise().to_audio_segment(duration=650).fade_in(120).fade_out(250) - 5
rocket_rumble = freq_sweep(Sawtooth, 75, 160, duration_ms=650, steps=35, gain_db=-8)
rocket = rocket_whoosh.overlay(rocket_rumble)
rocket.export(os.path.join(OUT_DIR, "sfx_rocket.wav"), format="wav")

# Fireworks Show (Whistle launches + staggered crackling bursts)
fireworks = AudioSegment.silent(duration=3200)
for launch_ms in (100, 650, 1200, 1850, 2300):
    whistle = freq_sweep(Sine, 900, 2400, duration_ms=320, steps=25, gain_db=-10)
    boom = (WhiteNoise().to_audio_segment(duration=450).fade_in(10).fade_out(380) - 4).overlay(
        freq_sweep(Sine, 140, 35, duration_ms=350, steps=20, gain_db=-3)
    )
    fireworks = fireworks.overlay(whistle, position=launch_ms)
    fireworks = fireworks.overlay(boom, position=launch_ms + 330)
fireworks.export(os.path.join(OUT_DIR, "sfx_fireworks.wav"), format="wav")

# 4. CARD SHUFFLE & SINGLE CARD DEALT (Crisp Fluttering Noise Bursts)
# ==============================================================================
# Card Dealt (Quick 45ms paper flick)
card_deal = WhiteNoise().to_audio_segment(duration=45).fade_in(5).fade_out(30) - 8
card_deal.export(os.path.join(OUT_DIR, "sfx_card_deal.wav"), format="wav")

# Card Shuffle (Riffle cascade of ~18 rapid micro-snaps)
shuffle = AudioSegment.silent(duration=550)
for i in range(18):
    pos = i * 24 + random.randint(0, 8)
    snap = WhiteNoise().to_audio_segment(duration=18).fade_in(2).fade_out(14) - random.randint(7, 12)
    shuffle = shuffle.overlay(snap, position=pos)
shuffle.export(os.path.join(OUT_DIR, "sfx_card_shuffle.wav"), format="wav")

print("All 9 WAV files generated in ./game_audio/!")
