---
name: review
description: Maximally critical review of existing changes - the working tree, a branch, a commit range or a pull request - by review lenses, the language packs' checklists and a security pass, with verified findings in deep mode. Run as /forge:review [target] [--deep] [--fix].
argument-hint: "[working | <rev> | <rev>..<rev> | pr:<n> | branch:<name>] [--deep] [--fix]"
disable-model-invocation: true
---

# forge: review

`SCRIPT` = `python "${CLAUDE_PLUGIN_ROOT}/scripts/forge.py"`.

## 1. Target → diff

`W` = `.forge/<YYYY-MM-DD>-review-<slug>`. Always run `SCRIPT start --work W --allow-dirty`
first: it creates `W` and excludes `.forge/` from git locally (`.git/info/exclude`), so work
files never need another location. Then resolve the argument:

| Argument | Diff |
|---|---|
| none / `working` | uncommitted changes: `SCRIPT diff --work W --all W/final.diff` |
| `<rev>` | that commit: `git diff <rev>~1 <rev> > W/final.diff` |
| `<a>..<b>` | `git diff <a>..<b> > W/final.diff` |
| `branch:<name>` | `git diff $(git merge-base <default branch> <name>) <name> > W/final.diff` |
| `pr:<n>` | `gh pr diff <n> > W/final.diff`, plus `gh pr view <n> --json title,body` → `W/task.md` |

Empty diff → say so and stop. For a revision target the code
under review must be the checked-out code for reviewers to read context: if it is not, say
which revision the context comes from.

The **brief**: the PR description, the commit messages (`git log --format=%B <range>`), a
linked tracker task through the intake methodology
(`${CLAUDE_PLUGIN_ROOT}/skills/intake/SKILL.md`), or the user's words. No brief → reviewers
check against the code's evident intent and say so.

## 2. Review

`PACKS` = `SCRIPT packs <files in the diff>` (`git diff --name-only` for the same target).
Dispatch in parallel, in one message:

- standard: `forge:reviewer` (final mode, `LENSES: all`, file `W/review-1.md`) and
  `forge:security` (target: the diff, file `W/security-1.md`);
- `--deep`: three `forge:reviewer` (`LENSES: A`, `B`, `C`, files `W/review-A-1.md` ...) and
  `forge:security`; when all are done, `forge:verifier` over every findings file →
  `W/verified-1.md`. External auditors from `review.external`, if installed, run last on
  the same target, and their report goes to the verifier too.

Every prompt: `W`, `PACKS`, `DOCS`, the brief (`W/task.md` or the text), `W/final.diff`.

## 3. Report

Findings ordered most severe first, each as `path:line - severity - title - one-line failure
scenario`, then counts (blocking / notes / refuted / outside scope), then which lenses,
packs and external auditors ran. In deep mode report only `CONFIRMED` and `UNCERTAIN`
findings, refuted ones as a count.

Only on request, never by default:
- `--fix`: apply the blocking findings to the working tree yourself (working-tree targets
  only), run the gates (`SCRIPT gates`), and re-dispatch nothing - say what is left.
- Posting to a PR: show the text first; post only after an explicit yes.
