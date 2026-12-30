<script lang="ts">
  import { untrack } from "svelte";
  import { ingestAppointments, previewEvents, type SyncPreview } from "../core/calendar";
  import { addDays, today } from "../core/dates";
  import type { VaultData } from "../core/models";
  import { loadGoogleSignIn } from "../platform/google";
  import { session } from "../session.svelte";
  import { plural, sessionTime } from "./format";
  import Metric from "./Metric.svelte";

  const BACKUP_REMINDER_DAYS = 14;

  let { data }: { data: VaultData } = $props();
  const settings = $derived(data.settings.calendar);

  let layerId = $state(untrack(() => settings.layers[0]?.id ?? ""));
  let start = $state(untrack(() => addDays(today(), -settings.lookback_days)));
  let end = $state(untrack(() => addDays(today(), settings.lookahead_days)));
  let preview = $state.raw<SyncPreview | null>(null);
  let selected = $state<string[]>([]);

  const layer = $derived(settings.layers.find((item) => item.id === layerId));
  const stored = $derived(new Map(data.appointments.map((item) => [item.event_id, item])));
  const backupDue = $derived(
    data.clients.length > 0 && (session.lastBackup ?? "") < addDays(today(), -BACKUP_REMINDER_DAYS),
  );

  $effect(() => {
    if (layer?.provider === "google") loadGoogleSignIn().catch(() => undefined);
  });

  const invoiced = (eventId: string) => Boolean(stored.get(eventId)?.invoice_id);

  const fetchEvents = () =>
    session.attempt(async () => {
      if (!layer) return;
      if (start > end) throw new Error("The start date must be on or before the end date.");
      const timezone = layer.timezone || settings.timezone;
      const events = await session.calendar(layer.provider).fetchEvents(layer.calendar_id, start, end, timezone);
      preview = previewEvents(events, layer, settings);
      selected = preview.appointments
        .filter((item) => item.status !== "ignored" && !invoiced(item.event_id))
        .map((item) => item.event_id);
    });

  const importSelected = () =>
    session.attempt(async () => {
      const chosen = preview!.appointments.filter((item) => selected.includes(item.event_id));
      const { added, updated } = await session.update(
        "calendar_ingested",
        (draft) => ingestAppointments(draft, chosen),
        (summary) => `${summary.added} added, ${summary.updated} updated`,
      );
      preview = null;
      return `${plural(added, "session")} added, ${updated} updated.`;
    });
</script>

<h1>Sync calendar</h1>
{#if backupDue}
  <div class="notice row">
    <span>Your vault exists only in this browser. Clearing browser data deletes it, so keep a backup.</span>
    <button onclick={() => session.attempt(() => session.backup())}>Download backup</button>
  </div>
{/if}

{#if !settings.layers.length}
  <p class="notice">No calendar yet. Add one under Settings → Calendar.</p>
{:else}
  <form
    class="panel stack"
    onsubmit={(event) => {
      event.preventDefault();
      void fetchEvents();
    }}
  >
    <div class="columns">
      <label>
        Calendar
        <select bind:value={layerId} onchange={() => (preview = null)}>
          {#each settings.layers as item (item.id)}<option value={item.id}>{item.label}</option>{/each}
        </select>
      </label>
      <label>From <input type="date" bind:value={start} onchange={() => (preview = null)} required /></label>
      <label>To <input type="date" bind:value={end} onchange={() => (preview = null)} required /></label>
    </div>
    <button class="primary" disabled={session.busy}>{session.busy ? "Working…" : "Fetch sessions"}</button>
  </form>
{/if}

{#if preview}
  <div class="columns">
    <Metric label="Events found" value={preview.fetched} />
    <Metric label="Sessions" value={preview.appointments.length} />
    <Metric label="Skipped" value={preview.skipped} />
  </div>
  {#if preview.appointments.length}
    <div class="scroll">
      <table>
        <thead><tr><th>Import</th><th>When</th><th>Nickname</th><th>Calendar title</th><th>Status</th></tr></thead>
        <tbody>
          {#each preview.appointments as item (item.event_id)}
            <tr>
              <td>
                <input
                  type="checkbox"
                  aria-label="Import {item.raw_title}, {sessionTime(item.start)}"
                  value={item.event_id}
                  bind:group={selected}
                  disabled={item.status === "ignored" || invoiced(item.event_id)}
                />
              </td>
              <td>{sessionTime(item.start)}</td>
              <td><strong>{item.nickname}</strong></td>
              <td>{item.raw_title}</td>
              <td class="muted">
                {#if item.status === "ignored"}ignored
                {:else if invoiced(item.event_id)}invoiced
                {:else if stored.has(item.event_id)}imported before
                {:else}new{/if}
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <button class="primary" onclick={importSelected} disabled={session.busy || !selected.length}>
      Import {plural(selected.length, "session")}
    </button>
  {:else}
    <p class="notice">No events matched this calendar's title patterns. Check them under Settings → Calendar.</p>
  {/if}
{/if}
