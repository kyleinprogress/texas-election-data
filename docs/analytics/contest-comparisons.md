# Historical comparisons and catalog review

The date and cycle catalog covers the four documented general elections.
The default participation pairs are the adjacent elections and same-cycle
pairs (2018–2022 and 2020–2024). All six ordered common-vintage pairs are
available in `available_comparisons`. Cross-cycle comparisons carry a
descriptive classification.

| Reviewed office | Pair |
|---|---|
| President | 2020–2024 |
| U.S. Senate, Texas Class I | 2018–2024 |
| Governor | 2018–2022 |
| Lieutenant governor | 2018–2022 |

Eligibility requires compatible vintages, reviewed exact resource IDs,
complete reported coverage and an available party metric for both sides.
The 2020 Senate contest is excluded from the Class I group. District
numbers and judicial places are useful catalog attributes and do not
establish geographic or office equivalence across cycles. Unreviewed
titles, parties, full names, independent status, and rules are surfaced
as provisional or null. Write-in designations never create party mappings.

Edit `analytical_metadata.py` to add sourced election dates, exact resource
comparisons, and exact candidate-column mappings. Use an office-plus-seat
group where applicable. Review the source URL and how coverage and
selection rules apply before activating a comparison. The reviewed
metadata draws on the [SOS historical canvass](https://elections.sos.state.tx.us/elchist331_state.htm),
[Texas House canvass](https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM),
[U.S. Senate history](https://www.senate.gov/states/TX/senators.htm), and
certified presidential and ballot records linked in the catalog.
