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
Usage: python3 tools/sdat_render.py <rom.nds> <out_dir> NAME [NAME ...]   (sequence names, e.g. SEQ_SE_DP_DOOR_OPEN)
"""
import math, os, struct, sys, wave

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
    return s, (loop if w.isLooped else None), w.sampleRate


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


def render(sd, name, seconds_max=20.0):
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
    while updates * UPDATE < seconds_max:
        counter += tempo
        while counter >= 240:
            counter -= 240
            for tr in list(tracks):
                step_track(tr, events, index, tracks, voices, bank, swars, cache, var, lambda v: None)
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
        updates += 1
        if all(t.ended for t in tracks) and not voices:
            break
    return out_l, out_r


def step_track(tr, events, index, tracks, voices, bank, swars, cache, var, _):
    tr.__dict__.setdefault('tempo_set', None)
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
        elif k == 'JumpSequenceEvent':
            tr.pc = index[id(e.destination)]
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


def mix(voices, n, out_l, out_r, seq_vol):
    if n <= 0:
        return
    bl = [0.0] * n
    br = [0.0] * n
    for v in voices:
        tr = v.track
        # pitch in 1/64 semitones
        p = (v.key - v.nd.pitch) * 64 + (tr.bend * tr.bend_range) // 2
        if v.sweep and v.sweep_t < v.sweep_len:
            p += v.sweep * (v.sweep_len - v.sweep_t) // v.sweep_len
        vol = (v.amp >> 7) + cb(v.vel) + cb(tr.vol) + cb(tr.expr) + seq_vol
        pan = tr.pan + (v.nd.pan - 64)
        if tr.mod_depth and v.lfo_t >= tr.mod_delay:
            lfo = math.sin((v.lfo_t - tr.mod_delay) * tr.mod_speed * 2 * math.pi / 256.0 / 1.0) * tr.mod_depth * tr.mod_range / 128.0
            if tr.mod_type == 0:
                p += int(lfo * 64 / 4)
            elif tr.mod_type == 1:
                vol += int(lfo * 6)
            else:
                pan += int(lfo)
        vol = max(AMP_MIN, min(0, vol))
        gain = 10 ** (vol / 200.0)
        pan = max(0, min(127, pan))
        gl, gr = gain * math.cos(pan / 127.0 * math.pi / 2), gain * math.sin(pan / 127.0 * math.pi / 2)
        ratio = 2 ** (p / 64.0 / 12.0)
        w = v.wave
        if w[0] == 'psg':                       # square: duty (k + 1) / 8, one cycle = 8 steps; key = rate's base
            f = 440.0 * 2 ** ((v.nd.pitch - 69) / 12.0) * ratio
            duty = (w[1] + 1) / 8.0
            for i in range(n):
                v.phase = (v.phase + f / RATE) % 1.0
                s = 0.6 if v.phase < duty else -0.6
                bl[i] += s * gl
                br[i] += s * gr
        elif w[0] == 'noise':
            f = 440.0 * 2 ** ((v.nd.pitch - 69) / 12.0) * ratio * 8
            for i in range(n):
                v.phase += f / RATE
                while v.phase >= 1.0:
                    v.phase -= 1.0
                    bit = v.lfsr & 1
                    v.lfsr >>= 1
                    if bit:
                        v.lfsr ^= 0x6000
                s = 0.6 if v.lfsr & 1 else -0.6
                bl[i] += s * gl
                br[i] += s * gr
        else:
            samples, loop, rate = w
            step = rate * ratio / RATE
            L = len(samples)
            for i in range(n):
                ip = int(v.phase)
                if ip >= L - 1:
                    if loop is None or loop >= L - 1:
                        v.dead = True
                        break
                    v.phase = loop + (v.phase - (L - 1)) % max(1, (L - 1 - loop))
                    ip = int(v.phase)
                fr = v.phase - ip
                s = samples[ip] * (1 - fr) + samples[min(ip + 1, L - 1)] * fr
                bl[i] += s * gl
                br[i] += s * gr
                v.phase += step
    out_l.extend(bl)
    out_r.extend(br)


def write_wav(path, l, r):
    # trim trailing silence
    end = len(l)
    while end > 0 and abs(l[end - 1]) < 1e-4 and abs(r[end - 1]) < 1e-4:
        end -= 1
    with wave.open(path, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        frames = bytearray()
        for i in range(end):
            frames += struct.pack('<hh', int(max(-1, min(1, l[i])) * 32767), int(max(-1, min(1, r[i])) * 32767))
        w.writeframes(bytes(frames))
    return end / RATE


def main():
    import ndspy.rom, ndspy.soundArchive
    rom_path, out = sys.argv[1:3]
    rom = ndspy.rom.NintendoDSRom.fromFile(rom_path)
    data = next(f for f in rom.files if f[:4] == b'SDAT')
    sd = ndspy.soundArchive.SDAT(data)
    os.makedirs(out, exist_ok=True)
    for name in sys.argv[3:]:
        l, r = render(sd, name)
        secs = write_wav(os.path.join(out, name.lower() + '.wav'), l, r)
        print(name, '%.2f s' % secs)


if __name__ == '__main__':
    main()
