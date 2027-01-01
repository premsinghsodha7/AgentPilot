/* A local text-only report; no data leaves the browser until a user shares it. */
(function(root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AgentPilotComparisonReport = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  function format(state) {
    const lines = ['AgentPilot local comparison', `Mode: ${state.mode === 'agent' ? 'isolated practice tasks' : 'synthetic text prompts'}`,
      'These small tests do not establish general task reliability.',
      'RSS is a sampled total for the shared Ollama process tree, not a per-model or guaranteed peak; GPU memory may be excluded.'];
    for (const result of state.results) {
      lines.push('', `Model: ${result.model}`);
      lines.push(`Ollama-reported loaded allocation: ${typeof result.ollama_loaded_bytes === 'number' ? result.ollama_loaded_bytes + ' bytes' : 'unavailable'}`);
      const count = result.rss_samples || 0;
      lines.push(`Sampled shared process-tree RSS maximum: ${typeof result.sampled_ollama_rss_bytes === 'number' ? result.sampled_ollama_rss_bytes + ' bytes' : 'unavailable'} (${count} ${count === 1 ? 'sample' : 'samples'})`);
      for (const item of result.cases) lines.push(`${item.name}: ${item.passed === null ? 'unavailable' : item.passed ? 'passed' : 'not passed'}${item.human_assisted ? ' (human assisted)' : item.review_requested ? ' (review requested)' : ''}${typeof item.seconds === 'number' ? ` (${item.seconds} s${item.human_assisted || item.review_requested ? ', including review time' : ''})` : ''} — ${item.answer}`);
    }
    return lines.join('\n');
  }
  return {format};
});
