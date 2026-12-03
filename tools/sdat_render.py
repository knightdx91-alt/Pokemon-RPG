#!/usr/bin/env python3
"""
Render sequences (SSEQ) from a Nintendo DS sound archive (SDAT) to WAV files: a small software model of the DS
sequencer + sound channels, for the game's sound effects (and later its music).

Input: the ROM's sound archive (Pokémon Platinum: the only SDAT in the ROM, read with ndspy; the ROM stays in /tmp).
Model (NitroSDK SND / the community's SSEQ players, e.g. SSEQPlayer's documented behaviour):
  - The sequencer updates 192 times a second (64 * 2728 cycles of 33.513982 MHz); each update adds the tempo to a
    counter and runs one tick whenever it passes 240 (a quarter note = 48 ticks).
  - Volumes are in tenths of a decibel: velocity, track volume, expression and the sequence's own volume each through
    the square-law table (400 log10(x / 127), floor -723); the envelope amplitude starts at -723 << 7 and runs
    attack (amp = amp * a / 255), decay to the sustain level, release, with SND's attack / fall conversions.
  - Pitch in 1/64 semitones: key - note-definition key, pitch bend (value * range / 2), sweep pitch fading out over the
    note, vibrato LFO (pitch / volume / pan). Samples PCM8 / PCM16 / IMA-ADPCM, linear interpolation, loops; PSG square
    waves (8-step duty) and LFSR noise for PSG instruments.
Music: sequences that loop (a track jumps back) are rendered up to the end of their SECOND time through the loop and
written as Ogg Vorbis with the loop start in the file (LOOPSTART comment + a .json sidecar {loop_start, length} in
seconds): the second pass carries the first pass's ringing notes, so the jump back is seamless. Vibrato as SSEQPlayer:
counter += speed << 6 per update (wraps at 0x8000), sine(counter >> 8) * depth * range, << 6 (pitch) or * 60 (volume),
>> 14.
Usage: python3 tools/sdat_render.py [--ogg] <rom.nds> <out_dir> NAME [NAME ...]   (sequence names, e.g. SEQ_TOWN01_D)
"""
import math, os, struct, subprocess, sys, wave
import numpy as np

RATE = 32768
UPDATE = 64 * 2728 / 33513982.0      # seconds per sequencer update
AMP_MIN = -723


def cb(x):
    """SNDi_DecibelSquareTable: 0..127 -> tenths of a dB."""
    x = max(0, min(127, int(x)))
    return AMP_MIN if x == 0 else max(AMP_MIN, int(round(400 * math.log10(x / 127.0))))


ATTACK_TAIL = [0x00, 0x01, 0x05, 0x0E, 0x1A, 0x26, 0x33, 0x3F, 0x49, 0x54, 0x5C, 0x64, 0x6D, 0x74, 0x7B, 0x7F, 0x84, 0x89, 0x8F]


def cnv_attack(a):
    return 255 - a if a < 0x6D else ATTACK_TAIL[0x7F - a]


def cnv_fall(d):
    if d == 0x7F:
        return 0xFFFF
    if d == 0x7E:
        return 0x3C00
    if d < 0x32:
        return d * 2 + 1
    return 0x1E00 // (0x7E - d)


def decode_wave(w):
    """SWAV -> (list of float samples, loop start, rate)."""
    d = bytes(w.data)
    t = int(w.waveType)
    if t == 0:      # PCM8
        s = [((b ^ 0x80) - 128) / 128.0 for b in d]
        loop = w.loopOffset * 4
    elif t == 1:    # PCM16
        s = [v / 32768.0 for v in struct.unpack('<%dh' % (len(d) // 2), d[:len(d) // 2 * 2])]
        loop = w.loopOffset * 2
    else:           # IMA-ADPCM: 4-byte header (s16 predictor, u8 index), then nibbles low first
        idx_t = [-1, -1, -1, -1, 2, 4, 6, 8]
        steps = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
                 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724,
                 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026,
                 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500,
                 20350, 22385, 24623, 27086, 29794, 32767]
        pred, idx = struct.unpack_from('<hB', d, 0)
        s = []
        for b in d[4:]:
            for nib in (b & 15, b >> 4):
                st = steps[idx]
                diff = st >> 3
                if nib & 1: diff += st >> 2
                if nib & 2: diff += st >> 1
                if nib & 4: diff += st
                pred = max(-32768, min(32767, pred - diff if nib & 8 else pred + diff))
                idx = max(0, min(88, idx + idx_t[nib & 7]))
                s.append(pred / 32768.0)
        loop = max(0, (w.loopOffset - 1) * 8)
    return np.array(s, dtype=np.float32), (loop if w.isLooped else None), w.sampleRate


class Voice:
    def __init__(self, nd, key, vel, dur, track, wave):
        self.nd, self.key, self.vel, self.track = nd, key, vel, track
        self.left = dur                     # ticks until release (0 = until the track says so: tie / mono)
        self.state = 'attack'
        self.amp = AMP_MIN << 7
        self.att = cnv_attack(track.attack if track.attack is not None else nd.attack)
        self.dec = cnv_fall(track.decay if track.decay is not None else nd.decay)
        self.sus = cb(track.sustain if track.sustain is not None else nd.sustain) << 7
        self.rel = cnv_fall(track.release if track.release is not None else nd.release)
        self.wave = wave                    # (samples, loop, rate) or ('psg', duty) / ('noise',)
        self.phase = 0.0
        self.sweep = track.sweep
        self.sweep_len = max(1, dur) if dur else 1
        self.sweep_t = 0
        self.lfo_t = 0
        self.lfo_counter = 0
        self.lfsr = 0x7FFF
        self.dead = False

    def update(self):                       # once per sequencer update
        if self.state == 'attack':
            self.amp = (self.att * self.amp) // 255
            if self.amp == 0:
                self.state = 'decay'
        elif self.state == 'decay':
            self.amp -= self.dec
            if self.amp <= self.sus:
                self.amp = self.sus
                self.state = 'sustain'
        elif self.state == 'release':
            self.amp -= self.rel
            if self.amp <= AMP_MIN << 7:
                self.dead = True
        self.lfo_t += 1
        tr = self.track
        if self.lfo_t > tr.mod_delay:
            self.lfo_counter = (self.lfo_counter + (tr.mod_speed << 6)) & 0x7FFF


class Track:
    def __init__(self, seq, pc):
        self.seq, self.pc = seq, pc
        self.wait = 0
        self.ended = False
        self.instr = 0
        self.vol, self.expr, self.pan = 127, 127, 64
        self.transpose = 0
        self.bend, self.bend_range = 0, 2
        self.sweep = 0
        self.attack = self.decay = self.sustain = self.release = None
        self.mod_depth, self.mod_speed, self.mod_type, self.mod_range, self.mod_delay = 0, 16, 0, 1, 0
        self.stack, self.loops = [], []
        self.mono = False
        self.tie = False
        self.voices = []


def render(sd, name, seconds_max=20.0, loop=False):
    """-> (left, right, loop_start_s or None). With loop, stops at the end of the second pass through the loop."""
    seqs = dict((n, s) for n, s in sd.sequences if s is not None)
    s = seqs[name]
    s.parse()
    bank = sd.banks[s.bankID][1]
    swars = [sd.waveArchives[i][1] if 0 <= i < len(sd.waveArchives) and sd.waveArchives[i][1] else None for i in bank.waveArchiveIDs]
    events = s.events
    index = {id(e): i for i, e in enumerate(events)}
    cache = {}
    tracks = [Track(s, 0)]
    out_l, out_r = [], []
    voices = []
    tempo, counter = 120, 0
    seq_vol = cb(s.volume)
    var = [0] * 32
    t_audio = 0.0
    per_update = RATE * UPDATE
    acc = 0.0
    updates = 0
    ctx = {'t': 0, 'loop': None}           # samples so far; (start, end) of the first loop, in samples
    stop_at = None
    limit = 600.0 if loop else seconds_max
    while updates * UPDATE < limit:
        counter += tempo
        while counter >= 240:
            counter -= 240
            for tr in list(tracks):
                step_track(tr, events, index, tracks, voices, bank, swars, cache, var, ctx)
                if tr.tempo_set is not None:
                    tempo = tr.tempo_set
                    tr.tempo_set = None
            # note lengths count in ticks
            for v in voices:
                if v.left > 0 and v.state != 'release':
                    v.left -= 1
                    if v.left == 0:
                        v.state = 'release'
                v.sweep_t += 1
        for v in voices:
            v.update()
        voices[:] = [v for v in voices if not v.dead]
        # synthesize this update's samples
        acc += per_update
        n = int(acc)
        acc -= n
        mix(voices, n, out_l, out_r, seq_vol)
        ctx['t'] += n
        updates += 1
        if loop and ctx['loop'] and stop_at is None:
            a, b = ctx['loop']
            stop_at = b + (b - a)
        if stop_at is not None and ctx['t'] >= stop_at:
            l = np.concatenate(out_l)[:stop_at]
            r = np.concatenate(out_r)[:stop_at]
            return l, r, ctx['loop']
        if all(t.ended for t in tracks) and not voices:
            break
    return out_l, out_r, None


def step_track(tr, events, index, tracks, voices, bank, swars, cache, var, ctx):
    tr.__dict__.setdefault('tempo_set', None)
    tr.__dict__.setdefault('visit', {})
    if tr.ended:
        return
    if tr.wait > 0:
        tr.wait -= 1
        if tr.wait > 0:
            return
    while not tr.ended:
        if tr.pc >= len(events):
            tr.ended = True
            return
        e = events[tr.pc]
        tr.visit.setdefault(tr.pc, ctx['t'])
        tr.pc += 1
        k = type(e).__name__
        if k == 'NoteSequenceEvent':
            play_note(tr, e, voices, bank, swars, cache)
            if tr.mono:
                tr.wait = e.duration
                return
        elif k == 'RestSequenceEvent':
            tr.wait = e.duration
            if tr.wait > 0:
                return
        elif k == 'InstrumentSwitchSequenceEvent':
            tr.instr = e.instrumentID
        elif k == 'BeginTrackSequenceEvent':
            t = Track(tr.seq, index[id(e.firstEvent)])
            t.tempo_set = None
            tracks.append(t)
        elif k == 'JumpSequenceEvent' and id(e.destination) not in index:
            # HeartGold has a jump into the middle of an event ndspy doesn't list: the track ends there
            tr.ended = True
            for v in tr.voices:
                if v.state != 'release':
                    v.state = 'release'
            return
        elif k == 'JumpSequenceEvent':
            dest = index[id(e.destination)]
            if dest < tr.pc and dest in tr.visit and ctx['loop'] is None:
                ctx['loop'] = (tr.visit[dest], ctx['t'])      # the first jump back: one pass of the loop
            tr.pc = dest
        elif k == 'CallSequenceEvent':
            tr.stack.append(tr.pc)
            tr.pc = index[id(e.destination)]
        elif k == 'ReturnSequenceEvent':
            tr.pc = tr.stack.pop() if tr.stack else len(events)
        elif k == 'EndTrackSequenceEvent':
            tr.ended = True
            for v in tr.voices:
                if v.state != 'release':
                    v.state = 'release'
            return
        elif k == 'PanSequenceEvent':
            tr.pan = e.value
        elif k == 'TrackVolumeSequenceEvent':
            tr.vol = e.value
        elif k == 'ExpressionSequenceEvent':
            tr.expr = e.value
        elif k == 'TransposeSequenceEvent':
            tr.transpose = e.value - 256 if e.value > 127 else e.value
        elif k == 'PortamentoSequenceEvent':          # 0xC4 = pitch bend
            tr.bend = e.value - 256 if e.value > 127 else e.value
        elif k == 'PortamentoRangeSequenceEvent':     # 0xC5 = pitch bend range
            tr.bend_range = e.value
        elif k == 'SweepPitchSequenceEvent':
            tr.sweep = e.value - 65536 if e.value > 32767 else e.value
        elif k == 'TempoSequenceEvent':
            tr.tempo_set = e.value
        elif k == 'MonoPolySequenceEvent':
            tr.mono = int(getattr(e, 'value', 0)) == 1
        elif k == 'TieSequenceEvent':
            tr.tie = bool(getattr(e, 'value', 0))
        elif k == 'AttackRateSequenceEvent':
            tr.attack = e.value
        elif k == 'DecayRateSequenceEvent':
            tr.decay = e.value
        elif k == 'SustainRateSequenceEvent':
            tr.sustain = e.value
        elif k == 'ReleaseRateSequenceEvent':
            tr.release = e.value
        elif k == 'VibratoDepthSequenceEvent':
            tr.mod_depth = e.value
        elif k == 'VibratoSpeedSequenceEvent':
            tr.mod_speed = e.value
        elif k == 'VibratoTypeSequenceEvent':
            tr.mod_type = int(getattr(e, 'value', 0))
        elif k == 'VibratoRangeSequenceEvent':
            tr.mod_range = e.value
        elif k == 'VibratoDelaySequenceEvent':
            tr.mod_delay = e.value
        elif k == 'BeginLoopSequenceEvent':
            tr.loops.append([tr.pc, e.loopCount])
        elif k == 'EndLoopSequenceEvent':
            if tr.loops:
                lp = tr.loops[-1]
                if lp[1] == 0:
                    tr.pc = lp[0]
                else:
                    lp[1] -= 1
                    if lp[1] > 0:
                        tr.pc = lp[0]
                    else:
                        tr.loops.pop()
        # everything else (variables, priority, portamento glide, define tracks) has no effect on a sound effect


def note_def(bank, instr, key):
    if instr >= len(bank.instruments) or bank.instruments[instr] is None:
        return None
    ins = bank.instruments[instr]
    c = type(ins).__name__
    if c == 'SingleNoteInstrument':
        return ins.noteDefinition
    if c == 'RangeInstrument':
        i = key - ins.firstPitch
        return ins.noteDefinitions[i] if 0 <= i < len(ins.noteDefinitions) else None
    if c == 'RegionalInstrument':
        for r in ins.regions:
            if key <= r.lastPitch:
                return r.noteDefinition
    return None


def play_note(tr, e, voices, bank, swars, cache):
    key = e.pitch + tr.transpose
    nd = note_def(bank, tr.instr, key)
    if nd is None:
        return
    t = int(nd.type)
    if t == 1:
        ck = (nd.waveArchiveIDID, nd.waveID)
        if ck not in cache:
            sw = swars[nd.waveArchiveIDID] if nd.waveArchiveIDID < len(swars) else None
            cache[ck] = decode_wave(sw.waves[nd.waveID]) if sw and nd.waveID < len(sw.waves) else None
        wave = cache[ck]
        if wave is None:
            return
    elif t == 2:
        wave = ('psg', nd.waveID)
    else:
        wave = ('noise',)
    if tr.mono:
        for v in tr.voices:
            v.state = 'release'
    v = Voice(nd, key, e.velocity, e.duration, tr, wave)
    tr.voices = [x for x in tr.voices if not x.dead] + [v]
    voices.append(v)


def _noise_table():
    out, lfsr = [], 0x7FFF
    for _ in range(32767):
        bit = lfsr & 1
        lfsr >>= 1
        if bit:
            lfsr ^= 0x6000
        out.append(0.6 if lfsr & 1 else -0.6)
    return np.array(out, dtype=np.float32)


NOISE = None


def sine(arg):
    """SND's sine: arg 0..127 is one period, -127..127."""
    return int(round(127 * math.sin(2 * math.pi * (arg & 127) / 128.0)))


def mix(voices, n, out_l, out_r, seq_vol):
    global NOISE
    if n <= 0:
        return
    bl = np.zeros(n, dtype=np.float32)
    br = np.zeros(n, dtype=np.float32)
    idx = np.arange(1, n + 1, dtype=np.float64)
    for v in voices:
        tr = v.track
        # pitch in 1/64 semitones
        p = (v.key - v.nd.pitch) * 64 + (tr.bend * tr.bend_range) // 2
        if v.sweep and v.sweep_t < v.sweep_len:
            p += v.sweep * (v.sweep_len - v.sweep_t) // v.sweep_len
        vol = (v.amp >> 7) + cb(v.vel) + cb(tr.vol) + cb(tr.expr) + seq_vol
        pan = tr.pan + (v.nd.pan - 64)
        if tr.mod_depth and v.lfo_t > tr.mod_delay:
            lfo = sine(v.lfo_counter >> 8) * tr.mod_depth * tr.mod_range
            if tr.mod_type == 0:
                p += (lfo << 6) >> 14
            elif tr.mod_type == 1:
                vol += (lfo * 60) >> 14
            else:
                pan += lfo >> 14
        vol = max(AMP_MIN, min(0, vol))
        gain = 10 ** (vol / 200.0)
        pan = max(0, min(127, pan))
        gl, gr = gain * math.cos(pan / 127.0 * math.pi / 2), gain * math.sin(pan / 127.0 * math.pi / 2)
        ratio = 2 ** (p / 64.0 / 12.0)
        w = v.wave
        if isinstance(w[0], str) and w[0] == 'psg':      # square: duty (k + 1) / 8
            f = 440.0 * 2 ** ((v.nd.pitch - 69) / 12.0) * ratio
            ph = (v.phase + idx * f / RATE) % 1.0
            v.phase = float(ph[-1])
            s = np.where(ph < (w[1] + 1) / 8.0, 0.6, -0.6).astype(np.float32)
        elif isinstance(w[0], str) and w[0] == 'noise':
            if NOISE is None:
                NOISE = _noise_table()
            f = 440.0 * 2 ** ((v.nd.pitch - 69) / 12.0) * ratio * 8
            ph = v.phase + idx * f / RATE
            v.phase = float(ph[-1])
            s = NOISE[(ph.astype(np.int64)) % len(NOISE)]
        else:
            samples, loop, rate = w
            L = len(samples)
            pos = v.phase + (idx - 1) * (rate * ratio / RATE)
            v.phase = float(pos[-1] + rate * ratio / RATE)
            if loop is None or loop >= L - 1:
                ok = pos < L - 1
                if not ok.all():
                    v.dead = True
                pos = pos[ok]
            else:
                over = pos >= L - 1
                if over.any():
                    pos = np.where(over, loop + (pos - (L - 1)) % (L - 1 - loop), pos)
                if v.phase >= L - 1:
                    v.phase = loop + (v.phase - (L - 1)) % (L - 1 - loop)
            ip = pos.astype(np.int64)
            fr = (pos - ip).astype(np.float32)
            s = samples[ip] * (1 - fr) + samples[np.minimum(ip + 1, L - 1)] * fr
        m = len(s)
        bl[:m] += s * gl
        br[:m] += s * gr
    out_l.append(bl)
    out_r.append(br)


def write_wav(path, l, r):
    l = np.concatenate(l) if isinstance(l, list) else l
    r = np.concatenate(r) if isinstance(r, list) else r
    nz = np.nonzero((np.abs(l) >= 1e-4) | (np.abs(r) >= 1e-4))[0]
    end = int(nz[-1]) + 1 if len(nz) else 0
    st = np.stack([l[:end], r[:end]], axis=1)
    pcm = (np.clip(st, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return end / RATE


def write_ogg(path, l, r, loop):
    """Ogg Vorbis (q4). With a loop (a, b) = the first pass through the loop body in samples, the file is the intro
    [0, a) followed by the SECOND pass [b, 2b - a), which already carries the first pass's ringing notes; looping back
    to sample a (the second pass's start) is then seamless. -> (seconds, loop start in seconds)."""
    tmp = path + '.tmp.wav'
    l = np.concatenate(l) if isinstance(l, list) else l
    r = np.concatenate(r) if isinstance(r, list) else r
    loop_start = None
    if loop:
        a, b = loop
        l = np.concatenate([l[:a], l[b:]])
        r = np.concatenate([r[:a], r[b:]])
        loop_start = a / RATE
    st = np.stack([l, r], axis=1)
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype('<i2').tobytes())
    meta = ['-metadata', 'LOOPSTART=%d' % int(round(loop_start * RATE))] if loop_start is not None else []
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', tmp, '-c:a', 'libvorbis', '-q:a', '4', *meta, path], check=True)
    os.remove(tmp)
    return len(l) / RATE, loop_start


def main():
    import json
    import ndspy.rom, ndspy.soundArchive
    args = sys.argv[1:]
    ogg = '--ogg' in args
    args = [a for a in args if a != '--ogg']
    rom_path, out = args[:2]
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    data = next(f for f in rom.files if f[:4] == b'SDAT')
    sd = ndspy.soundArchive.SDAT(data)
    os.makedirs(out, exist_ok=True)
    for name in args[2:]:
        try:
            _render_one(sd, out, name, ogg)
        except Exception as ex:          # a song whose jumps reach into another sequence's events: skipped
            print(name, 'FAILED', type(ex).__name__, ex)


def _render_one(sd, out, name, ogg):
    import json
    if True:
        if ogg:
            l, r, lp = render(sd, name, loop=True)
            secs, ls = write_ogg(os.path.join(out, name.lower() + '.ogg'), l, r, lp)
            json.dump({'loop_start': ls, 'length': secs}, open(os.path.join(out, name.lower() + '.json'), 'w'))
            print(name, '%.1f s' % secs, 'loop from %.2f s' % ls if ls is not None else 'no loop')
        else:
            l, r, _ = render(sd, name)
            secs = write_wav(os.path.join(out, name.lower() + '.wav'), l, r)
            print(name, '%.2f s' % secs)


if __name__ == '__main__':
    main()
