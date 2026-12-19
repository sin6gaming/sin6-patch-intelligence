# SIN-6 Patch Intelligence v1.0 — validation

December 19, 2026

## Results

- 40/40 automated Python tests passed: eight-game configuration, positive/negative filtering, marketing exclusion, version-only and body-confirmed releases, mention neutralization, URL safety, XML safety, malformed input/protective stops, initial publication cap, duplicate canonical IDs and same-day titles, history persistence, retained-item eviction, RSS well-formedness and end-to-end success/failure.
- Workflow YAML parsed and six static configuration assertions passed.
- 8/8 official Steam source endpoints were fetched directly over HTTPS using the package's Python refresh path.
- 80 live RSS items scanned (10 per source). 16 matched the conservative filter. Five qualifying items were published to a **local example feed only** under the first-run cap. An immediate second direct live refresh added zero entries and suppressed all 16 known IDs.
- Actual GitHub Action references were resolved using GitHub's public API and pinned:
  - checkout v6: d23441a48e516b6c34aea4fa41551a30e30af803
  - configure-pages v5: 983d7736d9b0ae728b81ab479565c72886d7745b
  - upload-pages-artifact v4: 7b1f4a764d45c48632c6b24a0339c27f5614fb0b
  - deploy-pages v4: d6db90164ac5ed86f2b6aed7e0febac5b3c0c03e

| Game | Fetched | Matched | Initial feed entries | Repeat additions |
| --- | ---: | ---: | ---: | ---: |
| Call of Duty | 10 | 2 | 1 | 0 |
| Diablo IV | 10 | 0 | 0 | 0 |
| Overwatch | 10 | 0 | 0 | 0 |
| ARC Raiders | 10 | 4 | 1 | 0 |
| Aniimo | 10 | 3 | 1 | 0 |
| Palworld | 10 | 1 | 1 | 0 |
| ARK: Survival Ascended | 10 | 0 | 0 | 0 |
| Enshrouded | 10 | 6 | 1 | 0 |
| Total | 80 | 16 | 5 | 0 |

Counts are a snapshot, not forecast. The three sources with zero matches were operational but did not contain qualifying patch notes in that window. A first GitHub run may produce a different count.

## Deployment boundary

- Release is ready for the owner's GitHub repository installation.
- The workflow has been structurally checked, not executed on a real GitHub repository. Actual Pages settings/permissions and Readybot ingestion remain to be confirmed by the owner.
- No live GitHub repository was created or changed in this session.
- No Discord or Readybot account was accessed or changed.
- Existing bot configuration, 21 existing feeds, roles, channels and publications remain outside the package's scope.
- No credentials, personal files, live RSS snapshots or local state are shipped.

The first GitHub run is the real hosting acceptance test. Do not connect the feed to Readybot until authorized and the public RSS is reachable.
