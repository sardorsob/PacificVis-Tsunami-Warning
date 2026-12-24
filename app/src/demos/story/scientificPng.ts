const signature = [137, 80, 78, 71, 13, 10, 26, 10];

function paeth(left: number, up: number, diagonal: number) {
  const prediction = left + up - diagonal;
  const a = Math.abs(prediction - left);
  const b = Math.abs(prediction - up);
  const c = Math.abs(prediction - diagonal);
  return a <= b && a <= c ? left : b <= c ? up : diagonal;
}

// The loopback route pins the whole PNG. Read the samples, not browser-rendered
// colors: color management and canvas privacy features can change their values.
export async function decodeScientificPng(encoded: ArrayBuffer, width: number, height: number,
    channels: 1 | 3, signal?: AbortSignal): Promise<Uint8Array> {
  signal?.throwIfAborted();
  const bytes = new Uint8Array(encoded);
  const view = new DataView(encoded);
  const typeAt = (offset: number) => String.fromCharCode(...bytes.subarray(offset + 4, offset + 8));
  if (bytes.length < 45 || !signature.every((byte, i) => bytes[i] === byte)
      || view.getUint32(8) !== 13 || typeAt(8) !== "IHDR")
    throw new Error("Invalid simulation PNG header");
  if (!width || !height || view.getUint32(16) !== width || view.getUint32(20) !== height)
    throw new Error("Invalid simulation dimensions");
  if (bytes[24] !== 8 || bytes[25] !== (channels === 1 ? 0 : 2)
      || bytes[26] !== 0 || bytes[27] !== 0 || bytes[28] !== 0)
    throw new Error("Unsupported simulation PNG format");

  const parts: Uint8Array<ArrayBuffer>[] = [];
  let idatClosed = false, ended = false;
  for (let offset = 33; offset + 12 <= bytes.length;) {
    const length = view.getUint32(offset);
    const type = typeAt(offset);
    const end = offset + 8 + length;
    if (end + 4 > bytes.length) throw new Error("Truncated simulation PNG chunk");
    if (type === "IEND") {
      ended = length === 0 && end + 4 === bytes.length;
      break;
    }
    if (type === "IDAT") {
      if (idatClosed) throw new Error("Invalid simulation PNG chunk order");
      parts.push(bytes.subarray(offset + 8, end));
    } else {
      if ((bytes[offset + 4] & 32) === 0 || type === "tRNS"
          || type === "acTL" || type === "fcTL" || type === "fdAT")
        throw new Error("Unsupported simulation PNG chunk");
      idatClosed ||= parts.length > 0;
    }
    offset = end + 4;
  }
  if (!ended || !parts.length) throw new Error("Incomplete simulation PNG");

  const stride = width * channels, rowLength = stride + 1;
  const filtered = new Uint8Array(rowLength * height);
  const reader = new Blob(parts).stream().pipeThrough(new DecompressionStream("deflate")).getReader();
  const abort = () => { void reader.cancel(signal?.reason).catch(() => {}); };
  signal?.addEventListener("abort", abort, { once: true });
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      signal?.throwIfAborted();
      if (done) break;
      if (size + value.length > filtered.length) throw new Error("Invalid simulation PNG data length");
      filtered.set(value, size);
      size += value.length;
    }
  } finally {
    signal?.removeEventListener("abort", abort);
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
  if (size !== filtered.length) throw new Error("Invalid simulation PNG data length");
  signal?.throwIfAborted();

  const samples = new Uint8Array(stride * height);
  for (let y = 0; y < height; y++) {
    const row = y * rowLength, start = y * stride;
    const filter = filtered[row];
    if (filter === 0) {
      samples.set(filtered.subarray(row + 1, row + rowLength), start);
      continue;
    }
    if (filter > 4) throw new Error("Invalid simulation PNG filter");
    for (let x = 0; x < stride; x++) {
      const i = start + x;
      const left = x >= channels ? samples[i - channels] : 0;
      const up = y ? samples[i - stride] : 0;
      const diagonal = y && x >= channels ? samples[i - stride - channels] : 0;
      const predictor = filter === 1 ? left : filter === 2 ? up
        : filter === 3 ? (left + up) >>> 1 : paeth(left, up, diagonal);
      samples[i] = filtered[row + 1 + x] + predictor;
    }
  }
  return samples;
}
