<script lang="ts">
  let { label, value }: { label: string; value: number | string } = $props();
</script>

<div class="panel metric"><small>{label}</small><strong>{value}</strong></div>
