"""Pure-Python OPL2 (YM3812) renderer for Wolf3D-engine AdLib sound effects.

Implements id_sd.c's 2-operator FM sound effect playback (modulator cell 0 ->
carrier cell 3, alFeedCon = 0, waveform select enabled, 140 Hz note stream)
and outputs 16-bit mono PCM WAV bytes at 22050 Hz.
"""

import io
import math
import struct
import wave

RATE = 22050
TWO_PI = 2.0 * math.pi
MULT_TABLE = (0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 10.0, 12.0, 12.0, 15.0, 15.0)
# Approximate OPL2 ADSR rates (per sample at 22050 Hz) for 4-bit rate values 0..15.
ATTACK_TIME = (
    99.0, 2.8, 1.4, 0.9, 0.7, 0.45, 0.35, 0.22,
    0.17, 0.11, 0.08, 0.055, 0.035, 0.018, 0.008, 0.002,
)
DECAY_TIME = (
    99.0, 11.0, 6.0, 4.0, 3.0, 2.0, 1.5, 1.0,
    0.75, 0.5, 0.35, 0.24, 0.16, 0.08, 0.035, 0.012,
)


def _wave(phase: float, wf: int) -> float:
    s = math.sin(phase)
    if wf == 0:
        return s
    if wf == 1:
        return s if s > 0.0 else 0.0
    if wf == 2:
        return abs(s)
    # wf == 3: quarter-sine pulse
    p = phase % TWO_PI
    if p < math.pi * 0.5:
        return s
    if math.pi <= p < math.pi * 1.5:
        return abs(s)
    return 0.0


def _op_params(char_b: int, scale_b: int, atk_b: int, sus_b: int, wave_b: int):
    mult = MULT_TABLE[char_b & 0x0F]
    eg_sustain = bool(char_b & 0x20)
    tl = scale_b & 0x3F
    amp = 10.0 ** (-0.75 * tl / 20.0)
    ar = (atk_b >> 4) & 0x0F
    dr = atk_b & 0x0F
    sl = (sus_b >> 4) & 0x0F
    rr = sus_b & 0x0F
    sustain_lvl = 10.0 ** (-3.0 * sl / 20.0) if sl < 15 else 0.0
    wf = wave_b & 0x03
    atk_step = 1.0 / max(1.0, ATTACK_TIME[ar] * RATE) if ar > 0 else 0.0
    dec_step = 1.0 / max(1.0, DECAY_TIME[dr] * RATE) if dr > 0 else 0.0
    rel_step = 1.0 / max(1.0, DECAY_TIME[rr] * RATE) if rr > 0 else 0.0
    return mult, eg_sustain, amp, atk_step, dec_step, sustain_lvl, rel_step, wf


def render_adlib_chunk(chunk: bytes, rate: int = RATE) -> bytes | None:
    """Render one AUDIOT AdLib sound chunk to WAV bytes, or None if invalid/empty."""
    if len(chunk) < 23:
        return None
    length = struct.unpack_from("<I", chunk, 0)[0]
    inst = chunk[6:22]
    block = chunk[22] & 0x07
    data = chunk[23 : 23 + min(length, len(chunk) - 23)]
    if not data or (inst[6] | inst[7]) == 0:
        return None

    m_mult, m_egs, m_amp, m_atk, m_dec, m_sl, m_rel, m_wf = _op_params(
        inst[0], inst[2], inst[4], inst[6], inst[8]
    )
    c_mult, c_egs, c_amp, c_atk, c_dec, c_sl, c_rel, c_wf = _op_params(
        inst[1], inst[3], inst[5], inst[7], inst[9]
    )

    samples_per_tick = max(1, rate // 140)
    # Release tail: up to 0.18s
    tail_ticks = 25
    total_ticks = len(data) + tail_ticks

    m_phase = 0.0
    c_phase = 0.0
    m_env = 0.0
    c_env = 0.0
    m_st = 0  # 0=off, 1=atk, 2=dec, 3=sus, 4=rel
    c_st = 0
    key_on = False
    freq = 0.0
    out = bytearray()
    pack_h = struct.Struct("<h").pack

    for t in range(total_ticks):
        b = data[t] if t < len(data) else 0
        if b:
            # OPL2 frequency: f_hz = fnum * 49716 / 2^(20 - block)
            freq = b * (49716.0 / (1 << (20 - block)))
            if not key_on:
                key_on = True
                m_st = 1 if m_atk > 0 else 2
                c_st = 1 if c_atk > 0 else 2
                if m_st == 2:
                    m_env = 1.0
                if c_st == 2:
                    c_env = 1.0
        else:
            if key_on:
                key_on = False
                if m_st != 0:
                    m_st = 4
                if c_st != 0:
                    c_st = 4

        m_inc = TWO_PI * freq * m_mult / rate
        c_inc = TWO_PI * freq * c_mult / rate

        for _ in range(samples_per_tick):
            # Modulator envelope
            if m_st == 1:
                m_env += m_atk
                if m_env >= 1.0:
                    m_env = 1.0
                    m_st = 2
            elif m_st == 2:
                m_env -= m_dec
                if m_env <= m_sl:
                    m_env = m_sl
                    m_st = 3 if m_egs else 4
            elif m_st == 4:
                m_env -= m_rel
                if m_env <= 0.0:
                    m_env = 0.0
                    m_st = 0

            # Carrier envelope
            if c_st == 1:
                c_env += c_atk
                if c_env >= 1.0:
                    c_env = 1.0
                    c_st = 2
            elif c_st == 2:
                c_env -= c_dec
                if c_env <= c_sl:
                    c_env = c_sl
                    c_st = 3 if c_egs else 4
            elif c_st == 4:
                c_env -= c_rel
                if c_env <= 0.0:
                    c_env = 0.0
                    c_st = 0

            if c_env <= 0.0 and not key_on:
                out.extend(b"\x00\x00")
            else:
                mod = _wave(m_phase, m_wf) * m_env * m_amp * 4.0
                car = _wave(c_phase + mod, c_wf) * c_env * c_amp
                val = int(max(-32767, min(32767, car * 24000.0)))
                out.extend(pack_h(val))
                m_phase += m_inc
                c_phase += c_inc
                if m_phase > TWO_PI * 1024:
                    m_phase %= TWO_PI
                if c_phase > TWO_PI * 1024:
                    c_phase %= TWO_PI

        if t >= len(data) and c_st == 0:
            break

    # Trim trailing silence
    while len(out) >= 4 and out[-2:] == b"\x00\x00":
        del out[-2:]
    if not out:
        return None

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(out))
    return buf.getvalue()
