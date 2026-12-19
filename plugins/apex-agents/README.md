# apex-agents

A Claude Code plugin with six subagents for **Oracle APEX and PL/SQL** work. Each one does a job better handed off than
done in the main session: a review by someone who did not write the code, or lookups whose output would fill the
conversation.

| Agent | Job | Writes? |
|---|---|---|
| `oracle-reviewer` | Fresh-eyes review of SQL, PL/SQL, install scripts and page files: what will not compile or import, wrong names, logic | no |
| `apex-security-reviewer` | Authorization, items settable from the URL, injection, XSS, trusted ids, public pages, REST, secrets in code | no |
| `apex-ui-reviewer` | Layout, spacing, wording, phone fit, accessibility, native APEX features that would do better | no |
| `db-checker` | Read-only database questions; returns only the answer | no |
| `ref-doc-writer` | Plain-language reference docs, kept in step with the code | docs only |
| `maxprint-specialist` | Documents printed with the MaxPrint service: building them and finding out why one fails | new files |

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install apex-agents@apex-skills
```

Then start a new session and ask, for example: *"have oracle-reviewer check the files you just wrote"*. Claude also
picks an agent by itself when a task fits its description.

## Set-up

- **Database access (optional).** The agents expect Oracle's SQLcl MCP server under the name `sqlcl`. With another name,
  copy the agent to `~/.claude/agents` and change `mcp__sqlcl__*` in its `tools:` line. Without it the reviewers still
  work from the files and say what they could not verify; `db-checker` needs it.
- **Use a read-only database login.** The agents are told to run SELECT only, but that is an instruction, not a lock:
  the login's own privileges are what protects your data. Name the connection in your project's `CLAUDE.md`.
- **Your rules.** The agents read the project's `CLAUDE.md`, so put your naming, design and security rules there.
- **Better together.** [apex-lint](../apex-lint) and [apex-page-gen](../apex-page-gen) are optional; the reviewers use
  their checks and lessons when they are installed.

Review findings are advice, not proof: a clean security review does not mean an app is secure.

## Contributing

An agent that missed something, or reported what was not there? Open an issue with the code and what it said.

Tested with APEX 24.2. MIT licence.
