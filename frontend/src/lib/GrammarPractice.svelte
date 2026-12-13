<script>
  import { onMount, tick } from 'svelte'
  import JapaneseText from './JapaneseText.svelte'
  import { questions } from './grammarPractice.js'

  /** @typedef {(typeof questions)[number]['choices'][number]} Choice */
  /** @type {{ onexit: () => void }} */
  let { onexit } = $props()
  let index = $state(0)
  /** @type {Choice | null} */
  let choice = $state(null)
  let question = $derived(questions[index])
  let answer = $derived(question.choices.find((option) => option.correct))
  let last = $derived(index === questions.length - 1)
  /** @type {HTMLHeadingElement} */
  let prompt
  /** @type {HTMLDivElement | undefined} */
  let feedback = $state()

  onMount(() => prompt.focus())

  /** @param {number} nextIndex */
  async function showQuestion(nextIndex) {
    index = nextIndex
    choice = null
    await tick()
    prompt.focus()
  }

  /** @param {Choice} option */
  async function check(option) {
    choice = option
    await tick()
    feedback?.focus()
  }
</script>

<section aria-labelledby="grammar-practice-title">
  <div class="row">
    <h2 id="grammar-practice-title">Grammar practice</h2>
    <button onclick={onexit}>Exit practice</button>
  </div>
  <h3 tabindex="-1" bind:this={prompt}>Question {index + 1} of {questions.length}</h3>
  <p>{question.context}</p>
  {#if !choice}
    <p class="sentence"><JapaneseText text={question.sentence} /></p>
    <div class="options" role="group" aria-label="Choose the best fit">
      {#each question.choices as option}
        <button onclick={() => check(option)}><JapaneseText text={option.text} /></button>
      {/each}
    </div>
  {:else if answer}
    <div role="status" tabindex="-1" bind:this={feedback}>
      <strong>{choice.correct ? 'That fits.' : 'Not quite.'}</strong>
      {#if !choice.correct}
        <p><JapaneseText text={choice.text} /> — {choice.why}</p>
      {/if}
      <p class="sentence"><JapaneseText text={question.sentence.replace('＿＿', answer.text)} /></p>
      <p class="translation">{question.translation}</p>
      <p><strong><JapaneseText text={question.pattern} /></strong> — {answer.why}</p>
    </div>
    <div class="row">
      <button onclick={() => showQuestion(index)}>Retry</button>
      {#if last}
        <button class="primary" onclick={() => showQuestion(0)}>Restart</button>
      {:else}
        <button class="primary" onclick={() => showQuestion(index + 1)}>Next</button>
      {/if}
    </div>
  {/if}
</section>

<style>
  section {
    width: min(100%, 42rem);
    overflow-wrap: anywhere;
    line-height: 1.55;
  }
  .row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  h2 { margin: 0; }
  h3 {
    border-top: 1px solid var(--line);
    padding-top: 1rem;
    font-size: 0.95rem;
    color: var(--chalk-muted);
  }
  .sentence { font-size: 1.3rem; line-height: 1.8; }
  .options { display: grid; grid-template-columns: minmax(0, 1fr); gap: 0.6rem; }
  .options button { text-align: left; font-size: 1.1rem; }
  strong { color: var(--yellow); }
  .translation { color: var(--chalk-muted); }
  [role='status'] { margin: 1rem 0; }
</style>
