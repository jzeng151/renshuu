<script>
  import { saveOutcome } from './api.js'

  /** @typedef {Parameters<typeof saveOutcome>[1]} Outcome */
  /** @type {{attemptId: number, phase: string}} */
  let { attemptId, phase = $bindable() } = $props()
  /** @type {{value: Outcome, label: string}[]} */
  const choices = [
    { value: 'independent', label: 'Without help' },
    { value: 'with_help', label: 'With help' },
    { value: 'not_yet', label: 'Not yet' },
  ]
  /** @type {Outcome | null} */
  let saved = $state(null)
  /** @type {Outcome | null} */
  let failed = $state(null)
  let pending = $state(false)

  /** @param {Outcome} choice */
  async function save(choice) {
    if (phase === 'saving') return
    phase = 'saving'
    pending = true
    failed = null
    try {
      const result = await saveOutcome(attemptId, choice)
      saved = result.outcome
    } catch {
      failed = choice
    } finally {
      pending = false
      phase = 'feedback'
    }
  }
</script>

<fieldset disabled={phase === 'saving'}>
  <legend>Self-check</legend>
  <p>Did you accomplish the task? <span class="chalk-note">Optional</span></p>
  <div class="inline-actions">
    {#each choices as choice}
      <button class:primary={saved === choice.value} aria-pressed={saved === choice.value}
              onclick={() => save(choice.value)}>{choice.label}</button>
    {/each}
  </div>
  {#if failed}
    <p class="error" role="alert">Could not save your self-check. <button onclick={() => failed && save(failed)}>Retry</button></p>
  {:else}
    <p class="chalk-note" role="status">{pending ? 'Saving…' : saved ? 'Saved. You can change your answer.' : ''}</p>
  {/if}
</fieldset>

<style>
  fieldset { min-width: 0; margin: 1rem 0; padding: 1rem; border: 1px solid var(--line); }
  legend { padding: 0 0.4rem; font-weight: 600; }
  .inline-actions { flex-wrap: wrap; }
</style>
