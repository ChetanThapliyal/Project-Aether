#!/usr/bin/env python3
"""Builds docs/diagrams/flow-kestra.svg: the Kestra flows on the cloud host.
Sources: ADR-017, automation/kestra/flows/ops/*.yml, automation/kestra/flows/system/git-sync-flows.yml,
README (Operations).
Run:  python3 docs/diagrams/build_flow_kestra.py
Role-level only: no IP addresses, hostnames or port numbers (the repo is public)."""
from pathlib import Path

from aether_style import *

W, H = 1600, 890
SYNC, JOBS, CHAT, BEAT = SKY, TEAL, VIOLET, LIME


def tint(c):
    return blend(c, BG, 0.4)   # arrows carry their story's colour, muted, so the still frame is readable


title_row("Kestra on the cloud host",
          "Six flows, synced from Git, run on a schedule. Each pushes a heartbeat only when it succeeds, and a failed run also messages Telegram.")
leg = legend([("flow sync", SYNC), ("backups and upkeep", JOBS), ("Telegram", CHAT), ("heartbeat", BEAT)], 1576, 72)

# ── geometry ──────────────────────────────────────────────────────────────────
FX, FW, FH = 600, 360, 72                      # flow column
ROWS = [170 + i * 88 for i in range(6)]
MID = [y + FH // 2 for y in ROWS]
KX, KY, KW, KH = 324, 366, 190, 120            # Kestra, centred between rows 3 and 4
KC = KY + KH // 2
BUS = 560                                      # vertical bus between Kestra and the flows
COL = 985                                      # heartbeat collector, inside the zone's right edge
RX = 1040                                      # outputs column
LANE = 375                                     # free lane between the bucket and Telegram

zone(300, 120, 700, 630, OCI, "OCI", "cloud host · Oracle Cloud · Docker")
zone(1330, 290, 246, 170, DMZ, "EDGE VM", "Uptime Kuma")
label(FX, 152, "FLOWS · TIMES IN UTC")

# ── nodes ─────────────────────────────────────────────────────────────────────
gh = node(40, 378, 210, 96, "GitHub", ["repo · main branch", "Renovate pull requests"])
kes = node(KX, KY, KW, KH, "Kestra", ["scheduler and runner", "flows synced every 6 h", "own PostgreSQL database"], stroke=OCI)
FLOWS = [
    ("Nightly backup", "dump databases, restic backup, prune, check", "03:00"),
    ("Restore drill", "restore an app to a scratch copy, compare", "Sun 10:00"),
    ("Docker prune", "unused images and build cache", "Sun 04:00"),
    ("Weekly digest", "one Telegram message with the week", "Sun 04:30"),
    ("Renovate notice", "a message for each new update PR", "hourly at :17"),
    ("Approved deploy", "asks Deploy or Skip after a merged image change", "every 5 min"),
]
f = [node(FX, y, FW, FH, t, [s], stroke=LINE) for y, (t, s, _) in zip(ROWS, FLOWS)]
for b, (_, _, when) in zip(f, FLOWS):
    pill(b[0] + FW / 2, b[1], when, OCI)
bucket = node(RX, 190, 224, 120, "Object storage", ["restic repository", "S3-compatible", "same Oracle tenancy"])
tg = node(RX, 440, 224, 230, "Telegram", ["weekly digest", "new update pull requests", "Deploy / Skip buttons", "an alert for any failed run"])
kuma = node(1350, 327, 206, 96, "Push monitors", ["one per flow", "no push in time", "means an alert"])

# ── routes ────────────────────────────────────────────────────────────────────
d_sync = route([(250, KC), (KX, KC)], tint(SYNC))
route([(KX + KW, KC), (BUS, KC)], DIM, head=False)
d_k = []
for i, m in enumerate(MID):
    col = JOBS if i < 3 else CHAT
    d_k.append(route([(KX + KW, KC), (BUS, KC), (BUS, m), (FX, m)], tint(col)))
d_out = [route([(FX + FW, MID[0]), (RX, MID[0])], tint(JOBS)),
         route([(FX + FW, MID[1]), (RX, MID[1])], tint(JOBS))]
d_tg = [route([(FX + FW, m), (RX, m)], tint(CHAT)) for m in MID[3:]]

# heartbeats: a tick from each flow into one collector, then across the free lane to the monitors.
# The ticks leave 16 px below the flow's output arrow so the two never share a line.
HB = [m + 16 for m in MID]
for y in HB:
    out.append(f'<path d="M{FX + FW},{y} L{COL},{y}" fill="none" stroke="{tint(BEAT)}" stroke-width="2" stroke-dasharray="5 4"/>')
out.append(f'<path d="M{COL},{HB[0]} L{COL},{HB[-1]}" fill="none" stroke="{tint(BEAT)}" stroke-width="2" stroke-dasharray="5 4"/>')
route([(COL, LANE), (1350, LANE)], tint(BEAT), dash="5 4")
d_hb = [f"M{FX + FW},{y} L{COL},{y} L{COL},{LANE} L1350,{LANE}" for y in HB]

# ── notes ─────────────────────────────────────────────────────────────────────
text(40, 506, "Kestra holds a read-only GitHub", 13, DIM)
text(40, 525, "token and cannot merge. Merging", 13, DIM)
text(40, 544, "the pull request is the approval.", 13, DIM)
text(RX, 704, "A failed run of any flow except", 13, DIM)
text(RX, 723, "the flow sync sends an alert here.", 13, DIM)
rect(40, 782, 1536, 70, 14, PANEL, LINE)
label(60, 808, "WHY ONE SCHEDULER HERE")
text(60, 832, "Kestra is the only scheduler on the cloud host, with run history and retries. Home lab jobs run as cluster CronJobs and hypervisor timers, not from Kestra (ADR-017).", 14, TEXT)

# ── animation ─────────────────────────────────────────────────────────────────
a = Anim()
a.story(SYNC, gh, [(d_sync, kes)], leg[0])
a.story(JOBS, kes, [[(d_k[0], f[0]), (d_k[1], f[1]), (d_k[2], f[2])], [(d_out[0], bucket), (d_out[1], bucket)]], leg[1])
a.story(CHAT, kes, [[(d_k[3], f[3]), (d_k[4], f[4]), (d_k[5], f[5])], [(d, tg) for d in d_tg]], leg[2])
a.story(BEAT, f, [[(d, kuma) for d in d_hb]], leg[3])
layer, style = a.render()

ARIA = ("Kestra on the cloud host in Project Aether. Kestra syncs its flows from the main branch on GitHub every six hours. "
        "It then runs six flows: a nightly backup, a weekly restore drill and a weekly Docker prune, then a weekly digest, an hourly notice "
        "for new Renovate pull requests and an approved deploy that checks every five minutes. The backup and the drill use the Oracle object storage "
        "bucket. The digest, the notice and the deploy talk to Telegram, where a Deploy or Skip tap approves an image change. Every flow pushes a heartbeat "
        "to Uptime Kuma on the edge VM only when it succeeds, so silence raises an alert. A failed run also sends a Telegram alert. Home lab jobs do not run from Kestra.")
svg = wrap(W, H, ARIA, layer, style)
Path(__file__).with_name("flow-kestra.svg").write_text(svg)
print("wrote flow-kestra.svg", len(svg), "bytes")
