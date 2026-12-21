import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";
import { crc32 } from "node:zlib";
import ts from "typescript";

const source = await readFile(new URL("./download-project.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext } });
const { createZipBlob, slugifyProjectName } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);

test("ZIP local records, central directory, UTF-8, CRC and exact content agree", async () => {
  const files = [
    { path: "sample/app/(marketing)/page.tsx", content: "// current editor content\nexport default () => null;" },
    { path: "sample/日本語/café.md", content: "Hello, 世界 🌍" },
    { path: "sample\\app\\globals.css", content: "" },
  ];
  const blob = createZipBlob(files);
  assert.equal(blob.type, "application/zip");
  const bytes = Buffer.from(await blob.arrayBuffer());
  const end = bytes.length - 22;
  assert.equal(bytes.readUInt32LE(end), 0x06054b50);
  assert.equal(bytes.readUInt16LE(end + 10), files.length);
  let central = bytes.readUInt32LE(end + 16);
  assert.equal(central + bytes.readUInt32LE(end + 12), end);
  for (const file of files) {
    assert.equal(bytes.readUInt32LE(central), 0x02014b50);
    assert.equal(bytes.readUInt16LE(central + 8), 0x0800);
    const local = bytes.readUInt32LE(central + 42);
    assert.equal(bytes.readUInt32LE(local), 0x04034b50);
    assert.equal(bytes.readUInt16LE(local + 6), 0x0800);
    assert.equal(bytes.readUInt16LE(local + 8), 0);
    const nameLength = bytes.readUInt16LE(local + 26);
    const name = bytes.subarray(local + 30, local + 30 + nameLength).toString("utf8");
    assert.equal(name, file.path.replaceAll("\\", "/"));
    assert.equal(bytes.subarray(central + 46, central + 46 + nameLength).toString("utf8"), name);
    const data = Buffer.from(file.content);
    const start = local + 30 + nameLength;
    assert.deepEqual(bytes.subarray(start, start + data.length), data);
    assert.equal(bytes.readUInt32LE(local + 14), crc32(data));
    assert.equal(bytes.readUInt32LE(central + 16), crc32(data));
    assert.equal(bytes.readUInt32LE(central + 24), data.length);
    central += 46 + nameLength;
  }
  assert.equal(central, end);
});

test("empty ZIP has valid end record", async () => {
  assert.equal((await createZipBlob([]).arrayBuffer()).byteLength, 22);
});

test("unsafe paths, secret filenames, artifacts, duplicates and overflow are rejected", () => {
  for (const path of ["../secret", "/absolute", "C:\\absolute", "a/../b", "a//b", "a/./b", "a\0b",
    "a/.env", "a/.env.local", "a/private.key", "a/cert.pem", "a/.git/config", "a/node_modules/x", "a/.next/cache", "a/dist/x", "a/build/x"]) {
    assert.throws(() => createZipBlob([{ path, content: "private" }]), undefined, path);
  }
  assert.throws(() => createZipBlob([{ path: "a/b", content: "" }, { path: "a\\b", content: "" }]));
  assert.throws(() => createZipBlob([{ path: "x".repeat(65536), content: "" }]));
  assert.throws(() => createZipBlob(Array(65536).fill({ path: "x", content: "" })));
});

test("download names are safe and have a fallback", () => {
  assert.equal(slugifyProjectName("  Café / Project! "), "caf-project");
  assert.equal(slugifyProjectName("日本語"), "site-studio-project");
  assert.equal(slugifyProjectName("../../"), "site-studio-project");
});
