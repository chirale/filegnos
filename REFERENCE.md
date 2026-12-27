# Evaluating filesystem tools for AI agents

A useful index should help an agent choose **which file to open next**.
Whether that leads to a correct answer or a working patch is a separate
question. The six studies reviewed here were available on arXiv as of
December 27, 2026. **None evaluated Filegnos.** They help identify what
to measure and which comparisons would be fair.

Filegnos can [filter paths by project](docs/guide.md#source-code-and-projects),
return [a compact map](docs/guide.md#context-maps), and
[report the evidence behind a classification](docs/guide.md#whats-in-the-index).
It searches path substrings and structured fields. It has no vector search,
resolved call graph, or task-specific ranking.

## What changes when an agent can query an index?

Bhola et al. enabled and disabled two tools in SuperCoder while keeping
Claude Opus 4.7, the other tools, and the task budget fixed. They used three
random seeds on tasks from SWE-PolyBench Verified and SWE-bench Pro. Across 80
paired cases, the authors report that the resolution rate increased by
**7.9 percentage points**. The share of cases in which the agent reached a
relevant file within its first five paths rose by **39.6 percentage points**.
Paths that appeared only in search results did not count.

The tools combined lexical search, vector retrieval, and call graph traversal.
This comparison cannot isolate the effect of storing file metadata. In a
separate comparison with OpenCode, the difference in resolution rates was
inconclusive at the 5% significance level (*p* = 0.087). See
[Bhola et al., *Code Isn't Memory: A Structural Codebase Index Inside a Coding Agent* (2026), Sections 6.1–6.2 and Table V](https://arxiv.org/pdf/2606.22417v1#page=7).

For Filegnos, count paths the agent actually inspects. Counting every path in
a `map` response would reward larger responses even if the agent ignored them.

## Do smaller inputs translate into faster work?

Sepidband et al. compared Claude Code with Haiku 4.5 using its standard tools
against five workflows that added queryable code maps and instructions for
using them. The abstract syntax tree (AST) workflow illustrates why elapsed
time, token use, and task success need separate measurements.

| Task | Cases | Success rate, baseline → AST | Change in mean tokens | Mean elapsed time, baseline → AST |
| --- | ---: | ---: | ---: | ---: |
| Find the faulty file in the top 10, LinuxFLBench | 152 | 71.7% → 75.7% | −25% | 66.7 → 104.6 s |
| Produce a passing patch, SWE-bench Pro | 253 | 49.0% → 50.6% | −21% | 268.8 → 209.1 s |
| Write a test that reproduces the bug, SWT-bench | 161 | 44.7% → 45.3% | +6% | 161.4 → 170.1 s |

Token changes are rounded relative differences calculated from the published
means. The success rates are descriptive. The study does not establish a
reliable improvement in patch success from the AST workflow. See
[Sepidband et al., *How Should Agents See Code? Rethinking Code Representations for Agentic Software Engineering* (2026), Tables III–V](https://arxiv.org/pdf/2611.07286v1#page=6).

Filegnos limits the size of one serialized response in bytes. An agent may
make additional requests to recover omitted details. Measure token use over
the whole task, including follow-up calls.

## What should a tool show first?

- **Summarize matches or step through them?** On 300 SWE-bench Lite tasks
  with GPT-4 Turbo, SWE-agent resolved 18.0% with summarized search, 12.0%
  with iterative search, and 15.7% without dedicated search commands.
  The summary also guided the agent toward narrower queries. This motivates
  comparing a compact first response with repeated page requests. It does
  not establish an optimal byte limit.
  [Yang et al., *SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering* (2024), Table 3](https://arxiv.org/pdf/2405.15793v3#page=6).
- **Show snippets or group results by file?** On 560 Python issues in
  LocBench, seven models averaged 48.4% function-level accuracy at five
  predictions with snippets, 50.9% with snippets plus a symbol list, and
  55.7% with RepoNav's file-based navigation. Success required locating
  all target functions up to the five-prediction limit. The three variants
  shared a vector index. Filegnos can expose symbols per file, but it does
  not implement RepoNav's retrieval or ranking.
  [Chai et al., *RepoNav: From Snippet Retrieval to File-Centered Repository Navigation for Code Agents* (2026), Table 1](https://arxiv.org/pdf/2609.08355#page=6).
- **Which relationships help?** On 274 SWE-bench Lite cases involving
  changes to existing functions, LocAgent with a fine-tuned Qwen2.5-7B
  located all target functions in its first ten predictions in 71.53% of
  cases. Accuracy was 66.06% without graph traversal and 66.42% with
  containment edges alone. A Python import name in `relations` gives a
  client a lead to investigate. Following callers or resolving definitions
  across files would require additional analysis.
  [Chen et al., *LocAgent: Graph-Guided LLM Agents for Code Localization* (2025), Table 6](https://arxiv.org/pdf/2503.09089v2#page=9).

## How to test Filegnos

The [historical benchmark](docs/guide.md#historical-benchmark) measures index
operations. The following experiment would measure agent behavior.

Keep file reads, text search, and shell access available in every condition.
On a 100-question BrowseComp-Plus subset with GPT-5.4
nano, a vector retrieval agent answered 45% correctly. Direct file reads
and `grep` reached 61%, and broader shell access reached 73% while raising
mean tool calls from 19 to 35. This document search experiment supports
including those tools in the control group. Code repair is a different task.
See [Li et al., *Beyond Semantic Similarity: Rethinking Retrieval for Agentic Search via Direct Corpus Interaction* (2026), Table 5](https://arxiv.org/pdf/2605.05242v1#page=10).

1. **Prepare the tasks and expected results.** For a Python fix spanning
   several files, include a second copy in `site-packages`. Require passing
   tests and an untouched installed copy. For a model inventory task, remove
   one blob from a test Ollama store and ask which manifest references it.
   Record the expected path and digest before the run.
2. **Compare three configurations.** Start with the baseline tools. Add
   `status`, `search`, `get`, and `relations`. Then add `context` with an
   initial 8,192-byte limit. Hold the model, task prompt, time and token
   budgets, and starting files fixed. Reset the environment between runs,
   vary the order, and repeat each task.
3. **Test freshness separately.** Change the fixture after scanning. Run the
   task against the older checkpoint and again after a refresh. Check any
   claim of absence against the fixture, including cases with incomplete
   coverage or truncated results.
4. **Report paired outcomes.** Record verified task success, whether the
   first five paths inspected included a relevant file, total tokens, tool
   calls, and elapsed time. Report initial indexing and refresh costs
   separately from queries against an existing index. Include failures
   and uncertainty across runs.
