# Snoozehouse submission checklist

Checked 26 December 2026 against the [full rules](https://virtax.dev/hackathon/#rules), [registration](https://virtax.dev/hackathon/#register) and [hand-in form](https://virtax.dev/hackathon/submit/). The deadline for registration and hand-in is **2 January 2027 at 23:59 CET** (22:59 UTC). A team member can resubmit until the deadline. The last submission counts.

## Before hand-in

- Register one to four people aged 18 or over. Each person can be on one team. Supply the team name, members' names, email addresses and GitHub usernames, and the contact's country. Each member must join `#virtax-hackathon` on the [boxd Discord](https://discord.gg/ka46ermEUB). The form also asks for a [GitHub star](https://github.com/boxd-sh/virtax), acceptance of the rules and acknowledgement of [boxd's privacy notice](https://boxd.sh/privacy). Newsletter consent is optional.
- The organizer excludes boxd employees, contractors and their household members from winning. A prize must be lawfully payable where the participant is located. The [virtax code of conduct](https://github.com/boxd-sh/virtax/blob/main/CODE_OF_CONDUCT.md) applies.
- The project must run on virtax and have been built during the event. The [README](../README.md) explains the project, setup and new work, including which film tooling already existed. Judges emphasize the virtax integration, technical difficulty and implementation. They can ask to see it run.
- Entrants retain their rights and choose their own license. The code here uses [MIT](../LICENSE). Keep [third-party notices](../NOTICE.md) with the project. In particular, Amazon's Redset-derived material carries noncommercial terms. Entry permits the organizer to feature the project's name, description, screenshots and video in hackathon coverage.
- The organizer gives winners 14 days to reply. It pays the team contact by bank transfer within 30 days of the reply, with one prize per team. Winners handle taxes and agree on the split. The rules describe data retention, possible changes, Dutch law and Amsterdam jurisdiction.

## Fields on the form

Make the repository public only with the owner's approval. Before submitting, check both links in a signed-out browser and play the film with sound. Private repository links require access. The file link below points to the exact film commit.

| Field | What to enter |
| --- | --- |
| Team name | Exact registered spelling, up to 60 characters |
| Your email | Email of a registered team member, up to 120 characters |
| Code | [https://github.com/Jerematix/snoozehouse](https://github.com/Jerematix/snoozehouse) |
| Video | [Main film file](https://github.com/Jerematix/snoozehouse/raw/409855019c4446b34cad5a683bbb1f31dc6a901d/film/out/master_16x9.mp4), 172.6 seconds. A playable YouTube, Loom or accessible file link is accepted. |
| Demo | Optional. Leave blank for the offline submission. |
| What you built | Copy the description below. Limit of 3,000 characters. |

Each URL field allows up to 400 characters. The form has no separate proof-of-concept upload. The [26-second cluster replay](../film/out/proof.mp4) and [evidence index](../results/README.md) accompany the code. No continuously running demo is required. The disposable cluster has been removed.

## Suggested description

A customer sends one event at two in the morning. Why wake up a whole database?

Snoozehouse gives each customer a private ClickHouse database that sleeps between queries. A shared Rust gate confirms events once they reach its disk log. With virtax we capture a warm, empty ClickHouse as a point, fork it on a spot worker and plug in a private copy of the customer's committed disk. We replay pending events, answer the query and discard the VM and its copy after 15 idle seconds. The same primitives let us try a change on a billion-row database and throw it away.

At 0:56, follow a random number through a real cluster. Two virtax VMs, two different disk copies, the same answer. The repository includes the capture script, event log and offline replay.

In a separate test, two spot workers served 1,000 databases with 5.05 billion synthetic rows, supported by three control VMs and a load generator. The gate acknowledged 1,000 new events in 1.39 seconds without opening any customer engines. We checked them in shuffled order, five queries at a time. Every database returned the expected row count and its own marker exactly once.
