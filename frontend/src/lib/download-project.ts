type DownloadFile = {
  path: string;
  content: string;
};

const encoder = new TextEncoder();

function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) {
    crc ^= bytes[i];
    for (let j = 0; j < 8; j += 1) {
      crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
  }
  return (crc ^ 0xffffffff) >>> 0;
}

function dosDateTime(date = new Date()): { time: number; date: number } {
  const year = Math.min(2107, Math.max(1980, date.getFullYear()));
  return {
    time:
      (date.getHours() << 11) |
      (date.getMinutes() << 5) |
      Math.floor(date.getSeconds() / 2),
    date: ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate(),
  };
}

function writeUint16(value: number): number[] {
  return [value & 0xff, (value >>> 8) & 0xff];
}

function writeUint32(value: number): number[] {
  return [
    value & 0xff,
    (value >>> 8) & 0xff,
    (value >>> 16) & 0xff,
    (value >>> 24) & 0xff,
  ];
}

function concat(chunks: Uint8Array[]): Uint8Array<ArrayBuffer> {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0);
  const out = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

export function createZipBlob(files: DownloadFile[]): Blob {
  if (files.length > 65535) throw new Error("Snapshot exceeds ZIP32 file count.");
  const localParts: Uint8Array[] = [];
  const centralParts: Uint8Array[] = [];
  const paths = new Set<string>();
  let offset = 0;
  const { time, date } = dosDateTime();

  for (const file of files) {
    const path = file.path.replace(/\\/g, "/");
    if (/^(\/|[a-z]:)/i.test(path) || path.split("/").some((part) => !part || part === "." || part === "..") || path.includes("\0")) {
      throw new Error("Export paths must be relative project files.");
    }
    if (path.split("/").some((part) => /^(?:\.env(?:\..*)?|\.git|node_modules|\.next|dist|build|.*\.(?:pem|key|p12|pfx))$/i.test(part))) {
      throw new Error("Secrets and build artifacts cannot be exported.");
    }
    const name = encoder.encode(path);
    const data = encoder.encode(file.content);
    if (paths.has(path) || name.length > 65535) throw new Error("Invalid or duplicate export filename.");
    paths.add(path);
    if (offset + 30 + name.length + data.length > 0xffffffff) throw new Error("Snapshot exceeds ZIP32 size.");
    const crc = crc32(data);

    const localHeader = new Uint8Array([
      ...writeUint32(0x04034b50),
      ...writeUint16(20),
      ...writeUint16(0x0800),
      ...writeUint16(0),
      ...writeUint16(time),
      ...writeUint16(date),
      ...writeUint32(crc),
      ...writeUint32(data.length),
      ...writeUint32(data.length),
      ...writeUint16(name.length),
      ...writeUint16(0),
    ]);

    localParts.push(localHeader, name, data);

    const centralHeader = new Uint8Array([
      ...writeUint32(0x02014b50),
      ...writeUint16(20),
      ...writeUint16(20),
      ...writeUint16(0x0800),
      ...writeUint16(0),
      ...writeUint16(time),
      ...writeUint16(date),
      ...writeUint32(crc),
      ...writeUint32(data.length),
      ...writeUint32(data.length),
      ...writeUint16(name.length),
      ...writeUint16(0),
      ...writeUint16(0),
      ...writeUint16(0),
      ...writeUint16(0),
      ...writeUint32(0),
      ...writeUint32(offset),
    ]);
    centralParts.push(centralHeader, name);

    offset += localHeader.length + name.length + data.length;
  }

  const centralDirectory = concat(centralParts);
  const end = new Uint8Array([
    ...writeUint32(0x06054b50),
    ...writeUint16(0),
    ...writeUint16(0),
    ...writeUint16(files.length),
    ...writeUint16(files.length),
    ...writeUint32(centralDirectory.length),
    ...writeUint32(offset),
    ...writeUint16(0),
  ]);

  return new Blob([concat(localParts), centralDirectory, end], {
    type: "application/zip",
  });
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Give the browser time to consume the download before releasing its URL.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function slugifyProjectName(name: string): string {
  const slug = name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return slug || "site-studio-project";
}
