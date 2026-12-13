<script>
  // Keep the English parts of bilingual explanations in the page language.
  let { text = '' } = $props()
  const japanese = /([\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}々ー〜・]+)/u
</script>

{#each text.split(japanese) as part, index}
  {#if index % 2}<span lang="ja">{part}</span>{:else}{part}{/if}
{/each}
