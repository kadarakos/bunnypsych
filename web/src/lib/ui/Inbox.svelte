<script lang="ts">
  import { ignoreAppointment, linkAppointment, matchingClients, rematch, unresolvedAppointments } from "../core/matching";
  import { Client, type Appointment, type VaultData } from "../core/models";
  import { normalizeName } from "../core/patterns";
  import { session } from "../session.svelte";
  import { plural, sessionTime } from "./format";

  let { data }: { data: VaultData } = $props();
  const unresolved = $derived(unresolvedAppointments(data.appointments));
  // One card per nickname, because its sessions almost always belong to the same person.
  const groups = $derived(
    [...Map.groupBy(unresolved, (item) => normalizeName(item.nickname))].map(([key, items]) => {
      const nickname = items[0]!.nickname;
      const matches = matchingClients(nickname, data.clients);
      return { key, items, nickname, matches, candidates: matches.length ? matches : active };
    }),
  );
  const active = $derived(
    data.clients.filter((item) => !item.archived).sort((a, b) => a.display_name.localeCompare(b.display_name)),
  );

  let choices = $state<Record<string, string>>({});
  let excluded = $state<string[]>([]);

  /** Apply a change to the ticked sessions of one nickname. */
  function resolve(items: Appointment[], change: (draft: VaultData, targets: Appointment[]) => string) {
    return session.attempt(() => {
      const ids = new Set(items.filter((item) => !excluded.includes(item.id)).map((item) => item.id));
      if (!ids.size) throw new Error("Tick at least one session.");
      return session.update(
        "appointments_resolved",
        (draft) =>
          change(
            draft,
            draft.appointments.filter((item) => ids.has(item.id)),
          ),
        (message) => message,
      );
    });
  }

  const link = (items: Appointment[], clientId: string) =>
    resolve(items, (draft, targets) => {
      const client = draft.clients.find((item) => item.id === clientId);
      if (!client) throw new Error("Choose a client first.");
      targets.forEach((item) => linkAppointment(item, client));
      return `${plural(targets.length, "session")} linked to ${client.display_name}.`;
    });

  const createClient = (items: Appointment[]) =>
    resolve(items, (draft, targets) => {
      const { default_item_kind } = draft.settings.billing;
      const client = Client.parse({ display_name: items[0]!.nickname, default_item_kind });
      draft.clients.push(client);
      targets.forEach((item) => linkAppointment(item, client));
      return `Client ${client.display_name} created. Add their billing address under Clients before invoicing.`;
    });

  const ignore = (items: Appointment[]) =>
    resolve(items, (_, targets) => {
      targets.forEach(ignoreAppointment);
      return `${plural(targets.length, "session")} ignored.`;
    });

  const rerun = () =>
    session.attempt(async () => {
      const changed = await session.update("matching_rerun", (draft) => rematch(draft.appointments, draft.clients));
      return changed ? `${plural(changed, "session")} updated.` : "Matching made no changes.";
    });
</script>

<h1>Inbox</h1>
{#if !unresolved.length}
  <p class="notice ok">Nothing to resolve.</p>
{:else}
  <div class="row">
    <p class="muted">{plural(unresolved.length, "session")} without a clear client.</p>
    <button onclick={rerun} disabled={session.busy}>Match again</button>
  </div>
{/if}

{#each groups as { key, items, nickname, matches, candidates } (key)}
  <section class="panel stack" aria-label={nickname}>
    <h3>{nickname}</h3>
    {#if matches.length > 1}
      <p class="muted">Several clients share this name. Choose who each session belongs to.</p>
    {/if}
    <div>
      {#each items as item (item.id)}
        <label class="check">
          <input
            type="checkbox"
            checked={!excluded.includes(item.id)}
            onchange={() =>
              (excluded = excluded.includes(item.id)
                ? excluded.filter((id) => id !== item.id)
                : [...excluded, item.id])}
          />
          {sessionTime(item.start)} <span class="muted">{item.raw_title}</span>
        </label>
      {/each}
    </div>
    {#if candidates.length}
      <div class="columns">
        <select bind:value={choices[key]} aria-label="Client for {nickname}">
          <option value={undefined}>Choose a client…</option>
          {#each candidates as client (client.id)}
            <option value={client.id}>{client.display_name}{client.email ? ` (${client.email})` : ""}</option>
          {/each}
        </select>
        <button class="primary" onclick={() => link(items, choices[key] ?? "")} disabled={session.busy || !choices[key]}>
          Link to client
        </button>
      </div>
    {/if}
    <div class="row">
      {#if !matches.length}
        <button onclick={() => createClient(items)} disabled={session.busy}>Create as new client</button>
      {/if}
      <button onclick={() => ignore(items)} disabled={session.busy}>Ignore</button>
    </div>
  </section>
{/each}
