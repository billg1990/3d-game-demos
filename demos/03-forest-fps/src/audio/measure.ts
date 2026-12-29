/**
 * Numbers that describe a rendered sound, for people and agents who cannot listen to it.
 * Used by the preview script and the browser test, not by the game.
 */

export interface SoundMeasurement {
  seconds: number;
  /** Highest sample, dB below full scale. */
  peakDb: number;
  /** Average level over the whole file. */
  rmsDb: number;
  /** Loudest 50 ms after weighting the frequencies roughly as an ear does (ITU-R BS.1770). */
  loudDb: number;
  /** "Centre of gravity" of the spectrum in Hz: low = dull, high = bright. */
  centroidHz: number;
  /** Middle of the loudest 10 ms. */
  loudestAt: number;
  /** Seconds until the level stays 40 dB below its loudest 10 ms. */
  decaySeconds: number;
  /** Mean of all samples (should be zero). */
  offset: number;
  /** Level of the last 20 ms; below -80 dB counts as silence. */
  endDb: number;
  endsSilent: boolean;
}

const db = (value: number) => (value > 1e-7 ? 20 * Math.log10(value) : -140);

/** RMS of consecutive windows over all channels together. */
export function windowLevels(channels: readonly Float32Array[], window: number): number[] {
  const length = channels[0]?.length ?? 0;
  const levels: number[] = [];
  for (let start = 0; start < length; start += window) {
    const end = Math.min(start + window, length);
    let sum = 0;
    for (const data of channels) for (let i = start; i < end; i++) sum += data[i]! ** 2;
    levels.push(Math.sqrt(sum / ((end - start) * channels.length)));
  }
  return levels;
}

export function measure(channels: readonly Float32Array[], sampleRate: number): SoundMeasurement {
  const length = channels[0]?.length ?? 0;
  let peak = 0;
  let squares = 0;
  let sum = 0;
  for (const data of channels) {
    for (const value of data) {
      peak = Math.max(peak, Math.abs(value));
      squares += value * value;
      sum += value;
    }
  }
  const total = Math.max(length * channels.length, 1);
  const window = Math.round(sampleRate / 100);
  const levels = windowLevels(channels, window);
  const loudest = levels.reduce((best, level, i) => (level > levels[best]! ? i : best), 0);
  const threshold = (levels[loudest] ?? 0) / 100;
  let last = levels.length - 1;
  while (last > 0 && levels[last]! <= threshold) last--;
  const tail = channels.map((data) => data.subarray(Math.max(0, length - Math.round(sampleRate / 50))));
  const endDb = db(Math.max(...windowLevels(tail, Math.round(sampleRate / 50)), 0));
  const weighted = channels.map((data) => earWeighting(data, sampleRate));
  return {
    seconds: length / sampleRate,
    peakDb: db(peak),
    rmsDb: db(Math.sqrt(squares / total)),
    loudDb: db(Math.max(...windowLevels(weighted, Math.round(sampleRate / 20)), 0)),
    centroidHz: spectralCentroid(channels, sampleRate),
    loudestAt: ((loudest + 0.5) * window) / sampleRate,
    decaySeconds: ((last + 1) * window) / sampleRate,
    offset: sum / total,
    endDb,
    endsSilent: endDb < -80,
  };
}

/** K-weighting of ITU-R BS.1770: a lift above 2 kHz and a cut below 100 Hz. */
export function earWeighting(data: Float32Array, sampleRate: number): Float32Array {
  const shelf = biquad(sampleRate, 1681.97, 0.7072, 4);
  const highpass = biquad(sampleRate, 38.135, 0.5003, null);
  return filter(filter(data, shelf), highpass);
}

type Coefficients = readonly [number, number, number, number, number];

/** High shelf (`gainDb` given) or high pass (`null`), after the formulas behind BS.1770. */
function biquad(sampleRate: number, frequency: number, q: number, gainDb: number | null): Coefficients {
  const k = Math.tan((Math.PI * frequency) / sampleRate);
  const a0 = 1 + k / q + k * k;
  const a1 = (2 * (k * k - 1)) / a0;
  const a2 = (1 - k / q + k * k) / a0;
  if (gainDb === null) return [1, -2, 1, a1, a2];
  const vh = 10 ** (gainDb / 20);
  const vb = vh ** 0.4996667741545416;
  return [
    (vh + (vb * k) / q + k * k) / a0,
    (2 * (k * k - vh)) / a0,
    (vh - (vb * k) / q + k * k) / a0,
    a1,
    a2,
  ];
}

function filter(data: Float32Array, [b0, b1, b2, a1, a2]: Coefficients): Float32Array {
  const out = new Float32Array(data.length);
  let [x1, x2, y1, y2] = [0, 0, 0, 0];
  for (let i = 0; i < data.length; i++) {
    const x = data[i]!;
    const y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
    x2 = x1;
    x1 = x;
    y2 = y1;
    y1 = y;
    out[i] = y;
  }
  return out;
}

/** Power-weighted mean frequency over overlapping windows of 2048 samples. */
export function spectralCentroid(channels: readonly Float32Array[], sampleRate: number): number {
  const size = 2048;
  const power = new Float64Array(size / 2);
  const real = new Float64Array(size);
  const imaginary = new Float64Array(size);
  for (const data of channels) {
    for (let start = 0; start < data.length; start += size / 2) {
      for (let i = 0; i < size; i++) {
        const shape = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / size);
        real[i] = (data[start + i] ?? 0) * shape;
      }
      imaginary.fill(0);
      fft(real, imaginary);
      for (let k = 1; k < size / 2; k++) power[k] = power[k]! + real[k]! ** 2 + imaginary[k]! ** 2;
    }
  }
  let sum = 0;
  let weighted = 0;
  power.forEach((value, k) => {
    sum += value;
    weighted += (value * k * sampleRate) / size;
  });
  return sum > 0 ? weighted / sum : 0;
}

/** In-place radix-2 FFT; the length must be a power of two. */
export function fft(real: Float64Array, imaginary: Float64Array): void {
  const n = real.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [real[i], real[j]] = [real[j]!, real[i]!];
      [imaginary[i], imaginary[j]] = [imaginary[j]!, imaginary[i]!];
    }
  }
  for (let size = 2; size <= n; size *= 2) {
    const angle = (-2 * Math.PI) / size;
    const half = size / 2;
    for (let k = 0; k < half; k++) {
      const cos = Math.cos(angle * k);
      const sin = Math.sin(angle * k);
      for (let i = k; i < n; i += size) {
        const j = i + half;
        const re = real[j]! * cos - imaginary[j]! * sin;
        const im = real[j]! * sin + imaginary[j]! * cos;
        real[j] = real[i]! - re;
        imaginary[j] = imaginary[i]! - im;
        real[i] = real[i]! + re;
        imaginary[i] = imaginary[i]! + im;
      }
    }
  }
}
