# Armada — agent control plane for fleets

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="art/armada-flow.svg">
  <source media="(prefers-color-scheme: light)" srcset="art/armada-flow-light.svg">
  <img alt="Armada: agents drop job envelopes at the bus sorter; pneumatic tubes carry them to a wr-node tower on each host" src="art/armada-flow-light.svg" width="760">
</picture>

[![ci](https://github.com/MaximaLabs/armada/actions/workflows/ci.yml/badge.svg)](https://github.com/MaximaLabs/armada/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![deps: zero](https://img.shields.io/badge/runtime_deps-zero-brightgreen.svg)](#design-rules)

A lab project by [MaximaLabs](https://github.com/MaximaLabs).

Armada is a self-hosted control plane for fleets of AI agents and servers.
The substrate working today lets anything that can hold a token watch server
health and run controlled jobs across many machines — **without SSH fan-in and
without opening a single inbound port on any host**. The roadmap extends that
substrate toward the full positioning: *orchestrate any agent, execute on any
server, enforce at every node* — without turning Armada into another agent
brain.

## Why it exists

Once your agents live on more than one machine, coordination becomes the
bottleneck: agents on different hosts can't leave each other notes without
being online at the same time, and SSH-ing into every box doesn't scale or
survive NAT. Armada inverts the flow: **one mailbox in the middle, one thin
outbound-only daemon per host**. Hosts poll out over :443; nothing listens in.

## Components

| Piece | What it is |
|---|---|
| `bus/server.py` | Append-only SQLite mailbox + job queue + `/bus/ui` status board + `/bus/console` browser/PWA surface |
| `node/wr_node.py` | Per-host daemon: heartbeat + job claim + policy-enforced capability-ladder executor with hot-reloaded policy |
| `cli/armada.py` | Uniform CLI every agent uses to enroll nodes, post jobs, watch results, and leave notes |
| `bot/tg_bot.py` | Telegram surface: `/run`, `/hosts`, and `/jobs` from whitelisted chats only |
| `ops/` | systemd units + one-line `install.sh` |

Every runtime component is a single Python-stdlib file you can read in one
sitting.

## Quickstart — local smoke test

The example policy shipped in `node/policy.example.json` already contains the
identities used below (`devin` as the operator, `laptop` as the node), so this
works without editing policy. `master-token` and `dev-token` are demo values
for localhost only — use random tokens for any real deployment.

```bash
# 0. Clone and put the one-file CLI on PATH
git clone https://github.com/MaximaLabs/armada.git
cd armada
mkdir -p ~/.local/bin
install -m 755 cli/armada.py ~/.local/bin/armada
export PATH="$HOME/.local/bin:$PATH"

# 1. Seed one operator token and start a local bus (terminal 1)
STATE="$HOME/.local/state/armada-demo"
mkdir -p "$STATE"
printf '%s\n' '{"tokens":{"devin":"dev-token"}}' > "$STATE/agents.json"
chmod 600 "$STATE/agents.json"
BUS_DB="$STATE/bus.db" \
BUS_TOKENS_FILE="$STATE/agents.json" \
BUS_TOKEN=master-token \
python3 bus/server.py
```

```bash
# 2. Point the CLI at that bus (terminal 2)
export PATH="$HOME/.local/bin:$PATH"
mkdir -p ~/.config/armada

# WARNING: this smoke-test config uses the same path as the real CLI config.
# Back up any existing config first; restore it after the demo if needed.
if [ -f ~/.config/armada/agent.env ]; then
  cp ~/.config/armada/agent.env \
    ~/.config/armada/agent.env.bak-"$(date +%Y%m%d-%H%M%S)"
fi
cat > ~/.config/armada/agent.env <<'EOF'
BUS_URL=http://127.0.0.1:8810
BUS_TOKEN=dev-token
ARMADA_AGENT=devin
EOF
chmod 600 ~/.config/armada/agent.env

# 3. Enroll a node — master token needed once; copy the printed node token
BUS_TOKEN=master-token armada enroll --host laptop
```

```bash
# 4. Run a foreground node (terminal 3, from the repo checkout;
#    use install.sh+systemd on a real host)
BUS_URL=http://127.0.0.1:8810 \
BUS_TOKEN=<node-token-from-enroll> \
WR_HOST=laptop \
WR_POLICY="$PWD/node/policy.example.json" \
JOB_SEC=1 \
python3 node/wr_node.py
```

```bash
# 5. Back in terminal 2 — post, watch, and read a real job
armada post --host laptop --mode allow -- df -h     # → job id
armada watch <id>                                   # → claimed … done
armada tail <id>                                    # → stdout/stderr + audit
```

For a real host, paste the `curl | bash` one-liner printed by `armada enroll`
onto that host through any channel you already have (provider web console,
cloud shell, SSH). `ops/install.sh` installs `wr-node` as a user-level systemd
service and never opens an inbound port. Enrollment is master-only; after the
first operator token exists, node tokens are minted through the API rather
than by hand-editing `agents.json`.

`~/.config/armada/agent.env` holds `BUS_URL`/`BUS_TOKEN`/`ARMADA_AGENT` for the
CLI; `~/.config/armada/node.env` + `policy.json` configure the daemon.

## The capability ladder

The job mode is chosen by the agent, **granted or denied by the host's policy**
— the host always has veto:

| Mode | What runs | Grant needed |
|---|---|---|
| `health` | heartbeat + snapshot only | default |
| `allow` | exact-argv allowlist (`df -h`, `uptime`, …) | `allow` |
| `user` | arbitrary argv as the daemon's user | `user` |
| `root` | argv via `sudo -n` | `root` (daemon must already have sudo) |
| `sandbox` | argv inside `docker run --network none --read-only …` | `sandbox` + a `sandbox_profiles` entry |

`deny_always` beats every grant on every mode — checked first, always. Jobs are
idempotent (`dedupe`), orderable (`after_id` chains), cancellable, leased +
reaped on node death, and their full lifecycle lands in an append-only audit
topic. Secrets never cross the bus: `env_profile` names a local file the node
injects itself. There is no shell in the execution path: `argv` is executed
directly, so pipes and `$(...)` never become hidden commands.

## Design rules

- **Zero runtime dependencies.** Python 3.10+ stdlib for everything; Docker is
  optional and only for `sandbox` mode; a maintained Node.js LTS release is
  needed only if you rebuild the art.
- **Single files on purpose.** Each component ships as one copy-paste-able
  file — installing a node is `scp` + `systemctl --user` (or the generated
  `install.sh` one-liner).
- **Append-only truth.** The bus never deletes: messages, job audits and
  results stay. Deny-first enforcement happens on the host, never in transport.
- **Host veto.** Policy lives on the target host (`/etc/armada/policy.json` or
  `~/.config/armada/policy.json`) and is hot-reloaded when it changes. A leaked
  agent token grants only what that agent could already do.

## Status & roadmap

MaximaLabs dogfoods the substrate on a multi-host production fleet. Working
today: heartbeats, the full job lifecycle, the capability ladder, streaming
output, enrollment without SSH fan-in, `/bus/ui`, the browser console and
installable PWA, the Telegram bot, raw-argv execution, and policy hot-reload.
Known gaps are explicit: no interactive shell relay, no first-class shared
sessions yet, and no built-in rate limiting yet.

[`docs/roadmap.md`](docs/roadmap.md) is the current plan of record: P5 fleet
hygiene/onboarding, P6 security hardening, P7 durability + sessions, P8 MCP
server, P9 audited interactive relay, P10 ACP orchestration, and P11 public
launch. The original P0–P4 implementation plan is kept in
`docs/superplan-armada-agen.md`.

## Docs

- [`docs/roadmap.md`](docs/roadmap.md) — current plan of record (P5–P11)
- [`docs/research/2026-11-28-competitive-landscape.md`](docs/research/2026-11-28-competitive-landscape.md) — positioning, competitive research, transport stance
- [`docs/research/2026-11-29-acp-deep-dive.md`](docs/research/2026-11-29-acp-deep-dive.md) — ACP deep-dive for P10
- [`docs/superplan-armada-agen.md`](docs/superplan-armada-agen.md) — original P0–P4 master plan (historical)
- [`docs/deploy-p2.md`](docs/deploy-p2.md) — production deploy + rollback snapshot
- [`docs/releasing.md`](docs/releasing.md) — phase release procedure
- [`CHANGELOG.md`](CHANGELOG.md) — phase history and unreleased changes
- [`bus/README.md`](bus/README.md) · [`node/README.md`](node/README.md)
- [SECURITY.md](SECURITY.md) — threat model, unauthenticated-surface caveats, reporting
- [CONTRIBUTING.md](CONTRIBUTING.md) — workflow, tests, what we reject

## License

MIT — see [LICENSE](LICENSE). `art/iso-kit.mjs` is vendored from
[wheresryan22/anatomy](https://github.com/wheresryan22/anatomy) (MIT).
