# Competitive landscape — agent harnesses & remote control (28 Nov 2026)

> Living document. Add new products as they are evaluated; each entry must
> record architecture, security model, weaknesses, and what armada steals
> vs. deliberately avoids. Feeds the positioning decision below.

## Positioning decision (owner, 28 Nov — REVISED same day after race framing)

**Armada is the agent control plane for fleets: orchestrate any agent,
execute on any server, enforce at every node.**

Layered architecture (top-down):

```
L5  Orchestration — ACP client: drive any agent (Claude Code, hermes, Codex)
                    from phone/console. Orchestrator, NOT a new agent brain —
                    same philosophy as T3, but with rails underneath
L4  Integration   — MCP server: other harnesses consume armada as rails
L3  Surface       — console PWA / Telegram bot / CLI (reference UX + dogfood)
L2  Substrate     — bus + node + policy enforcement    ← THE MOAT
L1  Transport     — outbound 443 self-owned, firewall-proof
```

Harness features are what users see; enforcement is why they dare run it on
production servers. The race with pinggy is over the use case "control my
servers + agents from my phone" — they move up from connectivity, armada
expands from the substrate. Pinggy can copy terminals; they lack L2 entirely
and their product DNA is about *opening* access, not constraining it with
precision.

Note: the "no harness" position was considered and explicitly retracted by
the owner (28 Nov) because the competitive clock with pinggy makes surface
ownership necessary. Orchestrate, never reimplement agents.

Protocol roles, not either/or: **MCP** for L4 (agents consume armada —
the enforcement-preserving direction), **ACP** for L5 (armada drives agents
— the orchestration direction), A2A optional later for cross-agent interop.

## The convergent industry pattern

Every major player converged on the same architecture armada already uses:

1. On-machine process **dials out** to a control plane (HTTPS poll/reverse
   tunnel) — zero inbound ports, traverses any firewall/NAT/CGNAT
2. Phone/browser is a **thin window** — renders, sends input; execution
   stays on the machine
3. Identity anchors at the control plane

The difference that matters: they anchor identity to **vendor accounts**
(Google, claude.ai). Armada anchors to **your own server**.

## Product evaluations

### Google Antigravity CLI — `/remote-control`

- Session-scoped (`/remote-control` in a live CLI): reverse tunnel dies with
  the session. Daemon mode (`agy remote-control start`): survives only "as
  long as the machine is on" — **no supervision, no auto-restart after
  reboot** (owner's critique, confirmed by docs)
- Client = Antigravity desktop UI at `antigravity.google.com/r/<instance>`,
  signed into the same Google account
- Steal: reverse-tunnel simplicity, mid-session activation UX
- Avoid: tunnels-not-services mindset; no supervision story

### Claude Code Remote Control (Anthropic)

- Outbound HTTPS poll to Anthropic API; phone/browser renders, execution
  local. Survives sleep/network drops via reconnect
- Session state syncs across terminal + phone + browser simultaneously —
  the gold standard for session continuity
- Short-lived credentials, each scoped to a single purpose, expiring
  independently
- Steal: session continuity model, credential scoping/expiry discipline
- Avoid: identity hard-locked to vendor account (claude.ai required; no
  Bedrock/API-key path)

### Hermes Agent (Nous Research)

- **Gateway is the heart, not the CLI**: `hermes chat` is merely a client;
  the agent runs in the gateway daemon and CLI/Telegram/browser attach as
  equal surfaces over WebSocket. Closing the terminal detaches — work
  continues at the gateway
- 20+ messaging platforms normalized into one `MessageEvent` (Telegram,
  WhatsApp, Signal, Discord, Matrix, SMS…)
- Approval flow in chat — dangerous commands trigger approve/deny buttons;
  human-in-the-loop done right
- ACP adapter implemented; multi-provider (chat completions / codex
  responses / anthropic) = practical BYOK; built-in cron scheduler
- Fatal for fleet vision: **single-machine**. Tools execute locally on the
  hermes host; no fleet concept, no per-node enforcement
- Steal: gateway-centric daemon + equal surfaces; chat approval flow;
  interrupt/queue/steer semantics; session keys
- Avoid: 70+ tools / 28 toolsets breadth-first — armada stays narrow and deep

### T3 Code (pingdotgg)

- **Orchestrator, not an agent** — drives Claude Code, Codex, Cursor,
  Antigravity, any ACP agent; uses your existing subscriptions (BYOK spirit)
- Tagline is literally our vision: "Start a thread at your desk, then
  approve the next step from your phone" — real iOS/Android apps
- **T3 Connect relay deliberately out of the hot path**: relay only does
  discovery + short-lived credentials + push notifications; after connect,
  traffic flows directly client↔environment
- Event-sourced orchestration: commands serialized → events decided without
  I/O → atomic commit → effect worker executes side effects. Durable intent
  done properly — the correct answer to job durability (armada today only
  has the `lease_until` bone)
- Security principle worth stealing verbatim: *"authentication of a socket
  does not authorize every method on it"*
- Fatal for fleet vision: coding-agent-centric, not server management;
  auth-based security, no capability enforcement — acceptable on dev
  machines, insufficient for production fleets
- Steal: event-sourced durable execution, relay-out-of-hot-path, typed
  contracts between independently versioned components, env identity
  independent of route
- Avoid: monorepo breadth (server+web+desktop+mobile+contracts) — armada
  keeps single-file-stdlib discipline per component

## Honest map (28 Nov 2026)

```
                 fleet exec   sessions   multi-surface   enforcement   mobile
armada today        ✅          ❌         ± (console+bot,  ✅ unique     PWA
                                             no shared
                                             sessions yet)
hermes              ❌          ✅         ✅ 20+ platforms approval     via messengers
t3 code             ❌          ✅         ✅ native apps   auth-based   ✅ native
claude/antigravity  ❌          ✅         ✅               vendor acct  ✅
```

**Nobody holds the fleet + enforcement + mobile intersection.** That is the
niche — confirmed by research, not just intuition.

## Connectivity-layer products (added 28 Nov — pinggy lead from owner)

Different category from harnesses above: these solve only the reachability
problem, but their UX and threat trade-offs inform armada's transport design.

### Pinggy (pinggy.io)

- **Tunnels run over SSH itself**: `ssh -p 443 -R0:localhost:8080
  free.pinggy.io` — plain OpenSSH reverse-forward on port 443, no binary
  required for basic use. The elegant irony: SSH becomes the transport that
  bypasses SSH-port-blocking firewalls, simply by listening on :443
- **"Instant Remote Terminals"** (newest feature, most relevant to us): one
  install command on any machine → browser dashboard opens shell tabs on it.
  Their own demo shows **bash, Claude Code and Codex side by side in
  separate terminal tabs** — the first mainstream product marketing
  agent-CLIs-in-browser-terminals. Sign-in via 6-digit email code, no sudo,
  free tier = 1 device
- TLS tunnels are passthrough/SNI-only — relay never decrypts (zero-knowledge
  posture worth noting); HTTP tunnels terminate TLS at pinggy (they see
  plaintext — trust trade-off to document for users choosing modes)
- Wildcard domains: `*.yourdomain.com` routes different subdomains to
  different ports — directly relevant to our `*.maximalabs.tech`
  subdomain-per-project convention
- Access control built-in: basic auth, bearer token, IP whitelist
- Enterprise tier offers on-prem/self-host — validation that self-hosted
  control planes are a real market requirement
- Weakness for our vision: it is a **shell**, not an ops layer — no policy,
  no exec model, no fleet semantics; interactive terminals only. Free tier
  URLs change on reconnect (60-min timeout); persistence is the paywall
- Steal: onboarding UX (one command + short code, no sudo); wildcard-domain
  routing trick; reconnect/persistence being a first-class feature not an
  afterthought
- Avoid: third-party relay as a hard dependency — fine as an optional
  fallback transport for nodes behind extreme NAT, never the default path

### Quick category notes

- **Cloudflare quick tunnels**: ephemeral random URLs, die on restart —
  demo-grade, wrong for control planes (owner already intuited this)
- **ngrok**: the incumbent; same shape as pinggy, less agent-oriented
- **wstunnel** (already in our infra): websocket/443 transport, self-owned —
  proven in production for the warroom ssh path
- **Tailscale** (already on webdock): mesh VPN — excellent transport, but
  every device must join the tailnet; wrong shape for "open browser, control
  fleet" and for open-source users who should not need a third-party account

Armada's transport stance after this research: **outbound 443 to self-owned
bus is the default and sufficient path**; the above are optional fallback
adapters, never dependencies.

## SWOT — armada vs pinggy & the field (28 Nov, owner directive: race mode)

### Strengths
- **Policy enforcement at the node** — unique, field-proven (deny-first
  verified live: `htop` rejected exit 126 while authorized commands pass)
- Self-hosted on own domain, zero third-party in the trust path — pinggy
  HTTP tunnels terminate TLS *on their servers* (they see plaintext); armada
  never has this problem by construction
- Already working end-to-end TODAY: bus, 5+ node fleet, web console, PWA,
  Telegram bot with scoped tokens — not a deck, a running system
- **Auditable in an afternoon**: single-file stdlib Python per component —
  no competitor can match this trust claim (frp/rathole are large codebases;
  pinggy/ngrok closed SaaS)
- Owner dogfoods daily on a real production fleet → feedback loops measured
  in hours, not quarters
- Firewall-proof transport proven in the field (office WiFi blocks SSH;
  armada/wstunnel over 443 unaffected — validated same-day)

### Weaknesses
- One-human-scale dev capacity vs funded full-time product teams
- No interactive shell relay yet (pinggy's terminals have it) — and when
  built it must be a separate audited mode, it breaks the allowlist model
- Sessions/tasks not first-class; console is stateless fire-and-forget
- Store-and-forward polling = seconds-scale control-loop latency, fine for
  ops jobs, wrong shape for interactive use
- Single-user auth model; multi-user authz needed before real adoption
- No brand, no community, no marketing surface

### Opportunities
- **The fleet + enforcement + mobile intersection is empty** — validated
  across four harness products and the tunnel category; nobody holds it
- The AI-agent wave creates brand-new demand: agents need *safe execution
  rails* on servers. Harnesses will not build enforcement (it is not their
  business), but their users need it — armada can be the rails
- MCP integration turns every existing harness into a distribution channel
  instead of a competitor
- Managed relays are latency-heavy by structure (see speed research:
  cloudflared TTFB 1.1–2.9 s in real tests) — a self-hosted in-region bus
  wins on physics, not marketing
- Pinggy moving up-stack validates the niche AND educates the market for
  free — but they carry closed-SaaS trust baggage into a server-root niche

### Threats
- Pinggy/ngrok add policy-enforcement to their terminal product (they have
  connectivity base + users + team)
- T3/hermes add fleet exec (they have the harness base)
- A pre-launch security incident permanently kills trust — in the
  server-management niche you get exactly one reputation
- Cloudflare bundling fleet control into Zero Trust free tier
- Bus-factor of a one-person project; copycats with more resources

### Why open source is the correct weapon for this niche
1. **Server management is root-level trust.** A closed SaaS means handing
   your servers to a black box; open source + self-hosted is verifiable,
   auditable, and structurally incapable of plaintext interception
2. **No vendor-death / pricing-hostage risk** — ngrok pricing pivots and
   cloudflare quick-tunnel limits are the cautionary tales users already know
3. **Auditability is a feature here, not a cost** — the entire armada
   control plane can be read in one sitting; "verify, then trust" beats
   "trust us" in a root-access niche
4. Policy-as-code invites community hardening — the enforcement core gets
   stronger exactly because it is visible

## Speed research — transport performance (28 Nov)

Source highlights: rathole benchmark docs; an independent 8-tool real-machine
benchmark (youerning.top, Nov 2026); ferrotunnel comparative benches.

1. **"Which tunnel is fastest" is a false question for relay-type tools.**
   Real-machine tests: frp/rathole/nps/chisel all cluster at TTFB p50 9–35 ms
   and throughput within noise of the link ceiling (6.9–7.5 Mbps on a
   7.8 Mbps link). The link is the ceiling, not the tool
2. **Managed relays are the outlier — in the bad direction.** cloudflared:
   TTFB p50 **1100 ms**, p95 **2950 ms**, throughput 2.29 Mbps on the same
   link. Multi-tenant middleboxes cost 1–3 *seconds* per first byte. A
   self-hosted in-region bus wins on physics — this is a headline argument
   for armada, measurable and repeatable
3. **What actually differentiates transports:** memory footprint (rathole
   9 MB vs frp 27 MB — matters on small fleet VPSes), reconnect speed and
   stability, TCP_NODELAY for interactive traffic, config surface — not raw
   throughput
4. **Multiplexing trade-off:** 1:1 TCP-per-stream (rathole/frp) is fastest
   per stream; single-connection multiplexing (ferrotunnel) is ~30–50%
   slower but enables many-streams-one-connection. For a fleet bus with many
   nodes behind one port, multiplexing is the right trade — and websocket
   over 443 already is a multiplexed-friendly shape
5. **Armada's real latency budget is the control loop, not the wire.** Poll
   intervals (heartbeat 90 s, job pickup cycle) dominate job latency today —
   seconds, not milliseconds. That is correct for batch ops. The future
   interactive shell relay must NOT ride the store-and-forward path; it
   needs a direct streaming channel — separate mode, separate audit,
   consistent with the capability ladder

### Speed-of-execution strategy (the actual race with pinggy)
- Do not race feature-count on connectivity — race to **own the enforcement
  niche** before incumbents notice it exists
- Ship the MCP server early: every harness becomes distribution
- The speed metric that matters for adoption: time-to-first-value (enroll a
  node → first successful `/run`). Pinggy's bar: one command + 6-digit code.
  Armada must match that onboarding simplicity
- Interactive shell relay is the one connectivity feature worth matching —
  but shipped as an audited separate mode, never as a weakening of the
  allowlist core

## Security posture notes (feeds SECURITY.md when open-sourcing)

- The niche is inherently dangerous: armada is an RCE platform by design.
  The answer is not the AI's judgment but **capability enforcement at the
  node** — an agent may be fully prompt-injected and still cannot execute
  outside policy, because enforcement lives in the node, not in reasoning
- Policies are **local per node** — a compromised bus cannot weaken them
  (stronger than most commercial control planes)
- Known gaps to close before public release: stdout stored in bus db may
  contain secrets (scrubbing/retention); agent tokens in registry are
  plaintext (hash them); destructive modes need human-in-the-loop approval
  (steal hermes' chat-approval flow); multi-user authz model
- Positioning sentence: **the AI proposes, the node disposes**

## Sequencing implications (not yet scheduled — research output only)

1. MCP server exposing fleet exec + status as tools with policy enforcement
   — every existing harness gains fleet capability at near-zero integration
   cost
2. Event-sourced job durability (steal T3's shape, keep single-file stdlib)
3. Sessions as first-class abstraction so console/bot/future surfaces share
   state (steal hermes' gateway-centric shape)
4. Approval flow for destructive modes
