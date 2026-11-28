# Competitive landscape — agent harnesses & remote control (28 Nov 2026)

> Living document. Add new products as they are evaluated; each entry must
> record architecture, security model, weaknesses, and what armada steals
> vs. deliberately avoids. Feeds the positioning decision below.

## Positioning decision (owner, 28 Nov 2026)

**Armada is the fleet execution layer for any agent — the AI proposes, the
node disposes.** Not an end-user harness competing with Claude Code/Hermes/
T3 on AI quality; the substrate those harnesses use to reach fleets with
capability enforcement. User-facing surfaces (web console, Telegram bot)
exist as reference implementations and dogfood, not as the product itself.

Primary integration protocol: **MCP** (every harness already supports it)
— not ACP, which is an editor↔agent protocol.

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
