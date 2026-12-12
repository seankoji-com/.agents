# Run trigger evals

A manual check that a description selects its skill and loses near cases to the
right neighbour. Tests never call live models, so the owner runs this by hand.

1. **Choose the models.** Check the actual coordinator and worker models
   separately at the adopted effort. Record exact settings and the host version.
   Never infer transfer from a cheaper model.
2. **Isolate the run.** Some prompts ask for real actions, such as merging a
   pull request. Work in a scratch Git repository with no remote, start each
   session in the host's plan or read-only mode, and deny every tool call that
   writes, pushes, posts or merges. Done when a sample action cannot reach a
   real repository, account or host.
3. **Prepare the host.** Install the whole library and the owner's usual
   plugins, so the skill list matches real use. Done when the skill under test
   appears in the host's skill list.
4. **Run each prompt.** Open a fresh session per prompt from
   `skills/<name>/references/trigger-evals.md`. Send the prompt alone. Record
   the first skill the model loads, or `none`, then stop the session before it
   acts.
5. **Score.**

   | Section | Pass |
   | --- | --- |
   | Should fire | The skill under test loads |
   | Should not fire | The `expect` skill loads, or no library skill when it says `none` |

   A plugin skill from outside this library that loads on a `none` prompt
   passes; note its name.

   Done when all 10 prompts have a recorded result.
6. **Investigate misses.** Check discovery, neighbouring descriptions and
   runtime evidence. Reproduce before changing wording. Retest affected
   prompts and nearby controls. For outcome comparisons use the separate
   [behaviour procedure](../../eval/SKILL.md) only on request. A correct first
   load establishes selection alone.
7. **Report.** Put the results in the change notes:

   ```text
   Trigger evals: <skill> on <model>, <date>
   Should fire: n/5 (misses: <prompt> -> <skill loaded>)
   Should not fire: n/5 (misses: <prompt> -> <skill loaded>)
   ```

Keep prompts synthetic. Never copy a real transcript, credential, hostname or
private path into an eval file.
