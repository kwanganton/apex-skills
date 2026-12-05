# apex-skills

Claude Code plugins for **Oracle APEX and PL/SQL** work, grown from real projects: every rule and lesson here is a
mistake that once broke an install or a page.

| Plugin | What it gives Claude |
|---|---|
| [apex-lint](plugins/apex-lint) | A static check for PL/SQL and APEX export files (`plsql_lint.py`, rules E0-E10, W1-W5): catches the mistakes that otherwise show up only when a page runs or a package compiles. |
| [apex-page-gen](plugins/apex-page-gen) | The method for building APEX pages with Python generators that write APEX 24.2 import files, `pagecheck.py` (import-structure rules G1-G6) and a catalogue of real generator mistakes with their fixes. |

They work well together: a generator writes the page, `pagecheck.py` checks the import structure, `plsql_lint.py`
checks the code inside it.

## Install

In Claude Code:

```
/plugin marketplace add kwanganton/apex-skills
/plugin install apex-lint@apex-skills
/plugin install apex-page-gen@apex-skills
```

Install one or both. Updates: `/plugin marketplace update apex-skills` (or turn on auto-update for the marketplace).

Without the plugin system: copy `plugins/<plugin>/skills/<plugin>` to `~/.claude/skills/<plugin>`. The Python
scripts need Python 3.8+ and no packages, and work on their own too (see each plugin's README).

## Contributing

A false finding, a miss, or a new mistake worth a rule or lesson? Open an issue with the code and the error, or a pull
request with the rule and its test cases (one caught, the look-alikes not).

MIT licence.
