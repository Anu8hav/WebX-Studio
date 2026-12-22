<script setup>
import { onMounted, ref } from "vue";
const notes = ref([]), title = ref(""), content = ref(""), editing = ref(null), message = ref(""), busy = ref(false);
const contrast = ref(false), largeText = ref(false);
async function request(path, method = "GET", body) {
  const response = await fetch("/api/v1/notes" + path, {
    method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined,
  });
  if (!response.ok) throw new Error(response.status === 422 ? "Enter a title (1–120 characters) and content up to 4,000 characters." : "Request failed. Try again.");
  return response.json();
}
async function load() { notes.value = await request(""); }
async function act(work) {
  if (busy.value) return;
  busy.value = true; message.value = "";
  try { await work(); } catch (error) { message.value = error.message; } finally { busy.value = false; }
}
function clear() { title.value = ""; content.value = ""; editing.value = null; }
function save() { void act(async () => {
  await request(editing.value ? "/" + editing.value : "", editing.value ? "PUT" : "POST", { title: title.value.trim(), content: content.value });
  clear(); await load(); message.value = "Note saved.";
}); }
function edit(note) { title.value = note.title; content.value = note.content; editing.value = note.id; }
function remove(note) {
  if (!window.confirm("Delete this demo note?")) return;
  void act(async () => { await request("/" + note.id, "DELETE"); if (editing.value === note.id) clear(); await load(); message.value = "Note deleted."; });
}
onMounted(() => act(load));
</script>

<template>
  <div class="quicknotes" :class="{ contrast, large: largeText }">
    <a class="skip" href="#main-content">Skip to main content</a>
    <header><p class="label">WEBX STUDIO / DEMO MODE</p><h1>QuickNotes</h1>
      <p>Deterministic Vue + FastAPI fixture. No AI inference. Notes save through the running application API.</p>
      <details><summary>Accessibility controls</summary>
        <button :aria-pressed="contrast" @click="contrast = !contrast">High contrast</button>
        <button :aria-pressed="largeText" @click="largeText = !largeText">Larger text</button>
      </details>
    </header>
    <main id="main-content">
      <section class="editor" aria-labelledby="editor-title"><h2 id="editor-title">{{ editing ? "Edit note" : "A place for your next thought" }}</h2>
        <form @submit.prevent="save">
          <label for="note-title">Title</label><input id="note-title" v-model="title" required maxlength="120" placeholder="What’s on your mind?">
          <label for="note-content">Note</label><textarea id="note-content" v-model="content" maxlength="4000" rows="6" placeholder="Write something worth keeping."></textarea>
          <button :disabled="busy" type="submit">{{ editing ? "Save changes" : "Add note" }}</button>
          <button v-if="editing" type="button" @click="clear">Cancel edit</button>
        </form><p role="status" aria-live="polite">{{ message }}</p>
      </section>
      <section aria-label="Saved notes"><h2>Your notes <span>{{ notes.length }}</span></h2>
        <p v-if="!notes.length">No notes yet. Add one above.</p>
        <article v-for="note in notes" :key="note.id"><h3>{{ note.title }}</h3><p class="note-content">{{ note.content }}</p>
          <button :disabled="busy" @click="edit(note)">Edit</button>
          <button :disabled="busy" @click="remove(note)">Delete</button>
        </article>
      </section>
    </main>
    <footer>Fixture demonstration · PostgreSQL-ready source. This Daytona preview uses isolated SQLite, not the platform database.</footer>
  </div>
</template>

<style>
* { box-sizing: border-box; } body { margin: 0; font-family: system-ui, sans-serif; color: #29281f; background: #f7f3e8; }
.quicknotes { min-height: 100vh; padding: 36px max(20px, calc((100vw - 1040px) / 2)); } .label { font-size: 12px; letter-spacing: .13em; font-weight: 700; }
h1 { font-size: 48px; letter-spacing: -.04em; margin: 12px 0; } header > p { max-width: 660px; line-height: 1.7; } main { display: grid; grid-template-columns: 1fr 1fr; gap: 32px; margin: 32px 0; }
h2 { font-size: 22px; } h2 span { font-size: 16px; } form { display: grid; gap: 10px; } input, textarea { width: 100%; padding: 13px; border: 1px solid #77765e; border-radius: 6px; font: inherit; background: #fffdf7; color: inherit; }
label { font-weight: 600; } button { background: #30493a; color: white; border: 1px solid #30493a; padding: 10px 16px; border-radius: 5px; font: inherit; cursor: pointer; margin: 6px 8px 6px 0; }
button:disabled { opacity: .55; cursor: wait; } article { background: #fffdf7; border: 1px solid #c9c5b3; padding: 18px; border-radius: 6px; margin-bottom: 14px; } h3 { margin: 0 0 10px; } .note-content { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.6; }
footer { border-top: 1px solid #bdb9a8; padding-top: 18px; font-size: 13px; line-height: 1.6; } :focus-visible { outline: 3px solid #986013; outline-offset: 3px; } .skip { position: absolute; left: -9999px; } .skip:focus { left: 20px; background: white; padding: 10px; }
.contrast { background: #000; color: white; } .contrast article, .contrast input, .contrast textarea { background: #111; color: white; } .large { font-size: 120%; }
@media(max-width: 700px) { main { grid-template-columns: 1fr; } h1 { font-size: 38px; } } @media(prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
</style>
