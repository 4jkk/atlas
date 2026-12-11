---
name: code-review
description: Review workspace changes against their requirements and repository standards.
---

## Establish what changed

Use the user’s requested files and scope. Inspect Git status, staged and
unstaged diffs, and relevant untracked source files when reviewing all changes.
Read nearby code, callers, and affected tests. Read repository instructions
when present. If a spec or acceptance criteria were provided, use them to
verify the changes and identify missing requirements.

## Check behavior and evidence

Check what the patch changes in normal entry points, error paths, data
boundaries, and compatibility with existing callers and data. Review
concurrency, permissions, or migrations when the changes touch those areas.
Look for test gaps that hide a specific regression. Prefer a concrete issue
introduced by the patch over unrelated cleanup or speculative concerns.
For each finding, establish a triggering scenario, the affected behavior, and
where the patch introduces it. Narrow truncated searches or file reads.
Respect declined inspections and do not retrieve the same data through another
tool. Keep the review read-only. Run tests only when asked.

## Report findings

Lead with findings ordered by severity. Cite the shortest useful
workspace-relative path:line location, explain who or what is affected and
under which conditions, and suggest a focused fix where useful. Combine
duplicates. When no confirmed issues remain, say so and state what was
inspected. Report test results only when the tests ran.
