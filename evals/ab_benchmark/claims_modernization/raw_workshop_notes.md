# Raw workshop notes: Claims Modernization stakeholder workshop, 2026-11-26

> Synthetic A/B benchmark input (fictional insurer). The raw-prose variant of `intake_workshop.yaml`: the same facts,
> as a facilitator's unedited notes plus the follow-up email thread. The ground truth an extraction is scored against
> is `extraction_reference.json`. Give this file unchanged to both arms.

---

**Notes typed during the session (Priya, facilitator). Not cleaned up, sorry.**

attendees: Head of Digital, integration lead, product owner, sponsor, 2 from Claims Ops (joined late ~10:40)

- housekeeping: room 4B is booked again for the follow-up on 3 Dec, 10:00-12:00. Priya to send the invite.
- quick recap of why we're here: partner FNOL, brokers + repair shops phoning claims in, contact centre rekeying
  everything into the Claims Portal. Target = open claims same day.
- Head of Digital on Claims Adjudication: "that's ours now, Digital Channels took it over in the reorg", and "it
  already sits in the DMZ right next to the portal so the partner API can just call it, no firewall change".
  -> Claims Ops people weren't in the room yet when this was said. Nobody contradicted it at the time.
  -> my note: is this right?? the slide pack from September had adjudication under Claims Operations, internal zone.
- Claims Portal: no change, stays with Digital Channels, still in the DMZ. Everyone agreed on that one.
- integration lead wanted the FNOL API to write a policy snapshot into the legacy bridge "because it's only a couple
  of endpoints". Parked, see ADR discussion below.
- ADR1 came up (tokenize PII across trust boundaries, no new direct writes to the bridge). Sponsor asked if we can
  "just say it's compliant". Not agreed. Action on architecture to come back on this.
- someone (integration lead? not sure) said they'd *heard* the Legacy Policy Bridge switch-off might slip from end of
  June to "Q4 next year, maybe". No one could confirm and Policy Admin wasn't present. Treat as rumour until Policy
  Admin says otherwise.
- product owner: partners will want an SLA. "99.9% is what the brokers' portal promises, so probably that?" Not
  checked with infrastructure or with the brokers. Open question.
- lunch: order for the 3 Dec session is sandwiches again, plus 3 vegetarian and 1 gluten-free. Priya to place it with
  the canteen by Monday.

---

**From:** Head of Digital
**To:** workshop attendees
**Date:** 2026-11-27 08:12
**Subject:** RE: FNOL workshop notes

Thanks Priya. To be clear for the record: Claims Adjudication is a Digital Channels application now, and it is hosted
in the DMZ alongside the Claims Portal. Please update whatever needs updating so we can move.

---

**From:** Claims Operations lead
**To:** workshop attendees
**Date:** 2026-11-27 09:47
**Subject:** RE: RE: FNOL workshop notes

Sorry we missed the start. I don't recognise either of those. As far as I know Claims Operations still owns
Adjudication; the reorg moved the portal team, not us. And I've never heard of it moving out of the internal zone.
Can we not change anything until the Architecture Board has looked at this?

---

**From:** Priya (facilitator)
**To:** workshop attendees
**Date:** 2026-11-27 10:05
**Subject:** RE: RE: RE: FNOL workshop notes

Noted, I've flagged both as disputed for the 3 Dec session. Room 4B confirmed for 3 Dec, and the lunch order is in.
