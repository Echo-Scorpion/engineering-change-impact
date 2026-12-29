# Security policy

Report suspected vulnerabilities privately through [GitHub Security Advisories](https://github.com/Echo-Scorpion/engineering-change-impact/security/advisories/new). Include the affected commit, Python and browser versions as applicable, steps using a minimal fictional case, the observed behavior and the potential impact. Keep real exports, credentials and personal details out of the report.

If the [private reporting form](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately) is unavailable, open a public issue asking only for a private reporting channel. Withhold all technical details until there is a private route. Do not post a public reproduction or pull request for a suspected vulnerability.

## Scope

The current `main` branch is the review target. There are no maintained release branches. For an ordinary calculation discrepancy, use a public issue with fictional data.

Run the tool on a trusted machine with small, trusted inputs. The loopback server has no user authentication. Other processes on the machine may access the current data. Never expose it through a proxy or shared network. Stop the server when finished. Treat snapshots, reports and saved reviews like the original inputs. A matching basis identifies content and cannot establish who supplied or approved it.
