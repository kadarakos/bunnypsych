<script lang="ts">
  import { untrack } from "svelte";
  import type { CalendarInfo } from "../core/calendar";
  import { CalendarSettings, type CalendarLayer, type VaultData } from "../core/models";
  import { loadGoogleSignIn } from "../platform/google";
  import { GOOGLE_CLIENT_ID, session } from "../session.svelte";
  import LayerForm from "./LayerForm.svelte";

  let { data }: { data: VaultData } = $props();
  const settings = $derived(data.settings.calendar);

  let available = $state.raw<{ provider: CalendarLayer["provider"]; calendars: CalendarInfo[] } | null>(null);
  let chosen = $state("");
  const selected = $derived(available?.calendars.find((item) => item.id === chosen));
  let defaults = $state(untrack(() => ({ ...settings })));

  $effect(() => {
    if (GOOGLE_CLIENT_ID) loadGoogleSignIn().catch(() => undefined);
  });

  const choose = (provider: CalendarLayer["provider"]) =>
    session.attempt(async () => {
      const calendars = await session.calendar(provider).listCalendars();
      available = { provider, calendars };
      chosen = calendars[0]?.id ?? "";
    });

  function saveDefaults(event: SubmitEvent) {
    event.preventDefault();
    return session.attempt(async () => {
      await session.update("settings_updated", (draft) => {
        const { layers } = draft.settings.calendar;
        draft.settings.calendar = CalendarSettings.parse({ ...$state.snapshot(defaults), layers });
      });
      return "Calendar settings saved.";
    });
  }
</script>

<section class="panel stack">
  <h2>Add a calendar</h2>
  <p class="muted">BunnyPsych can only read your calendar. Google may ask you to sign in again after about an hour.</p>
  {#if !GOOGLE_CLIENT_ID}
    <p class="notice">Google login is not set up for this site yet. The demo calendar has made-up sessions to try.</p>
  {/if}
  <div class="row">
    <button class="primary" onclick={() => choose("google")} disabled={session.busy || !GOOGLE_CLIENT_ID}>
      Connect Google Calendar
    </button>
    <button onclick={() => choose("mock")} disabled={session.busy}>Use demo calendar</button>
    {#if session.googleToken}
      <button onclick={() => session.disconnectGoogle()}>Disconnect Google</button>
    {/if}
  </div>
  {#if available}
    <label>
      Calendar
      <select bind:value={chosen}>
        {#each available.calendars as item (item.id)}<option value={item.id}>{item.label}</option>{/each}
      </select>
    </label>
    {#if selected}
      {#key selected.id}
        <LayerForm
          layer={{
            provider: available.provider,
            calendar_id: selected.id,
            label: selected.label,
            timezone: selected.timezone,
            patterns: [],
          }}
          ondone={() => (available = null)}
        />
      {/key}
    {/if}
  {/if}
</section>

{#each settings.layers as layer (layer.id)}
  <details>
    <summary>{layer.label}{layer.provider === "mock" ? " · demo" : ""}</summary>
    <LayerForm {layer} />
  </details>
{/each}

<form class="panel stack" onsubmit={saveDefaults}>
  <h2>Sync defaults</h2>
  <div class="columns">
    <label>Timezone <input bind:value={defaults.timezone} required /></label>
    <label>Ignore titles matching (regex) <input bind:value={defaults.ignore_titles} placeholder="^(block|lunch)$" /></label>
    <label>Look back (days) <input type="number" min="1" max="730" bind:value={defaults.lookback_days} required /></label>
    <label>Look ahead (days) <input type="number" min="0" max="365" bind:value={defaults.lookahead_days} required /></label>
  </div>
  <label class="check"><input type="checkbox" bind:checked={defaults.ignore_all_day} /> Ignore all-day events</label>
  <div><button class="primary" disabled={session.busy}>Save sync defaults</button></div>
</form>
