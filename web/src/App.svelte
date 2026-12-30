<script lang="ts">
  import { unbilledAppointments } from "./lib/core/invoicing";
  import { unresolvedAppointments } from "./lib/core/matching";
  import { session } from "./lib/session.svelte";
  import Clients from "./lib/ui/Clients.svelte";
  import Inbox from "./lib/ui/Inbox.svelte";
  import Invoices from "./lib/ui/Invoices.svelte";
  import Settings from "./lib/ui/Settings.svelte";
  import Sync from "./lib/ui/Sync.svelte";
  import Unlock from "./lib/ui/Unlock.svelte";

  const IDLE_LOCK_MS = 15 * 60_000;
  const PAGES = { Sync, Inbox, Invoices, Clients, Settings };
  let page = $state<keyof typeof PAGES>("Sync");
  let lastActive = Date.now();

  const Page = $derived(PAGES[page]);
  const unresolved = $derived(session.data ? unresolvedAppointments(session.data.appointments).length : 0);
  const unbilled = $derived(session.data ? unbilledAppointments(session.data).length : 0);

  // Checking the clock also works after the computer was asleep, unlike one long timer.
  $effect(() => {
    if (!session.data) return;
    lastActive = Date.now();
    const timer = setInterval(() => {
      if (Date.now() - lastActive > IDLE_LOCK_MS && !session.busy) session.lock();
    }, 10_000);
    return () => clearInterval(timer);
  });

  const active = () => (lastActive = Date.now());

  function open(name: string) {
    page = name as keyof typeof PAGES;
    session.message = null;
  }
</script>

<svelte:window onpointerdown={active} onkeydown={active} />

{#if !session.data}
  <Unlock />
{:else}
  <div class="shell">
    <aside class="sidebar">
      <h2>🐰 BunnyPsych</h2>
      <nav aria-label="Pages">
        {#each Object.keys(PAGES) as name (name)}
          <button aria-current={page === name ? "page" : undefined} onclick={() => open(name)}>
            {name}{name === "Inbox" && unresolved ? ` (${unresolved})` : ""}
          </button>
        {/each}
      </nav>
      <small>{unresolved} to resolve · {unbilled} unbilled</small>
      <button onclick={() => session.lock()} disabled={session.busy}>Lock vault</button>
    </aside>
    <main class="stack">
      {#if session.message}
        <p class="notice {session.message.error ? 'bad' : 'ok'}" role={session.message.error ? "alert" : "status"}>
          {session.message.text}
        </p>
      {/if}
      <Page data={session.data} />
    </main>
  </div>
{/if}
