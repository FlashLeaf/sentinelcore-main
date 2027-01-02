# Goal

The goal every "what next?" decision is judged against. The `debate` skill's judge
reads this page first; change it here, in a pull request, when the goal changes.

## What SentinelCore is for

1. **A working data-flow firewall for AI agents**: a gateway that stops untrusted
   content (web pages, emails, tool results) from choosing what an agent does with
   the user's data, measured on public benchmarks, not claimed.
2. **A learning project**: every piece is built to be understood, and written up in
   [learn/](learn/README.md) and [LESSONS.md](LESSONS.md), and each change explained
   by the `explain` skill.
3. **Portfolio evidence** for roles in AI security, cloud security and detection
   engineering: each change should be something the owner can explain and defend in
   an interview.

## What "the right direction" means

In order of weight:

1. **It moves the roadmap.** It finishes or unblocks an item in [ROADMAP.md](ROADMAP.md)
   (Phase 2 data-flow control, Phase 3 AWS with Terraform and KMS, Phase 4 SIEM and
   detections mapped to ATLAS, Phase 5 evaluation), or fixes a real gap in the
   [threat model](THREAT_MODEL.md).
2. **It can be shown to work**: a test, a benchmark number or a detection firing,
   not a claim.
3. **It teaches something the owner can explain**: one idea at a time.
4. **It is current**: it reflects how AI agents are attacked and defended now, not
   two years ago.
5. **It is small**: one small step a day, built, tested and explained before the next.

## Limits

- **Money:** free first. Anything paid must be in [cost/planned.json](cost/planned.json)
  inside an approved budget ([cost.md](cost.md)).
- **Pace:** one small change per day is the default. A day with no change is fine.
- **Public repository:** nothing personal, no secrets, no real customer data.

## Not goals

- A product for sale, or features for their own sake.
- Chasing every new tool: a trend is worth building only if it serves 1–3 above.
- Rewriting what works.
