# apex-skills

Claude Code plugins for **Oracle APEX and PL/SQL** work, grown from real projects: every rule and lesson here is a
mistake that once broke an install or a page.

| Plugin | What it gives Claude |
|---|---|
| [apex-lint](plugins/apex-lint) | A static check for PL/SQL and APEX export files (`plsql_lint.py`, rules E0-E30, W1-W27): catches the mistakes that otherwise show up only when a page runs or a package compiles. |
| [apex-page-gen](plugins/apex-page-gen) | The method for building APEX pages with Python generators that write APEX 24.2 import files, `pagecheck.py` (import-structure rules G1-G15) and a catalogue of real generator mistakes with their fixes. |
| [aws-ords-manager](plugins/aws-ords-manager) | ORDS web servers on AWS (EC2 and RDS for Oracle): install, link to a database, upgrade ORDS, APEX and Oracle with a rehearsal on copies, and troubleshooting. Early edition: its untested steps are listed. |
| [apex-agents](plugins/apex-agents) | Six subagents: code review, security review, UI review, read-only database lookups, plain-language reference docs, and documents printed with MaxPrint. |

They work well together: a generator writes the page, `pagecheck.py` checks the import structure, `plsql_lint.py`
checks the code inside it, and the review agents look for what the scripts cannot.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install apex-lint@apex-skills
/plugin install apex-page-gen@apex-skills
/plugin install aws-ords-manager@apex-skills
/plugin install apex-agents@apex-skills
```

Install any of them. Updates: `/plugin marketplace update apex-skills` (or turn on auto-update for the marketplace).

Without the plugin system: copy `plugins/<plugin>/skills/<plugin>` to `~/.claude/skills/<plugin>`, and the files in
`plugins/apex-agents/agents` to `~/.claude/agents`. The Python
scripts need Python 3.8+ and no packages, and work on their own too (see each plugin's README).

## Contributing

A false finding, a miss, or a new mistake worth a rule or lesson? Open an issue with the code and the error, or a pull
request with the rule and its test cases (one caught, the look-alikes not).

MIT licence.
