<script lang="ts">
  import { untrack } from "svelte";
  import { CalendarLayer } from "../core/models";
  import { matchTitle, normalizeTitle } from "../core/patterns";
  import { session } from "../session.svelte";
  import { toLines } from "./format";

  interface Props {
    layer: Omit<CalendarLayer, "id" | "enabled"> & { id?: string };
    ondone?: () => void;
  }
  let { layer, ondone }: Props = $props();

  let form = $state(
    untrack(() => ({ label: layer.label, timezone: layer.timezone, patterns: layer.patterns.join("\n") })),
  );
  let sample = $state("Session with Anna.");
  let confirming = $state(false);

  const result = $derived.by(() => {
    const patterns = toLines(form.patterns);
    try {
      const nickname = patterns.length ? matchTitle(patterns, sample)?.nickname : normalizeTitle(sample);
      return nickname ? `Client nickname: ${nickname}` : "This title would be skipped.";
    } catch (error) {
      return (error as Error).message;
    }
  });

  function save(event: SubmitEvent) {
    event.preventDefault();
    return session.attempt(async () => {
      const value = CalendarLayer.parse({ ...$state.snapshot(layer), ...form, patterns: toLines(form.patterns) });
      await session.update(
        "calendar_saved",
        ({ settings: { calendar } }) => {
          const index = calendar.layers.findIndex((item) => item.id === value.id);
          calendar.layers.splice(index < 0 ? calendar.layers.length : index, 1, value);
        },
        () => value.label,
      );
      ondone?.();
      return `${value.label} saved. You can fetch its sessions under Sync.`;
    });
  }

  const remove = () =>
    session.attempt(async () => {
      await session.update(
        "calendar_removed",
        ({ settings: { calendar } }) => {
          calendar.layers = calendar.layers.filter((item) => item.id !== layer.id);
        },
        () => layer.label,
      );
      return `${layer.label} removed. Sessions already imported are kept.`;
    });
</script>

<form class="stack" onsubmit={save}>
  <div class="columns">
    <label>Label <input bind:value={form.label} required /></label>
    <label>Timezone <input bind:value={form.timezone} placeholder="Sync default" /></label>
  </div>
  <label>
    Title patterns, one per line
    <textarea bind:value={form.patterns} placeholder="Session with (nickname)."></textarea>
  </label>
  <p class="muted">
    Write (nickname) where the client's name goes. Only titles that match are treated as sessions. Leave this empty to
    use every event.
  </p>
  <label>Try a title <input bind:value={sample} /></label>
  <p class="muted" aria-live="polite">{result}</p>
  <div class="row">
    <button class="primary" disabled={session.busy}>{layer.id ? "Save calendar" : "Add calendar"}</button>
    {#if layer.id && !confirming}
      <button type="button" onclick={() => (confirming = true)}>Remove</button>
    {:else if layer.id}
      <button type="button" onclick={remove} disabled={session.busy}>Yes, remove this calendar</button>
      <button type="button" onclick={() => (confirming = false)}>Keep it</button>
    {/if}
  </div>
</form>
