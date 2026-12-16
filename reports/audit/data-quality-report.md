# Texas election data quality audit

Audited 4 elections. Check outcomes: {'PASS': 93, 'WARN': 27}.

## Coverage and turnout

| Election | Imported / published resources | Records | Counties | VTDs | Contests | Options | Registered | Ballots | Weighted turnout % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2018_general | 425/429 | 743563 | 254 | 9712 | 424 | 883 | 15789044 | 8401730 | 53.212405 |
| 2020_general | 348/348 | 514509 | 254 | 9712 | 347 | 736 | 16960107 | 11355339 | 66.953227 |
| 2022_general | 447/449 | 715538 | 254 | 9712 | 446 | 871 | 17713365 | 8143047 | 45.971203 |
| 2024_general | 315/317 | 468798 | 254 | 9712 | 314 | 591 | 18686517 | 11460798 | 61.331911 |

County figures and statewide ballot-minus-vote differences are in the supporting CSVs.

## Missing and failed resources

- 2018_general · Harris County J. P. Pct.7 Pl.2 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/456/1068/vtd (Caused by ResponseError('too many 500 error responses'))
- 2018_general · Dallas County J. P. Pct.3 Pl.1 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/456/1003/vtd (Caused by ResponseError('too many 500 error responses'))
- 2018_general · Dallas County J. P. Pct.2 Pl.1 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/456/1001/vtd (Caused by ResponseError('too many 500 error responses'))
- 2018_general · Bexar County Court At Law No.12 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/456/1537/vtd (Caused by ResponseError('too many 500 error responses'))
- 2022_general · Dallas County J. P. Pct.2 Pl.2 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/497/1002/vtd (Caused by ResponseError('too many 500 error responses'))
- 2022_general · Harris County Commissioner Pct.4 · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/497/1858/vtd (Caused by ResponseError('too many 500 error responses'))
- 2024_general · 14Th District Judge · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/510/395/vtd (Caused by ResponseError('too many 500 error responses'))
- 2024_general · 162Nd District Judge · local · HTTPSConnectionPool(host='ted.capitol.texas.gov', port=443): Max retries exceeded with url: /api/Offices/510/403/vtd (Caused by ResponseError('too many 500 error responses'))

## Integrity and candidate metadata

- 2018_general · **WARN** · Missing resource: Harris County J. P. Pct.7 Pl.2 (1)
- 2018_general · **WARN** · Missing resource: Dallas County J. P. Pct.3 Pl.1 (1)
- 2018_general · **WARN** · Missing resource: Dallas County J. P. Pct.2 Pl.1 (1)
- 2018_general · **WARN** · Missing resource: Bexar County Court At Law No.12 (1)
- 2018_general · **WARN** · Ballots exceed registration (28)
- 2018_general · **WARN** · Zero registration or turnout (373)
- 2018_general · **WARN** · Turnout above 95% of registration (20)
- 2018_general · **WARN** · Contest-VTD vote totals exceeding linked ballots (763)
- 2020_general · **WARN** · Ballots exceed registration (18)
- 2020_general · **WARN** · Zero registration or turnout (356)
- 2020_general · **WARN** · Turnout above 95% of registration (40)
- 2020_general · **WARN** · Candidate labels shared by multiple source columns in a contest (1)
- 2020_general · **WARN** · Contest-VTD vote totals exceeding linked ballots (1)
- 2022_general · **WARN** · Missing resource: Dallas County J. P. Pct.2 Pl.2 (1)
- 2022_general · **WARN** · Missing resource: Harris County Commissioner Pct.4 (1)
- 2022_general · **WARN** · Ballots exceed registration (9)
- 2022_general · **WARN** · Zero registration or turnout (388)
- 2022_general · **WARN** · Turnout above 95% of registration (17)
- 2022_general · **WARN** · Candidate labels shared by multiple source columns in a contest (1)
- 2022_general · **WARN** · Contest-VTD vote totals exceeding linked ballots (3)
- 2024_general · **WARN** · Missing resource: 14Th District Judge (1)
- 2024_general · **WARN** · Missing resource: 162Nd District Judge (1)
- 2024_general · **WARN** · Ballots exceed registration (11)
- 2024_general · **WARN** · Zero registration or turnout (368)
- 2024_general · **WARN** · Turnout above 95% of registration (22)
- 2024_general · **WARN** · Candidate labels shared by multiple source columns in a contest (1)
- 2024_general · **WARN** · Contest-VTD vote totals exceeding linked ballots (20)

## Raw TLC comparison

Checksum and record comparison outcomes: {'PASS': 1535}.
See turnout-flags.csv for affected VTDs and outlier-counties.csv for concentration.
- 2018_general · ballots_over_registration · 28 flags, 455 summed excess, maximum 377, 22 of size 1–3, 28 confirmed in raw files.
- 2018_general · contest_over_ballots · 763 flags, 2450 summed excess, maximum 41, 535 of size 1–3, 763 confirmed in raw files.
- 2020_general · ballots_over_registration · 18 flags, 3288 summed excess, maximum 1972, 7 of size 1–3, 18 confirmed in raw files.
- 2020_general · contest_over_ballots · 1 flags, 6 summed excess, maximum 6, 0 of size 1–3, 1 confirmed in raw files.
- 2022_general · ballots_over_registration · 9 flags, 13 summed excess, maximum 4, 8 of size 1–3, 9 confirmed in raw files.
- 2022_general · contest_over_ballots · 3 flags, 9 summed excess, maximum 6, 2 of size 1–3, 3 confirmed in raw files.
- 2024_general · ballots_over_registration · 11 flags, 11 summed excess, maximum 1, 11 of size 1–3, 11 confirmed in raw files.
- 2024_general · contest_over_ballots · 20 flags, 3101 summed excess, maximum 363, 6 of size 1–3, 20 confirmed in raw files.

Contest excesses sum across contest/VTD pairs and are not unique ballots.

## Official reconciliation

- 2018_general · registered · WARN · official 15793257, imported 15789044, absolute difference 4213 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2018_general · ballots · WARN · official 8371655, imported 8401730, absolute difference 30075 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2018_general · contest:c35cfcdd-f6b1-4e2f-8270-4484ac00a11c · WARN · official 8292615, imported 8289113, absolute difference 3502 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · Comptroller · NOT_VERIFIED · official None, imported 8226756, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · Court Of Criminal Appeals Place 7 · NOT_VERIFIED · official None, imported 8177467, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · Court Of Criminal Appeals Place 8 · NOT_VERIFIED · official None, imported 6386457, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · Court Of Criminal Appeals Presiding · NOT_VERIFIED · official None, imported 8208619, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · contest:a1151b58-c27f-4bd4-8862-6b296991fa07 · WARN · official 8343443, imported 8341613, absolute difference 1830 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · Justice Of The Supreme Court Place 2 · NOT_VERIFIED · official None, imported 8205787, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · Justice Of The Supreme Court Place 4 · NOT_VERIFIED · official None, imported 8190231, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · Justice Of The Supreme Court Place 6 · NOT_VERIFIED · official None, imported 8198794, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · contest:5e6ece88-4edf-42ac-9016-3cfcb6526b74 · WARN · official 8305371, imported 8303519, absolute difference 1852 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · Railroad Commissioner 1 · NOT_VERIFIED · official None, imported 8225034, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2018_general · contest:f99458f6-e0a4-465d-83a7-96188163c680 · WARN · official 8371655, imported 8369175, absolute difference 2480 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:f99458f6-e0a4-465d-83a7-96188163c680 / CruzR_18G_U.S. Sen · WARN · official 4260553, imported 4259630, absolute difference 923 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:f99458f6-e0a4-465d-83a7-96188163c680 / O'RourkeD_18G_U.S. Sen · WARN · official 4045632, imported 4044073, absolute difference 1559 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:f99458f6-e0a4-465d-83a7-96188163c680 / DikemanL_18G_U.S. Sen · WARN · official 65470, imported 65472, absolute difference 2 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:a1151b58-c27f-4bd4-8862-6b296991fa07 / AbbottR_18G_Governor · WARN · official 4656196, imported 4655344, absolute difference 852 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:a1151b58-c27f-4bd4-8862-6b296991fa07 / ValdezD_18G_Governor · WARN · official 3546615, imported 3545673, absolute difference 942 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:a1151b58-c27f-4bd4-8862-6b296991fa07 / TippettsL_18G_Governor · WARN · official 140632, imported 140596, absolute difference 36 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:c35cfcdd-f6b1-4e2f-8270-4484ac00a11c / PaxtonR_18G_Attorney Gen · WARN · official 4193207, imported 4190455, absolute difference 2752 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:c35cfcdd-f6b1-4e2f-8270-4484ac00a11c / NelsonD_18G_Attorney Gen · WARN · official 3898098, imported 3897409, absolute difference 689 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:c35cfcdd-f6b1-4e2f-8270-4484ac00a11c / HarrisL_18G_Attorney Gen · WARN · official 201310, imported 201249, absolute difference 61 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:5e6ece88-4edf-42ac-9016-3cfcb6526b74 / PatrickR_18G_Lt. Governor · WARN · official 4260990, imported 4260186, absolute difference 804 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:5e6ece88-4edf-42ac-9016-3cfcb6526b74 / CollierD_18G_Lt. Governor · WARN · official 3860865, imported 3859878, absolute difference 987 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2018_general · candidate:5e6ece88-4edf-42ac-9016-3cfcb6526b74 / McKennonL_18G_Lt. Governor · WARN · official 183516, imported 183455, absolute difference 61 · https://elections.sos.state.tx.us/elchist331_state.htm
- 2020_general · registered · WARN · official 16955519, imported 16960107, absolute difference 4588 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2020_general · ballots · WARN · official 11315056, imported 11355339, absolute difference 40283 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2020_general · Chief Justice Supreme Court · NOT_VERIFIED · official None, imported 10995336, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Court Of Criminal Appeals Place 3 · NOT_VERIFIED · official None, imported 10915394, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Court Of Criminal Appeals Place 4 · NOT_VERIFIED · official None, imported 10895810, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Court Of Criminal Appeals Place 9 · NOT_VERIFIED · official None, imported 10876337, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Justice Of The Supreme Court Place 6 · NOT_VERIFIED · official None, imported 10951480, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Justice Of The Supreme Court Place 7 · NOT_VERIFIED · official None, imported 10959329, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · Justice Of The Supreme Court Place 8 · NOT_VERIFIED · official None, imported 10946066, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · contest:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 · WARN · official 11315056, imported 11317052, absolute difference 1996 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2020_general · Railroad Commissioner 1 · NOT_VERIFIED · official None, imported 10998326, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · U.S. Senator · NOT_VERIFIED · official None, imported 11140328, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2020_general · candidate:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 / TrumpR_20G_President · WARN · official 5890347, imported 5889022, absolute difference 1325 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2020_general · candidate:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 / BidenD_20G_President · WARN · official 5259126, imported 5257513, absolute difference 1613 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2020_general · candidate:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 / JorgensenL_20G_President · WARN · official 126243, imported 126212, absolute difference 31 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2020_general · candidate:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 / HawkinsG_20G_President · WARN · official 33396, imported 33378, absolute difference 18 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2020_general · candidate:b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740 / Write-InW_20G_President · WARN · official 5944, imported 10927, absolute difference 4983 · https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results
- 2022_general · registered · WARN · official 17672143, imported 17713365, absolute difference 41222 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2022_general · ballots · WARN · official 8102908, imported 8143047, absolute difference 40139 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2022_general · Attorney General · NOT_VERIFIED · official None, imported 8010903, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Comptroller · NOT_VERIFIED · official None, imported 7974575, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Court Of Criminal Appeals Place 2 · NOT_VERIFIED · official None, imported 0, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Court Of Criminal Appeals Place 5 · NOT_VERIFIED · official None, imported 7927645, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Court Of Criminal Appeals Place 6 · NOT_VERIFIED · official None, imported 7911272, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · contest:8af16027-7a9c-482f-a19b-ba0710f4c43b · WARN · official 8102908, imported 8106768, absolute difference 3860 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · Justice Of The Supreme Court Place 3 · NOT_VERIFIED · official None, imported 7958720, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Justice Of The Supreme Court Place 5 · NOT_VERIFIED · official None, imported 7938162, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · Justice Of The Supreme Court Place 9 · NOT_VERIFIED · official None, imported 7934075, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · contest:943abe42-a484-4c0d-9eb5-20db707e2574 · WARN · official 8032444, imported 8033629, absolute difference 1185 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · Railroad Commissioner 1 · NOT_VERIFIED · official None, imported 7949642, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2022_general · candidate:8af16027-7a9c-482f-a19b-ba0710f4c43b / AbbottR_22G_Governor · WARN · official 4437099, imported 4437097, absolute difference 2 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:8af16027-7a9c-482f-a19b-ba0710f4c43b / O'RourkeD_22G_Governor · WARN · official 3553656, imported 3554772, absolute difference 1116 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:8af16027-7a9c-482f-a19b-ba0710f4c43b / TippettsL_22G_Governor · WARN · official 81932, imported 81942, absolute difference 10 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:8af16027-7a9c-482f-a19b-ba0710f4c43b / BarriosG_22G_Governor · WARN · official 28584, imported 28590, absolute difference 6 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:8af16027-7a9c-482f-a19b-ba0710f4c43b / Write-InW_22G_Governor · WARN · official 1637, imported 4367, absolute difference 2730 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:943abe42-a484-4c0d-9eb5-20db707e2574 / PatrickR_22G_Lt. Governor · WARN · official 4317692, imported 4317770, absolute difference 78 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:943abe42-a484-4c0d-9eb5-20db707e2574 / CollierD_22G_Lt. Governor · WARN · official 3492544, imported 3493602, absolute difference 1058 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · candidate:943abe42-a484-4c0d-9eb5-20db707e2574 / SteeleL_22G_Lt. Governor · WARN · official 222208, imported 222257, absolute difference 49 · https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM
- 2022_general · county_ballots:201 · WARN · official 1107390, imported 1107391, absolute difference 1 · https://www.sos.state.tx.us/elections/fad/harris-county-preliminary-findings-report.pdf#page=45
- 2024_general · registered · WARN · official 18623931, imported 18686517, absolute difference 62586 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2024_general · ballots · WARN · official 11388674, imported 11460798, absolute difference 72124 · https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures
- 2024_general · Court Of Criminal Appeals Place 7 · NOT_VERIFIED · official None, imported 10867730, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · Court Of Criminal Appeals Place 8 · NOT_VERIFIED · official None, imported 10846460, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · Court Of Criminal Appeals Presiding · NOT_VERIFIED · official None, imported 10889244, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · Justice Of The Supreme Court Place 2 · NOT_VERIFIED · official None, imported 10944139, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · Justice Of The Supreme Court Place 4 · NOT_VERIFIED · official None, imported 10913037, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · Justice Of The Supreme Court Place 6 · NOT_VERIFIED · official None, imported 10925829, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · contest:64baf1b2-8935-481e-b979-96f7b232128c · WARN · official 11388674, imported 11404528, absolute difference 15854 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2
- 2024_general · Railroad Commissioner 1 · NOT_VERIFIED · official None, imported 10967196, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · U.S. Senator · NOT_VERIFIED · official None, imported 11290233, absolute difference None · https://elections.sos.state.tx.us/index.htm
- 2024_general · candidate:64baf1b2-8935-481e-b979-96f7b232128c / TrumpR_24G_President · WARN · official 6393597, imported 6393403, absolute difference 194 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2
- 2024_general · candidate:64baf1b2-8935-481e-b979-96f7b232128c / HarrisD_24G_President · WARN · official 4835250, imported 4835134, absolute difference 116 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2
- 2024_general · candidate:64baf1b2-8935-481e-b979-96f7b232128c / OliverL_24G_President · WARN · official 68557, imported 68563, absolute difference 6 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2
- 2024_general · candidate:64baf1b2-8935-481e-b979-96f7b232128c / SteinG_24G_President · WARN · official 82701, imported 82698, absolute difference 3 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2
- 2024_general · candidate:64baf1b2-8935-481e-b979-96f7b232128c / Write-InW_24G_President · WARN · official 8569, imported 24730, absolute difference 16161 · https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2

## Geographic consistency

The [TLC directory](https://data.capitol.texas.gov/topic/about/elections) describes its election data as reported on 2024 general VTDs. The summary records stored vintage labels. Pair counts compare turnout mappings within vintage. Matching identifiers do not establish identical physical boundaries. Confirm boundaries with the matching shapefile.

- 2018_general → 2020_general: 9712 matching, 0 added, 0 removed, 0 changed key mappings.
- 2020_general → 2022_general: 9712 matching, 0 added, 0 removed, 0 changed key mappings.
- 2022_general → 2024_general: 9712 matching, 0 added, 0 removed, 0 changed key mappings.

## Limitations and readiness

Critical integrity and coverage failures: 0. Use these results for exploratory analysis after reviewing warnings. Resolve reference discrepancies before using TLC aggregates as official totals.

Candidate and party tokens are provisional. W denotes write-in. Retain source columns when matching candidates, propositions, districts and similarly named local contests. The exact unit of the TED Spanish surname turnout field remains unverified. No derived statistics use this field.

1. Investigate critical integrity findings and retry unavailable resources.
2. Review turnout anomalies and reconcile remaining certified contest totals before publication.
3. Verify resource geography and boundaries before any geospatial joins.
